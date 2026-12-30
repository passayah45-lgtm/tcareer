"""Isolated Django HTTP exchange, no real users, external requests or email."""
from dataclasses import replace
from datetime import datetime, timedelta
import json
import secrets
import time
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlparse

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from django.test import Client
from django.utils import timezone
from fido2.webauthn import AuthenticationResponse, AuthenticatorAssertionResponse, AuthenticatorData, CollectedClientData
import pytest

from apps.owner_reporting import proofs, service
from apps.owner_reporting.models import Decision, Seat
from apps.owner_reporting.test_service import lab  # noqa: F401
import owner_vps_operator as signer

pytestmark = pytest.mark.django_db(transaction=True)
START = "/owner/enrollment/start"
DEVICES = "/owner/enrollment/devices"
CALLBACK = "/owner/github/callback"
FINISH = "/owner/enrollment/finish"


@pytest.fixture
def browser(settings, lab):
    settings.ROOT_URLCONF = "apps.owner_reporting.enrollment"
    settings.ALLOWED_HOSTS = ["tcareerjobs.com"]
    settings.SESSION_ENGINE = "django.contrib.sessions.backends.cache"
    settings.SESSION_COOKIE_SECURE = settings.SESSION_COOKIE_HTTPONLY = settings.CSRF_COOKIE_SECURE = True
    settings.SESSION_COOKIE_SAMESITE = "Lax"
    settings.CSRF_COOKIE_NAME = "csrftoken"
    settings.OWNER_ENROLLMENT_ADMISSION = lambda request, pin: (
        request.session.get("test_admitted") == pin == lab.policy.pin)
    settings.CACHES = {alias: dict(BACKEND="django.core.cache.backends.locmem.LocMemCache",
                                   LOCATION=secrets.token_hex(16)) for alias in ("default", "owner_enrollment")}
    settings.MIDDLEWARE = ["django.contrib.sessions.middleware.SessionMiddleware",
                           "django.middleware.csrf.CsrfViewMiddleware"]
    return admitted(lab)


def admitted(lab):
    c = Client(enforce_csrf_checks=True, HTTP_HOST="tcareerjobs.com", HTTP_ORIGIN=lab.policy.origin)
    session = c.session
    session["test_admitted"] = lab.policy.pin
    session.save()
    c.cookies["csrftoken"] = secrets.token_hex(16)
    return c


def post(c, url, data):
    return c.post(url, data=data, secure=True, content_type="application/json",
                  HTTP_X_CSRFTOKEN=c.cookies["csrftoken"].value)


def start(c):
    result = post(c, START, {})
    assert result.status_code == 200 and "no-store" in result["Cache-Control"]
    document = result.json()
    assert set(document) == {"ticket", "reference", "publicKey"}
    assert "nonce" not in document["ticket"] and "verifier" not in document["ticket"]
    return document


def installation(lab):
    machine = "3" * 32
    pins = dict(host=signer.digest(signer.AUDIENCE, "operator-host", machine),
                policy=lab.policy.pin, public_key=lab.policy.deployment_key.hex(),
                release="4" * 40, expires=lab.policy.valid_until)
    current = dict(release=pins["release"], policy=pins["policy"], hold=False, checked=int(time.time()))
    return {signer.PINS: json.dumps(pins).encode(), signer.MACHINE: machine.encode(),
            signer.CURRENT: json.dumps(current).encode(), signer.CREDENTIAL: lab.deploy.private_bytes_raw()}


def operator(lab, document):
    return signer.attended(json.dumps(document["ticket"]).encode(), document["reference"],
                           lambda release, ref: release == "4" * 40 and ref == document["reference"],
                           installation(lab).__getitem__)


