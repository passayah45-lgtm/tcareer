"""No service calls. Only the disposable local test settings install this app."""
from dataclasses import replace
from datetime import timedelta
import secrets
import time
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, ed25519
from django.core.exceptions import PermissionDenied
from django.core.mail import EmailMessage
from django.core.mail.backends.locmem import EmailBackend
from django.db import IntegrityError
from django.utils import timezone
from fido2.cose import ES256
from fido2.webauthn import (AttestedCredentialData, AuthenticationResponse, AuthenticatorAssertionResponse,
                           AuthenticatorData, CollectedClientData)

from apps.owner_reporting import proofs, service
from apps.owner_reporting.models import Decision, Registration, Seat

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def lab(settings, monkeypatch):
    devices = [ec.generate_private_key(ec.SECP256R1()) for _ in range(2)]
    deploy, mailbox = [ed25519.Ed25519PrivateKey.generate() for _ in range(2)]
    credentials = tuple(bytes(AttestedCredentialData.create(bytes(16), secrets.token_bytes(32),
                        ES256.from_cryptography_key(k.public_key()))) for k in devices)
    policy = proofs.Policy(secrets.token_hex(32), secrets.token_hex(32), "https://tcareerjobs.com",
                           51, 61, "test-client-00000001", "syntheticfixture@gmail.com",
                           deploy.public_key().public_bytes_raw(), mailbox.public_key().public_bytes_raw(),
                           credentials, int(time.time()) + 3600)
    settings.OWNER_REPORTING_POLICY = policy
    settings.OWNER_REPORTING_ENABLED = True
    settings.CORE_PRIVILEGE_HOLD = False
    settings.DEBUG = False
    monkeypatch.setattr(proofs, "read_credential", lambda: policy.client_id.encode() + b"\n" + b"x"*40)
    settings.OWNER_REGISTRATION_DELIVERY = True
    Seat.objects.create(pk=1, policy=policy.pin)
    actor = dict(type="User", id=51)
    repository = dict(owner=actor.copy(), id=61, archived=False, disabled=False, fork=False, private=False)
    def github(host, path, **kwargs):
        if "revoke" in kwargs:
            assert host == "api.github.com" and path == "/applications/test-client-00000001/token"
            assert kwargs["revoke"] == (policy.client_id, "x"*40, "fixturetokenforstub")
            return
        if host == "github.com":
            assert path == "/login/oauth/access_token" and len(kwargs["form"]["code_verifier"]) >= 43
            return dict(scope="", token_type="bearer", access_token="fixturetokenforstub")
        assert host == "api.github.com" and kwargs["bearer"] == "fixturetokenforstub"
        return {"/user": actor, "/repositories/61": repository}[path]
    monkeypatch.setattr(proofs, "github_request", github)
    return SimpleNamespace(browser=secrets.token_hex(32), policy=policy, devices=devices, actor=actor,
                           deploy=deploy, mailbox=mailbox, repo=repository, handle=None)


def prepare(lab, operation):
    intent, options, redirect = service.begin(operation, lab.browser, handle=lab.handle)
    args = dict(request=intent, browser_secret=lab.browser, responses=[], handle=lab.handle)
    challenge = options.public_key.challenge
    assert challenge.hex() == intent.challenge
    for index in range(2 if operation == "enroll" else 1):
        client = CollectedClientData.create("webauthn.get", challenge, lab.policy.origin)
        data = AuthenticatorData.create(proofs.server().rp.id_hash, 5, 0)
        signature = lab.devices[index].sign(data + client.hash, ec.ECDSA(hashes.SHA256()))
        args["responses"].append(AuthenticationResponse(raw_id=lab.policy.devices[index].credential_id,
            response=AuthenticatorAssertionResponse(client_data=client, authenticator_data=data,
                                                     signature=signature)))
    if operation in ("enroll", "mailbox"):
        if operation == "enroll":
            query = parse_qs(urlparse(redirect).query)
            assert query["code_challenge_method"] == ["S256"] and intent.verifier not in redirect
            args.update(state=query["state"][0], code="fixture")
            key, purpose = lab.deploy, "deployment"
        else:
            key, purpose = lab.mailbox, "registration-only"
        args["signature"] = key.sign(bytes.fromhex(proofs.fingerprint(proofs.AUDIENCE, purpose,
                                                                       intent.challenge)))
    return args


