"""Isolated operator, two synthetic devices and a memory-only inbox. No production adapters."""
import secrets
import time
from unittest.mock import patch

from django.core.exceptions import PermissionDenied
from django.core.mail import EmailMessage
from django.core.mail.backends.locmem import EmailBackend
from django.test import Client
import pytest

import owner_reporting_store as storage
from owner_admission import Admission
from owner_mail_relay import InboxVerifier, RegistrationDelivery
from apps.owner_reporting import runtime, service
from apps.owner_reporting.models import Seat
from apps.owner_reporting.test_service import lab, record  # noqa: F401
from apps.owner_reporting.test_enrollment import (
    browser, START, CALLBACK, DASHBOARD, REPORT, post, advance, finish, assertions, confirm_action,
)

pytestmark = pytest.mark.django_db(transaction=True)
PAIR = "/owner/admission/"
SEND = REPORT + "mailbox/send"
CONFIRM = REPORT + "mailbox/confirm"


class Browser(Client):
    def __init__(self):
        super().__init__(enforce_csrf_checks=True, HTTP_HOST=runtime.HOST, HTTP_ORIGIN="https://" + runtime.HOST)

    def request(self, **kwargs):
        # Django TestClient invokes the handler without the external WSGI boundary.
        token = runtime._grant.set(None)
        try:
            return super().request(**kwargs)
        finally:
            runtime._grant.reset(token)