@pytest.mark.parametrize("case", [
    "wrong_host", "release", "policy", "hold", "numeric_hold", "future", "stale", "expired",
    "duplicate", "cancel", "changed", "wrong_key", "missing", "wrong_reference", "changed_after_key",
])
def test_attended_refusal(browser, lab, case):
    request = start(browser)
    raw = json.dumps(request["ticket"]).encode()
    files = installation(lab)
    reads = []
    if case == "wrong_host":
        files[signer.MACHINE] = b"7" * 32
    if case == "expired":
        files[signer.PINS] = json.dumps(dict(json.loads(files[signer.PINS]), expires=1)).encode()
    if case == "duplicate":
        raw = b'{"revision":0,' + raw[1:]
    if case == "wrong_key":
        files[signer.CREDENTIAL] = secrets.token_bytes(32)
    if case == "missing":
        del files[signer.CURRENT]
    if case == "wrong_reference":
        request["reference"] = "0" * 64
    mutations = {"release": dict(release="1" * 40), "policy": dict(policy="1" * 64),
                 "hold": dict(hold=True), "numeric_hold": dict(hold=0),
                 "future": dict(checked=int(time.time()) + 60), "stale": dict(checked=int(time.time()) - 30)}
    if case in mutations:
        current = json.loads(files[signer.CURRENT])
        files[signer.CURRENT] = json.dumps(dict(current, **mutations[case])).encode()

    def approve(release, reference):
        if case == "changed":
            files[signer.CURRENT] = b"{}"
        return case != "cancel"

    def read(path):
        reads.append(path)
        if case == "changed_after_key" and path == signer.CREDENTIAL:
            files[signer.CURRENT] = b"{}"
        return files[path]

    with pytest.raises((ValueError, KeyError)):
        signer.attended(raw, request["reference"], approve, read)
    assert (signer.CREDENTIAL in reads) == (case in ("wrong_key", "changed_after_key"))


def assertions(lab, document):
    client = CollectedClientData.create("webauthn.get", document["publicKey"]["challenge"], lab.policy.origin)
    auth = AuthenticatorData.create(proofs.server().rp.id_hash, 5, 0)
    assertions = []
    for device, key in zip(lab.policy.devices, lab.devices):
        sig = key.sign(auth + client.hash, ec.ECDSA(hashes.SHA256()))
        assertions.append(dict(AuthenticationResponse(raw_id=device.credential_id,
            response=AuthenticatorAssertionResponse(client_data=client, authenticator_data=auth,
                                                     signature=sig))))
    return assertions


def devices(lab, document):
    return dict(assertions=assertions(lab, document), confirmation=operator(lab, document))


def advance(browser, lab):
    document = start(browser)
    result = post(browser, DEVICES, devices(lab, document))
    assert result.status_code == 200
    url = urlparse(result.json()["authorization"])
    query = parse_qs(url.query)
    assert url.netloc == "github.com" and query["redirect_uri"] == [lab.policy.callback]
    assert "code_verifier" not in query and query["code_challenge_method"] == ["S256"]
    return document["reference"], dict(code="synthetic-authorization", state=query["state"][0])


def finish(browser, reference):
    body = dict(csrfmiddlewaretoken=browser.cookies["csrftoken"].value, reference=reference)
    return browser.post(FINISH, data=urlencode(body), content_type="application/x-www-form-urlencoded", secure=True)


def test_enrollment_only(browser, lab, mailoutbox):
    reference, query = advance(browser, lab)
    response = browser.get(CALLBACK, query, secure=True)
    assert response.status_code == 200 and query["code"].encode() not in response.content
    assert response["Referrer-Policy"] == "origin"
    assert not Decision.objects.exists()
    assert finish(admitted(lab), reference).status_code == 403
    assert finish(browser, reference).json() == dict(enrolled=True, signed_in=False, delivery=False)
    assert finish(browser, reference).status_code == 403
    assert browser.get(CALLBACK, query, secure=True).status_code == 403
    seat = Seat.objects.get()
    assert seat.activated and not seat.session and not seat.choices and not seat.mailbox_until
    assert Decision.objects.get().operation == "enroll" and not mailoutbox


@pytest.mark.parametrize("fault", ["csrf", "insecure", "cookie", "admission", "hold", "other_origin"])
def test_admission(browser, settings, fault):
    if fault == "cookie":
        settings.SESSION_ENGINE = "django.contrib.sessions.backends.signed_cookies"
    elif fault == "admission":
        del settings.OWNER_ENROLLMENT_ADMISSION
    elif fault == "hold":
        settings.CORE_PRIVILEGE_HOLD = True
    headers = {} if fault == "csrf" else {"HTTP_X_CSRFTOKEN": browser.cookies["csrftoken"].value}
    if fault == "other_origin":
        headers["HTTP_ORIGIN"] = "https://another.invalid"
    result = browser.post(START, data={}, secure=fault != "insecure", content_type="application/json", **headers)
    assert result.status_code == 403 and not Seat.objects.get().pending