@pytest.fixture
def enrolled(lab):
    assert service.complete(**prepare(lab, "enroll")) is None
    lab.handle = service.complete(**prepare(lab, "login"))
    return lab


@pytest.fixture
def opted(enrolled):
    service.complete(**prepare(enrolled, "mailbox"))
    service.complete(**prepare(enrolled, "on:student"))
    return enrolled


def record(role="student", at=None, controlled=False):
    event = secrets.token_hex(32)
    # Coarse system clocks can otherwise put a new event exactly at the opt-in cutoff.
    with patch.object(timezone, "now", return_value=timezone.now() + timedelta(seconds=1)):
        service.record_registration(event, at or timezone.now(), role, controlled=controlled)
    return event


def test_report_and_one_handoff(opted, mailoutbox):
    record(at=timezone.now() - timedelta(days=1))
    record(controlled=True)
    other = record("recruiter")
    event = record()
    assert not service.record_registration(event, timezone.now(), "student", controlled=False)
    result = service.dashboard(opted.handle)
    assert sum(day["total"] for day in result["days"]) == 2
    assert opted.policy.gmail not in str(result)
    assert result["enabled"] == dict(student=True, instructor=False, recruiter=False)
    assert service.reserve_notice(event) == (opted.policy.gmail, "New student registration")
    for key in (event, other):
        with pytest.raises(PermissionDenied):
            service.reserve_notice(key)
    assert not mailoutbox
    service.logout(opted.handle)
    with pytest.raises(PermissionDenied):
        service.dashboard(opted.handle)


@pytest.mark.parametrize("fault", ["actor", "repository", "owner", "archived", "state", "browser",
                                   "signature", "duplicate", "hold", "missing", "disabled", "superseded"])
def test_no_enrollment_from_partial_proof(lab, settings, fault):
    args = prepare(lab, "enroll")
    if fault == "actor":
        lab.actor["id"] += 1
    elif fault == "repository":
        lab.repo["id"] += 1
    elif fault == "owner":
        lab.repo["owner"]["id"] += 1
    elif fault == "archived":
        lab.repo["archived"] = True
    elif fault == "state":
        args["state"] = "wrong"
    elif fault == "browser":
        args["browser_secret"] = secrets.token_hex(32)
    elif fault == "signature":
        args["signature"] = bytes(64)
    elif fault == "duplicate":
        args["responses"][1] = args["responses"][0]
    elif fault == "hold":
        settings.CORE_PRIVILEGE_HOLD = True
    elif fault == "missing":
        Seat.objects.all().delete()
    elif fault == "disabled":
        settings.OWNER_REPORTING_ENABLED = False
    elif fault == "superseded":
        prepare(lab, "enroll")
    with pytest.raises(PermissionDenied):
        service.complete(**args)
    assert not Decision.objects.exists() and not Seat.objects.filter(activated__isnull=False).exists()


def test_no_receipt_no_alert_or_staff_scope(enrolled):
    for operation in ("on:student", "staff", "delete", "off:admin", "enroll"):
        with pytest.raises(PermissionDenied):
            prepare(enrolled, operation)
    args = prepare(enrolled, "mailbox")
    with pytest.raises(PermissionDenied):
        service.complete(**dict(args, signature=bytes(64)))
    with pytest.raises(PermissionDenied):
        service.complete(**args)
    assert not service.dashboard(enrolled.handle)["verified"]


def test_audit_atomic_and_approval_not_reusable(opted):
    args = prepare(opted, "off:student")
    with patch.object(Decision.objects, "create", side_effect=IntegrityError):
        with pytest.raises(IntegrityError):
            service.complete(**args)
    assert service.dashboard(opted.handle)["enabled"]["student"]
    with pytest.raises(PermissionDenied):
        service.complete(**args)


