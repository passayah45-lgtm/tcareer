"""Generated device signatures, isolated PostgreSQL and no live secrets or network."""
import hashlib
import json
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from importlib import import_module
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import patch

import jwt
import pytest
from asgiref.sync import async_to_sync
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.twofactor.totp import TOTP
from django.apps import apps
from django.db import connection, connections
from django.db.migrations.exceptions import IrreversibleError
from fido2.cose import ES256
from fido2.utils import websafe_decode
from fido2.webauthn import (
    AttestationObject, AttestedCredentialData, AuthenticationResponse, AuthenticatorAssertionResponse,
    AuthenticatorAttestationResponse, AuthenticatorData, CollectedClientData, RegistrationResponse,
)
from rest_framework.exceptions import PermissionDenied
from rest_framework.test import APIClient
from rest_framework_simplejwt.exceptions import InvalidToken

from apps.audit.models import AuditLog
from apps.users import held_enrollment as service
from apps.users.models import HeldEnrollment
from apps.users.services import AuthService
from apps.users.session_security import SessionRefreshToken, revoke_family
from apps.users.tests.factories import AdminFactory
from common.audit import AuditUnavailable
from common.permission_service import PermissionService

pytestmark = pytest.mark.django_db
ORIGIN = "https://tcareerjobs.com"


def test_offline_codes_use_distinct_salts_and_are_spent_individually():
    state = {}
    codes = service.issue_codes(state)
    assert len({row["salt"] for row in state["codes"].values()}) == 8
    assert "salt" not in state
    with pytest.raises(PermissionDenied):
        service.consume(state, "0" + codes[1][1:])
    assert len(state["codes"]) == 8
    service.consume(state, codes[0])
    with pytest.raises(PermissionDenied):
        service.consume(state, codes[0])
    service.consume(state, codes[1])
    assert set(state["codes"]) == set("234567")


def test_existing_sealed_code_is_usable_only_once():
    salt = secrets.token_bytes(16)
    code = "4-" + secrets.token_hex(16)
    state = {"salt": salt.hex(), "codes": {"4": service.digest(salt, code)}}
    service.consume(state, code)
    with pytest.raises(PermissionDenied):
        service.consume(state, code)
    assert not state["codes"]