@pytest.fixture
def control(browser, settings, lab, monkeypatch):
    release = "4" * 40
    authority = runtime.Authority(release)
    settings.OWNER_PAIRING_ADMISSION = authority.pairing
    settings.OWNER_ENROLLMENT_ADMISSION = authority.enrollment
    settings.OWNER_REPORTING_ADMISSION = authority.reporting
    settings.OWNER_CURRENT_RELEASE = authority.allows
    settings.CACHES = {**settings.CACHES, "owner_limits": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": secrets.token_hex(16)}}
    settings.SESSION_ENGINE = "django.contrib.sessions.backends.db"
    settings.OWNER_REGISTRATION_DELIVERY = False

    def deliver(address, subject, body):
        return EmailBackend().send_messages([EmailMessage(subject, body, "test@example.invalid", [address])]) == 1

    lab.held = False
    def observe():
        return dict(release=release, policy=lab.policy.pin, checked=int(time.time()), hold=lab.held)

    def arm(purpose):
        lab.operator = Admission(release=release, policy=lab.policy.pin, purpose=purpose, observe=observe)
        monkeypatch.setattr(runtime, "current", lab.operator.snapshot)
    lab.arm = arm
    lab.arm("enrollment")
    args = dict(pin=lab.policy.pin, destination=lab.policy.gmail, ready=authority.allows, deliver=deliver)
    lab.relay = InboxVerifier(**args, key=lab.mailbox, public_key=lab.policy.receipt_key)
    settings.OWNER_INBOX_VERIFIER = lab.relay
    lab.delivery = RegistrationDelivery(**args)
    return lab


def request_pair(client, purpose):
    csrf = client.get(PAIR + "csrf", secure=True)
    assert csrf.status_code == 200 and "no-store" in csrf["Cache-Control"]
    response = post(client, PAIR + "request", {})
    assert response.status_code == 200
    ticket = response.json()
    assert set(ticket) == {"purpose", "candidate", "reference", "until"} and ticket["purpose"] == purpose
    assert client.session["owner_admission"].encode() not in response.content
    return ticket


def pair(client, control, purpose):
    ticket = request_pair(client, purpose)
    control.operator.approve(ticket["candidate"], operator_reference=ticket["reference"])


@pytest.fixture
def signed_in(control):
    client = Browser()
    pair(client, control, "enrollment")
    reference, query = advance(client, control)
    assert client.get(CALLBACK, query, secure=True).status_code == 200
    assert finish(client, reference).json()["signed_in"] is False
    assert post(client, REPORT + "start", {"operation": "login"}).status_code == 403
    control.operator.close()
    control.arm("reporting")
    pair(client, control, "reporting")
    assert client.get(DASHBOARD, secure=True).status_code == 403
    confirm_action(client, control, "login")
    return client


def start_inbox(client, control):
    doc = post(client, REPORT + "start", {"operation": "mailbox"}).json()
    return dict(reference=doc["reference"], assertion=assertions(control, doc)[0])


def issue(client, control, outbox):
    body = start_inbox(client, control)
    response = post(client, SEND, body)
    assert response.json() == {"accepted": True} and len(outbox) == 1
    assert outbox[0].recipients() == [control.policy.gmail]
    assert body["reference"] in outbox[0].body
    code = outbox[0].body.split("Code: ")[1].splitlines()[0]
    assert code.encode() not in response.content and code not in str(dict(client.session))
    assert post(client, SEND, body).status_code == 403
    return {"reference": body["reference"], "code": code}


def test_pair_to_notice(signed_in, control, settings, mailoutbox):
    client = signed_in
    proof = issue(client, control, mailoutbox)
    other = Browser()
    other.cookies["csrftoken"] = secrets.token_hex(16)
    assert post(other, CONFIRM, proof).status_code == 403
    assert post(client, CONFIRM, proof).json() == {"verified": True, "subscribed": False}
    assert post(client, CONFIRM, proof).status_code == 403
    assert not any(client.get(DASHBOARD, secure=True).json()["enabled"].values())
    confirm_action(client, control, "on:student")
    before = record()
    settings.OWNER_REGISTRATION_HANDOFF = control.delivery
    settings.OWNER_REGISTRATION_DELIVERY = True
    for suppressed in (before, record(controlled=True), record("instructor")):
        with pytest.raises(PermissionDenied):
            service.dispatch_notice(suppressed)
    event = record()
    assert service.dispatch_notice(event)
    with pytest.raises(PermissionDenied):
        service.dispatch_notice(event)
    assert len(mailoutbox) == 2
    notice = mailoutbox[-1]
    assert notice.recipients() == [control.policy.gmail]
    assert notice.subject == "New student registration"
    assert notice.body == "A new registration was recorded on T-Career."
    assert post(client, REPORT + "logout", {}).json()["signed_out"]
    assert "owner_admission" not in client.session
    assert post(client, REPORT + "start", {"operation": "login"}).status_code == 403


def test_pairing_is_not_an_approved_session(control):
    client = Browser()
    request_pair(client, "enrollment")
    assert post(client, START, {}).status_code == 403
    assert client.get(DASHBOARD, secure=True).status_code == 403
    assert not Seat.objects.get().activated


def test_storage_and_issuer_boundaries(lab):
    policy = lab.policy
    common = dict(directory=None, policy=policy, expected_pin=policy.pin)
    with patch.object(storage, "seal_payload") as seal:
        storage.prepare_runtime(**common, release="4" * 40)
        _, name, raw, secret = seal.call_args.args
        config = runtime.document(raw)
        assert name == storage.RUNTIME and config["hold"] is True and config["enabled"] is False
        assert config["secret_key"].encode() == secret
        assert runtime.policy_from(config["policy"], policy.client_id.encode()).pin == policy.pin
        with pytest.raises(ValueError):
            storage.prepare_issuer(**common, key=lab.deploy)
        with pytest.raises(ValueError):
            storage.prepare_runtime(**dict(common, expected_pin="0" * 64), release="4" * 40)
        assert seal.call_count == 1
        storage.prepare_issuer(**common, key=lab.mailbox)
        _, name, issuer, _ = seal.call_args.args
        assert name == storage.ISSUER
        options = dict(pin=policy.pin, destination=policy.gmail, public_key=policy.receipt_key,
                       ready=lambda _: False, deliver=None)
        assert InboxVerifier.from_credential(issuer, **options).pin == policy.pin
        with pytest.raises(ValueError):
            InboxVerifier.from_credential(issuer, **dict(options, destination="anotherfixture@gmail.com"))
        for bad in (raw, issuer[:-1], bytes(32) + issuer[32:], issuer[:64] + lab.deploy.private_bytes_raw()):
            with pytest.raises(ValueError):
                InboxVerifier.from_credential(bad, **options)


def test_issuer_limits_and_replacement(control, mailoutbox):
    issuer = control.relay
    pin = control.policy.pin
    with patch("owner_mail_relay.time.monotonic") as clock:
        def issue_at(second, reference):
            clock.return_value = second
            return issuer.issue(pin, reference * 64, int(time.time()))

        assert issue_at(0, "a")
        with pytest.raises(ValueError):
            issue_at(59, "b")
        with pytest.raises(ValueError):
            issue_at(60, "a")
        assert issue_at(60, "b")
        old = mailoutbox[0].body.split("Code: ")[1].splitlines()[0]
        with pytest.raises(ValueError):
            issuer.confirm(pin, "a" * 64, old)
        assert issue_at(120, "c")
        with pytest.raises(ValueError):
            issue_at(899, "d")
        assert issue_at(900, "d")
    assert len(mailoutbox) == 4


def test_delivery_boundary(control, mailoutbox):
    address = control.policy.gmail
    subject = "New instructor registration"
    for recipient, title in (("other@example.invalid", subject), (address, subject + "\r\nBcc: x@example.invalid"),
                             (address, "Confirm registration inbox")):
        with pytest.raises(ValueError):
            control.delivery(recipient, title)
    control.held = True
    with pytest.raises(ValueError):
        control.delivery(address, subject)
    assert not mailoutbox


@pytest.mark.parametrize("case", ["csrf", "wrong_browser", "stale", "hold", "reference", "replay", "injected"])
def test_admission_fail_closed(control, case):
    client = Browser()
    if case == "csrf":
        assert client.post(PAIR + "request", {}, secure=True, content_type="application/json").status_code == 403
        return
    ticket = request_pair(client, "enrollment")
    if case == "injected":
        assert post(client, PAIR + "request", {"purpose": "reporting"}).status_code == 403
        return
    if case in ("wrong_browser", "replay"):
        other = Browser()
        request_pair(other, "enrollment")
        control.operator.approve(ticket["candidate"], operator_reference=ticket["reference"])
        assert post(other, START, {}).status_code == 403
        if case == "replay":
            with pytest.raises(ValueError):
                control.operator.approve(ticket["candidate"], operator_reference=ticket["reference"])
        return
    if case == "hold":
        control.held = True
    elif case == "stale":
        control.operator.until = int(time.time())
    else:
        ticket["reference"] = "0" * 64
    with pytest.raises(ValueError):
        control.operator.approve(ticket["candidate"], operator_reference=ticket["reference"])
    assert control.operator.closed and post(client, START, {}).status_code == 403
    assert not Seat.objects.get().activated


@pytest.mark.parametrize("case", ["wrong_code", "expired", "swapped", "suspended", "revoked",
                                  "new_challenge", "no_proof", "address", "timeout", "logout"])
def test_no_mailbox_without_current_proof(signed_in, control, settings, case, mailoutbox):
    client = signed_in
    if case in ("no_proof", "address", "timeout"):
        data = start_inbox(client, control)
        if case == "address":
            data["address"] = "different@example.invalid"
        if case == "no_proof":
            data["assertion"] = {}
        if case == "timeout":
            def unavailable(*args):
                raise TimeoutError("private detail")
            control.relay.deliver = unavailable
        result = post(client, SEND, data)
        assert result.status_code == 403 and b"private detail" not in result.content and not mailoutbox
        return
    proof = issue(client, control, mailoutbox)
    if case == "wrong_code":
        assert post(client, CONFIRM, dict(proof, code="0"*16)).status_code == 403
    elif case == "expired":
        with patch("owner_mail_relay.time.monotonic", return_value=time.monotonic() + 121):
            with pytest.raises(ValueError):
                control.relay.confirm(control.policy.pin, proof["reference"], proof["code"])
    elif case == "swapped":
        settings.OWNER_INBOX_VERIFIER = type("Wrong", (), {"confirm": lambda *args: bytes(64)})()
    elif case == "suspended":
        Seat.objects.update(suspended=True)
    elif case == "revoked":
        control.operator.close()
    elif case == "new_challenge":
        start_inbox(client, control)
    elif case == "logout":
        post(client, REPORT + "logout", {})
    assert post(client, CONFIRM, proof).status_code == 403
    seat = Seat.objects.get()
    assert not seat.mailbox_until and not seat.choices and len(mailoutbox) == 1