@pytest.mark.parametrize("fault", ["reopt", "new_receipt", "suspended", "hold", "delivery_off", "late"])
def test_pending_revocation(opted, fault, settings):
    seat = Seat.objects.get()
    event = record()
    if fault == "reopt":
        service.complete(**prepare(opted, "off:student"))
        service.complete(**prepare(opted, "on:student"))
    elif fault == "new_receipt":
        service.complete(**prepare(opted, "mailbox"))
    elif fault == "suspended":
        Seat.objects.update(suspended=True)
    elif fault == "hold":
        settings.CORE_PRIVILEGE_HOLD = True
    elif fault == "delivery_off":
        settings.OWNER_REGISTRATION_DELIVERY = False
    elif fault == "late":
        event = record(at=seat.activated)
    with pytest.raises(PermissionDenied):
        service.reserve_notice(event)
    assert not Registration.objects.filter(reserved=True).exists()


def test_no_backfill_on_delivery_activation(opted, settings):
    settings.OWNER_REGISTRATION_DELIVERY = False
    event = record()
    settings.OWNER_REGISTRATION_DELIVERY = True
    with pytest.raises(PermissionDenied):
        service.reserve_notice(event)


def test_new_recipient_cannot_inherit_authority(opted, settings):
    event = record()
    settings.OWNER_REPORTING_POLICY = replace(opted.policy, gmail="otherfixture@gmail.com")
    with pytest.raises(PermissionDenied):
        service.dashboard(opted.handle)
    with pytest.raises(PermissionDenied):
        service.reserve_notice(event)


def test_expired_session_and_challenge(enrolled):
    args = prepare(enrolled, "mailbox")
    with patch.object(service.timezone, "now", return_value=timezone.now() + timedelta(seconds=121)):
        with pytest.raises(PermissionDenied):
            service.complete(**args)
    Seat.objects.update(expires=timezone.now() - timedelta(seconds=1))
    with pytest.raises(PermissionDenied):
        service.dashboard(enrolled.handle)


def test_registration_handoff_is_minimal_and_once(opted, settings, mailoutbox):
    def memory_only(address, subject):
        message = EmailMessage(subject, "T-Career", "test@example.invalid", [address])
        return EmailBackend().send_messages([message]) == 1

    event = record()
    with pytest.raises(PermissionDenied):
        service.dispatch_notice(event)
    settings.OWNER_REGISTRATION_HANDOFF = memory_only
    assert service.dispatch_notice(event)
    with pytest.raises(PermissionDenied):
        service.dispatch_notice(event)
    assert len(mailoutbox) == 1
    assert mailoutbox[0].recipients() == [opted.policy.gmail]
    assert mailoutbox[0].subject == "New student registration"
    assert mailoutbox[0].body == "T-Career"


@pytest.mark.parametrize("change", ["withdraw", "suspend", "hold", "disable", "deadline", "adapter"])
def test_stop_between_reservation_and_handoff(opted, settings, change, monkeypatch):
    event = record()
    sent = []
    settings.OWNER_REGISTRATION_HANDOFF = lambda *args: sent.append(args)
    reserve = service.reserve_notice

    def interleaved(key):
        notice = reserve(key)
        if change == "withdraw":
            service.complete(**prepare(opted, "off:student"))
        elif change == "suspend":
            Seat.objects.update(suspended=True)
        elif change == "hold":
            settings.CORE_PRIVILEGE_HOLD = True
        elif change == "disable":
            settings.OWNER_REGISTRATION_DELIVERY = False
        elif change == "deadline":
            monkeypatch.setattr(service, "monotonic", lambda: float("inf"))
        elif change == "adapter":
            settings.OWNER_REGISTRATION_HANDOFF = None
        return notice

    monkeypatch.setattr(service, "reserve_notice", interleaved)
    with pytest.raises(PermissionDenied):
        service.dispatch_notice(event)
    assert not sent and Registration.objects.get(pk=event).reserved


def test_ambiguous_transport_never_retries(opted, settings):
    attempts = []

    def ambiguous(*args):
        attempts.append(True)
        raise TimeoutError("private transport detail")

    settings.OWNER_REGISTRATION_HANDOFF = ambiguous
    event = record()
    assert service.dispatch_notice(event) is False
    with pytest.raises(PermissionDenied):
        service.dispatch_notice(event)
    assert attempts == [True]


def test_hold_during_verification(lab, settings):
    args = prepare(lab, "enroll")
    def stop(*args):
        settings.CORE_PRIVILEGE_HOLD = True
    with patch.object(service, "verify_github", stop):
        with pytest.raises(PermissionDenied):
            service.complete(**args)
    assert not Decision.objects.exists()