@pytest.mark.parametrize("fault", ["ticket", "key", "reference", "scope", "wrong-device", "replay"])
def test_deployment_refusals(browser, lab, fault):
    document = start(browser)
    assert post(browser, START, {}).status_code == 403
    if fault in ("wrong-device", "replay"):
        data = devices(lab, document)
        if fault == "wrong-device":
            data["assertions"][1] = data["assertions"][0]
        else:
            data["confirmation"] = "0" * 128
        assert post(browser, DEVICES, data).status_code == 403
        assert post(browser, DEVICES, devices(lab, document)).status_code == 403
        return
    if fault == "ticket":
        document["ticket"]["started"] -= 121
    if fault == "key":
        lab.deploy = lab.mailbox
    if fault == "reference":
        document["reference"] = "0" * 64
    if fault == "scope":
        document["ticket"]["operation"] = "login"
    with pytest.raises(ValueError):
        operator(lab, document)


@pytest.mark.parametrize("fault", ["other_browser", "bad_state", "duplicate", "denied", "extra",
                                   "hold", "transfer", "wrong_reference", "changed_pin"])
def test_callback_denials(browser, lab, settings, fault):
    reference, query = advance(browser, lab)
    if fault == "other_browser":
        browser = admitted(lab)
    if fault == "bad_state":
        query["state"] = "a" * 64
    if fault == "duplicate":
        query["code"] = ["a", "b"]
    if fault == "denied":
        query = dict(error="access_denied", state=query["state"])
    if fault == "extra":
        query["next"] = "https://another.invalid"
    callback = browser.get(CALLBACK, query, secure=True)
    if fault in ("hold", "transfer", "wrong_reference", "changed_pin"):
        assert callback.status_code == 200
        if fault == "hold":
            settings.CORE_PRIVILEGE_HOLD = True
        if fault == "transfer":
            lab.repo["owner"]["id"] += 1
        if fault == "wrong_reference":
            reference = "0" * 64
        if fault == "changed_pin":
            settings.OWNER_REPORTING_POLICY = replace(lab.policy, epoch=secrets.token_hex(32))
    else:
        assert callback.status_code == 403
    assert finish(browser, reference).status_code == 403
    assert not Decision.objects.exists() and not Seat.objects.get().activated


@pytest.mark.parametrize("missing", [None, "", " ", "unexpected\n"])
def test_stop_before_enrollment_for_missing_secret(browser, monkeypatch, missing):
    with monkeypatch.context() as patcher:
        patcher.setattr(proofs, "read_credential", lambda: missing and missing.encode())
        denied = post(browser, START, {})
        assert denied.status_code == 403 and not Seat.objects.get().pending
    start(browser)


def test_lost_credential_blocks_final_exchange(browser, lab, monkeypatch):
    reference, query = advance(browser, lab)
    assert browser.get(CALLBACK, query, secure=True).status_code == 200
    def unavailable():
        raise FileNotFoundError
    monkeypatch.setattr(proofs, "read_credential", unavailable)
    assert finish(browser, reference).status_code == 403
    assert not Seat.objects.get().activated and not Decision.objects.exists()


REPORT = "/owner/reporting/"
DASHBOARD = REPORT + "dashboard"


@pytest.fixture
def console(browser, lab, settings):
    reference, query = advance(browser, lab)
    assert browser.get(CALLBACK, query, secure=True).status_code == 200
    assert finish(browser, reference).status_code == 200
    assert post(browser, REPORT + "start", {"operation": "login"}).status_code == 403
    settings.OWNER_REPORTING_ADMISSION = settings.OWNER_ENROLLMENT_ADMISSION
    del settings.OWNER_ENROLLMENT_ADMISSION
    return browser