class Device:
    def __init__(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.kid = secrets.token_bytes(32)

    def reply(self, options, *, origin=ORIGIN, uv=True, rp=service.RP):
        request = options["publicKey"]
        registration = "user" in request
        kind = "webauthn.create" if registration else "webauthn.get"
        client = CollectedClientData.create(kind, websafe_decode(request["challenge"]), origin)
        flags = AuthenticatorData.FLAG.UP
        if uv:
            flags |= AuthenticatorData.FLAG.UV
        rp_hash = hashlib.sha256(rp.encode()).digest()
        if registration:
            credential = AttestedCredentialData.create(
                bytes(16), self.kid, ES256.from_cryptography_key(self.key.public_key()))
            data = AuthenticatorData.create(rp_hash, flags | AuthenticatorData.FLAG.AT, 0, credential)
            response = AuthenticatorAttestationResponse(
                client_data=client, attestation_object=AttestationObject.create("none", data, {}))
            return dict(RegistrationResponse(raw_id=self.kid, response=response))
        data = AuthenticatorData.create(rp_hash, flags, 1)
        signature = self.key.sign(data + client.hash, ec.ECDSA(hashes.SHA256()))
        response = AuthenticatorAssertionResponse(client_data=client, authenticator_data=data, signature=signature)
        return dict(AuthenticationResponse(raw_id=self.kid, response=response))


class Case:
    def __init__(self, settings):
        self.password = secrets.token_urlsafe()
        self.user = AdminFactory(role="super_admin", password=self.password, is_email_verified=True)
        self.refresh = SessionRefreshToken.for_user(self.user)
        self.signer = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.policy = dict(owner=str(self.user.pk), created=self.user.created_at.isoformat(),
                           issuer="https://issuer.example.invalid", binding=secrets.token_hex(32),
                           public_key=self.signer.public_key(), origin=ORIGIN, key=secrets.token_bytes(32))
        settings.HELD_MFA_POLICY = self.policy
        settings.CORE_PRIVILEGE_HOLD = True
        self.now = int(time.time())

    def state(self):
        sealed = bytes(HeldEnrollment.objects.get(owner=self.user).sealed)
        aad = json.dumps([service.AUDIENCE, str(self.user.pk), self.policy["binding"], ORIGIN,
                          self.user.email, self.user.password, self.policy["issuer"]]).encode()
        return json.loads(AESGCM(self.policy["key"]).decrypt(sealed[:12], sealed[12:], aad))

    def receipt(self, operation, **changes):
        version = self.state()["version"] if HeldEnrollment.objects.filter(owner=self.user).exists() else 0
        stamp = min(self.now, int(time.time()))
        values = dict(sub=str(self.user.pk), sid=self.refresh["sid"], action=operation, version=version,
                      iss=self.policy["issuer"], aud=service.AUDIENCE,
                      binding=self.policy["binding"], origin=ORIGIN, auth_time=stamp, iat=stamp,
                      exp=stamp+120, amr=["dns", "github", "vps", "mfa", "contact"])
        values.update(changes)
        def issue(context):
            values.setdefault("nonce", context["nonce"])
            return jwt.encode(values, self.signer, algorithm="RS256")
        return issue

    def call(self, action, proof=None, **kwargs):
        return service.stage(str(self.refresh.access_token), action, issuer=proof or self.receipt(action), **kwargs)

    def begin(self):
        return self.call("begin", password=self.password)


@pytest.fixture
def case(settings, monkeypatch):
    c = Case(settings)
    monkeypatch.setattr(service, "time", SimpleNamespace(time=lambda: c.now))
    return c


@contextmanager
def advanced_clock(case, seconds):
    case.now += seconds

    class Later(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.fromtimestamp(case.now, tz)

    with (
        patch("jwt.api_jwt.datetime", Later),
        patch("rest_framework_simplejwt.tokens.aware_utcnow", return_value=Later.now(timezone.utc)),
        patch.object(time, "time", return_value=case.now),
    ):
        yield


@pytest.mark.parametrize("invalid", [
    {"amr": ["mfa"]}, {"sid": "another"}, {"sub": "another"}, {"origin": "https://localhost"},
    {"version": 1}, {"binding": "another"}, {"action": "register"}, {"exp": 1}, {"aud": "pilot"},
    {"nonce": "previous-request"},
])
def test_bound_receipt_is_mandatory(case, invalid):
    with pytest.raises(PermissionDenied):
        case.call("begin", proof=case.receipt("begin", **invalid), password=case.password)
    assert not HeldEnrollment.objects.exists()


def test_requires_policy_pin_hold_and_reset_guard(case, settings):
    proof = case.receipt("begin")
    for policy in (None, dict(case.policy, created="wrong")):
        settings.HELD_MFA_POLICY = policy
        with pytest.raises(PermissionDenied):
            case.call("begin", proof=proof, password=case.password)
    settings.HELD_MFA_POLICY = case.policy
    settings.CORE_PRIVILEGE_HOLD = False
    with pytest.raises(PermissionDenied):
        case.begin()
    settings.CORE_PRIVILEGE_HOLD = True
    with patch.object(service, "allows_email_reset", return_value=True), pytest.raises(PermissionDenied):
        case.begin()
    assert not HeldEnrollment.objects.exists()


@pytest.mark.parametrize("invalid", [{"uv": False}, {"origin": "https://tcareer-check.localhost"},
                                     {"rp": "tcareer-check.localhost"}])
def test_deny_practice_credentials_and_missing_verification(case, invalid):
    response = Device().reply(case.begin(), **invalid)
    with pytest.raises(PermissionDenied):
        case.call("register", response=response)
    assert case.state()["step"] == "register" and not case.state()["keys"]


def test_replay_and_session_revocation(case):
    proof = case.receipt("begin")
    options = case.call("begin", proof=proof, password=case.password)
    with pytest.raises(PermissionDenied):
        case.call("begin", proof=proof, password=case.password)
    revoke_family(case.user, str(case.refresh), case.refresh.access_token)
    with pytest.raises(InvalidToken):
        case.call("register", response=Device().reply(options))


def test_abuse_limit_and_reauth(case):
    for _ in range(5):
        with pytest.raises(PermissionDenied):
            case.call("begin", password="wrong")
    with pytest.raises(PermissionDenied):
        case.begin()
    assert case.state()["locked"] == case.now + 300
    assert AuditLog.objects.filter(action="owner.enroll.begin", metadata__outcome="denied").count() == 5


def test_expired_ceremony_drops_pending_data_and_preserves_rollback_guard(case):
    guard = import_module("apps.users.migrations.0015_held_enrollment").preserve_custody
    guard(apps, connection.schema_editor())
    request = case.begin()
    device = Device()
    challenge = case.call("register", response=device.reply(request))
    with advanced_clock(case, 121), pytest.raises(PermissionDenied):
        case.call("prove", response=device.reply(challenge))
    assert case.state()["step"] == "new" and "keys" not in case.state()
    with pytest.raises(IrreversibleError):
        guard(apps, connection.schema_editor())


@pytest.mark.django_db(transaction=True)
def test_parallel_use_of_same_signed_receipt_commits_once(case):
    if connection.vendor != "postgresql":
        pytest.skip("Requires PostgreSQL row locks")
    proof = case.receipt("begin")
    token = str(case.refresh.access_token)
    barrier = Barrier(2)

    def attempt():
        try:
            barrier.wait(timeout=10)
            service.stage(token, "begin", issuer=proof, password=case.password)
            return True
        except PermissionDenied:
            return False
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as workers:
        results = [workers.submit(attempt) for _ in range(2)]
        assert sum(result.result(timeout=20) for result in results) == 1
    assert case.state()["version"] == 1
    assert AuditLog.objects.filter(action="owner.enroll.begin").count() == 1


@pytest.mark.parametrize("asynchronous", [False, True])
def test_sign_in_hash_upgrade_preserves_recovery_state(case, settings, asynchronous):
    case.begin()
    original = case.state()
    previous_hash = case.user.password
    settings.PASSWORD_HASHERS = [
        "django.contrib.auth.hashers.PBKDF2PasswordHasher", *settings.PASSWORD_HASHERS,
    ]
    check = async_to_sync(case.user.acheck_password) if asynchronous else case.user.check_password
    assert not check(secrets.token_urlsafe(32))
    assert case.user.password == previous_hash and case.state() == original
    assert check(case.password)
    assert case.user.password != previous_hash and case.state() == original
    case.user.refresh_from_db()
    assert case.state() == original
    assert AuditLog.objects.filter(action="owner.enroll.rewrap").count() == 1
    with pytest.raises(InvalidToken):
        case.call("status")


def test_hash_upgrade_rolls_back_with_failed_audit(case, settings):
    case.begin()
    original = case.state()
    previous_hash = case.user.password
    settings.PASSWORD_HASHERS = [
        "django.contrib.auth.hashers.PBKDF2PasswordHasher", *settings.PASSWORD_HASHERS,
    ]
    with patch.object(service.AuditService, "required", side_effect=AuditUnavailable), pytest.raises(AuditUnavailable):
        case.user.check_password(case.password)
    assert case.user.password == previous_hash
    case.user.refresh_from_db()
    assert case.user.password == previous_hash and case.state() == original


@pytest.mark.parametrize("fault", ["missing", "owner", "binding", "key", "audit"])
def test_password_change_and_enrollment_rewrap_fail_together(case, settings, fault):
    case.begin()
    original = bytes(HeldEnrollment.objects.get(owner=case.user).sealed)
    new = secrets.token_urlsafe(32)
    if fault == "audit":
        with patch.object(service.AuditService, "required", side_effect=AuditUnavailable), pytest.raises(AuditUnavailable):
            AuthService.change_password(case.user, case.password, new)
    else:
        replacement = secrets.token_bytes(32) if fault == "key" else secrets.token_hex(32)
        settings.HELD_MFA_POLICY = None if fault == "missing" else {**case.policy, fault: replacement}
        with pytest.raises(PermissionDenied):
            AuthService.change_password(case.user, case.password, new)
    case.user.refresh_from_db()
    assert case.user.check_password(case.password) and not case.user.check_password(new)
    assert bytes(HeldEnrollment.objects.get(owner=case.user).sealed) == original
    assert not AuditLog.objects.filter(action="owner.enroll.rewrap").exists()
    settings.HELD_MFA_POLICY = case.policy
    assert case.call("status") == "pending"


def test_password_change_during_enrollment_cannot_transfer_challenge(case):
    challenge = case.begin()
    prior = case.state()
    stale = case.user
    new = secrets.token_urlsafe(32)
    AuthService.change_password(stale, case.password, new)
    case.user = type(stale).objects.get(pk=stale.pk)
    assert case.state() == prior
    # Simulate authentication immediately before another transaction committed.
    with patch.object(service.SessionAuthentication, "get_user", return_value=stale), pytest.raises(PermissionDenied):
        case.call("status")
    case.refresh = SessionRefreshToken.for_user(case.user)
    with pytest.raises(PermissionDenied):
        case.call("register", response=Device().reply(challenge))
    assert case.state()["keys"] == []
    with advanced_clock(case, 121):
        case.refresh = SessionRefreshToken.for_user(case.user)
        assert case.call("begin", password=new)["publicKey"]["challenge"]


def test_staged_recovery_requires_new_backup_proof_and_code(case, mailoutbox):
    first, second = Device(), Device()
    one = case.begin()
    next_step = case.call("register", response=first.reply(one))
    with pytest.raises(PermissionDenied):
        case.call("prove", response=second.reply(next_step))
    two = case.call("prove", response=first.reply(next_step))
    with pytest.raises(PermissionDenied):
        case.call("register", response=first.reply(two))
    challenge = case.call("register", response=second.reply(two))
    qr = case.call("prove", response=second.reply(challenge))
    assert qr["qr_png"].startswith("iVBOR")
    seed = bytes.fromhex(case.state()["seed"])
    totp = TOTP(seed, 6, hashes.SHA1(), 30)
    pin = totp.generate(case.now).decode()
    assert case.call("totp", code=pin) == "next_code"
    with pytest.raises(PermissionDenied):
        case.call("totp", code=pin)
    case.now += 30
    codes = case.call("totp", code=totp.generate(case.now).decode())["recovery_codes"]
    assert len(set(codes)) == 8
    assert not any(c in json.dumps(case.state()) for c in codes)
    assert case.call("confirm_codes", code=codes[0]) == "waiting"
    assert case.state()["ready"] == case.now + 48*3600
    with pytest.raises(PermissionDenied):
        case.call("recheck", password=case.password)
    with advanced_clock(case, 48 * 3600):
        with pytest.raises(InvalidToken):
            case.call("recheck", password=case.password)
        case.refresh = SessionRefreshToken.for_user(case.user)
        recovery = case.call("recheck", password=case.password)
        signed = second.reply(recovery)
        with pytest.raises(PermissionDenied):
            case.call("verify_recovery", response=signed, code=codes[0])
        assert case.state()["step"] == "waiting" and case.state()["errors"] == 1
        recovery = case.call("recheck", password=case.password)
        with pytest.raises(PermissionDenied):
            case.call("verify_recovery", response=signed, code=codes[1])
        recovery = case.call("recheck", password=case.password)
        signed = second.reply(recovery)
        with patch.object(service.AuditService, "required", side_effect=AuditUnavailable), pytest.raises(AuditUnavailable):
            case.call("verify_recovery", response=signed, code=codes[1])
        assert len(case.state()["codes"]) == 7
        assert case.call("verify_recovery", response=signed, code=codes[1]) == "verified_inactive"
    case.user.refresh_from_db()
    assert case.user.check_password(case.password) and not PermissionService.is_platform_admin(case.user)
    assert len(case.state()["codes"]) == 6 and not mailoutbox
    # Exercise the real authenticated route with no access to the original
    # inbox. This is NOT a lost-password authorization or factor activation.
    before = case.state()
    new = "Aa1!" + secrets.token_urlsafe(32)
    client = APIClient()
    case.refresh = SessionRefreshToken.for_user(case.user)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {case.refresh.access_token}")
    response = client.post("/api/v1/auth/change-password/", {
        "current_password": case.password, "new_password": new, "new_password_confirm": new,
    }, format="json")
    assert response.status_code == 204
    case.user.refresh_from_db()
    assert case.user.check_password(new) and not case.user.check_password(case.password)
    assert case.state() == before and not PermissionService.is_platform_admin(case.user)
    with pytest.raises(InvalidToken):
        case.call("status")
    case.refresh = SessionRefreshToken.for_user(case.user)
    assert case.call("status") == "verified_inactive"
    assert AuditLog.objects.filter(action="owner.enroll.rewrap").count() == 1 and not mailoutbox
    history = json.dumps(list(AuditLog.objects.values_list("metadata", flat=True)))
    assert all(value not in history for value in [seed.hex(), *codes, case.password, new, qr["qr_png"]])