def reply(browser, lab, operation):
    challenge = post(browser, REPORT + "start", dict(operation=operation))
    assert challenge.status_code == 200
    doc = challenge.json()
    assert set(doc) == {"operation", "reference", "publicKey"} and doc["operation"] == operation
    receipt = None
    if operation == "mailbox":
        message = proofs.fingerprint(proofs.AUDIENCE, "registration-only", doc["reference"])
        receipt = lab.mailbox.sign(bytes.fromhex(message)).hex()
    return dict(operation=operation, reference=doc["reference"], receipt=receipt,
                assertion=assertions(lab, doc)[0])


def confirm_action(browser, lab, operation):
    response = post(browser, REPORT + "finish", reply(browser, lab, operation))
    assert response.json() == {"confirmed": operation}


def test_console_and_gmail_preferences(console, lab, mailoutbox):
    assert console.get(DASHBOARD, secure=True).status_code == 403
    old_session = console.session.session_key
    old_csrf = console.cookies["csrftoken"].value
    confirm_action(console, lab, "login")
    assert console.session.session_key != old_session
    assert console.cookies["csrftoken"].value != old_csrf
    assert "_auth_user_id" not in console.session
    assert post(console, REPORT + "start", {"operation": "on:student"}).status_code == 403
    confirm_action(console, lab, "mailbox")
    assert not any(console.get(DASHBOARD, secure=True).json()["enabled"].values())
    confirm_action(console, lab, "on:student")
    event = secrets.token_hex(32)
    since = datetime.fromisoformat(Seat.objects.get().choices["student"]["since"])
    later = since + timedelta(seconds=1)
    with patch.object(timezone, "now", return_value=later):
        assert service.record_registration(event, later, "student", controlled=False)
    result = console.get(DASHBOARD, secure=True)
    assert result["Cache-Control"] == "no-store" and result.json()["verified"]
    assert result.json()["enabled"] == dict(student=True, instructor=False, recruiter=False)
    assert result.json()["days"][0]["student"] == 1
    for private in (lab.policy.gmail, event, console.session["owner_reporting_handle"]):
        assert private.encode() not in result.content
    assert service.reserve_notice(event) == (lab.policy.gmail, "New student registration")
    confirm_action(console, lab, "off:student")
    assert not any(console.get(DASHBOARD, secure=True).json()["enabled"].values())
    assert post(console, REPORT + "logout", {}).json() == {"signed_out": True}
    assert console.get(DASHBOARD, secure=True).status_code == 403
    assert not Seat.objects.get().session and not mailoutbox


def test_exact_opt_in_instant_excluded(console, lab):
    for operation in ("login", "mailbox", "on:student"):
        confirm_action(console, lab, operation)
    since = datetime.fromisoformat(Seat.objects.get().choices["student"]["since"])
    event = secrets.token_hex(32)
    service.record_registration(event, since, "student", controlled=False)
    with pytest.raises(proofs.PermissionDenied):
        service.reserve_notice(event)


@pytest.mark.parametrize("case", [
    "not_admitted", "other_session", "csrf", "injected_address", "hold",
    "wrong_action", "bad_receipt", "suspension", "replay", "enroll", "wrong_assertion",
])
def test_reporting_denials(console, settings, lab, case):
    confirm_action(console, lab, "login")
    if case == "enroll":
        assert post(console, REPORT + "start", {"operation": "enroll"}).status_code == 403
        return
    data = reply(console, lab, "mailbox")
    if case == "not_admitted":
        del settings.OWNER_REPORTING_ADMISSION
    elif case == "other_session":
        console = admitted(lab)
    elif case == "csrf":
        assert console.post(REPORT + "finish", data, secure=True, content_type="application/json").status_code == 403
        assert not Seat.objects.get().mailbox_until
        return
    elif case == "injected_address":
        data["gmail"] = "elsewhere@example.invalid"
    elif case == "hold":
        settings.CORE_PRIVILEGE_HOLD = True
    elif case == "wrong_action":
        data.update(operation="login", receipt=None)
    elif case == "bad_receipt":
        data["receipt"] = "0" * 128
    elif case == "wrong_assertion":
        data["assertion"] = {}
    elif case == "suspension":
        Seat.objects.update(suspended=True)
    elif case == "replay":
        assert post(console, REPORT + "finish", data).status_code == 200
    assert post(console, REPORT + "finish", data).status_code == 403
    assert Decision.objects.filter(operation="mailbox").count() == int(case == "replay")
    assert not Seat.objects.get().choices
