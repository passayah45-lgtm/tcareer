"""Acceptance with synthetic provider and device assertions. No networking or real users."""
import json
import secrets
import time
from types import SimpleNamespace
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ed25519, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.core import mail
from django.db import connection
from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError

from apps.audit.models import AuditLog
from apps.users.session_security import SessionRefreshToken
from apps.users.staff_access import identity
from apps.users.tests.factories import UserFactory
from common.audit import AuditUnavailable
from common.permission_service import PermissionService
import founder_custody_review as review
from founder_accounts_review import PURPOSES

pytestmark = pytest.mark.django_db


@pytest.fixture
def case(settings, monkeypatch):
    settings.CLASSROOM_LOCAL = True
    settings.CORE_PRIVILEGE_HOLD = True
    review.require_lab()
    with connection.schema_editor() as schema:
        schema.create_model(review.Claim)
    try:
        users = {}
        password = secrets.token_urlsafe()
        for role in PURPOSES:
            owner = role == "super_admin"
            users[role] = UserFactory(role=role, username=role, is_staff=owner, is_superuser=owner,
                                      is_verified=True, is_email_verified=True,
                                      email=("owner" if owner else role) + "@example.invalid",
                                      password=password if owner else secrets.token_urlsafe())
        principal = users["super_admin"]
        observers = {k: ed25519.Ed25519PrivateKey.generate() for k in review.TARGETS}
        signer = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        key = secrets.token_bytes(32)
        service = review.Custody(principal.pk, uuid4(), {k: u.pk for k, u in users.items()},
                                 {k: v.public_key() for k, v in observers.items()}, signer.public_key(), key)
        refresh = SessionRefreshToken.for_user(principal)
        context = SimpleNamespace(flow=service, user=principal, password=password, roster=users,
                                  observers=observers, signer=signer, key=key, now=int(time.time()),
                                  session=refresh, access=str(refresh.access_token))
        monkeypatch.setattr(review, "time", SimpleNamespace(time=lambda: context.now))
        yield context
    finally:
        with connection.schema_editor() as schema:
            schema.delete_model(review.Claim)


def prove(case, phase="new", **changes):
    nonce = case.flow.run(case.access, "begin", case.password)
    payload = dict(iss=review.ISSUER, aud=review.AUDIENCE, sub=str(case.user.pk), nonce=nonce,
                   sid=case.session["sid"], purpose=phase, iat=case.now, auth_time=case.now,
                   exp=case.now + 120, amr=["mfa", "webauthn", "user_verified"],
                   devices=["primary-device-test", "backup-device-test"])
    payload.update(changes)
    assertion = jwt.encode(payload, case.signer, algorithm="RS256")
    proofs = {k: v.sign(review.challenge(nonce, k)) for k, v in case.observers.items()}
    assert case.flow.run(case.access, "prove", proofs=proofs, assertion=assertion) == "receipt_required"
    code = mail.outbox[-1].body
    assert code not in json.dumps(review.Claim.objects.get().pending)
    return case.flow.run(case.access, "mail", code)


def setup_device(case):
    assert prove(case).startswith(b"\x89PNG")
    sealed = bytes.fromhex(review.Claim.objects.get().pending["sealed"])
    seed = AESGCM(case.key).decrypt(sealed[:12], sealed[12:], ("tc-mfa-v1:" + str(case.user.pk)).encode())
    device = review.generator(seed)
    first = device.generate(case.now).decode()
    assert case.flow.run(case.access, "otp", first) == "next_step"
    with pytest.raises(PermissionDenied):
        case.flow.run(case.access, "otp", first)
    case.now += 30
    codes = case.flow.run(case.access, "otp", device.generate(case.now).decode())
    case.offline = codes[1]
    assert case.flow.run(case.access, "save", codes[0]) == "waiting"
    row = review.Claim.objects.get()
    assert len(row.device["backups"]) == 7 and not any(c in json.dumps(row.device) for c in codes)
    assert row.ready == case.now + 48 * 3600
    return device


def complete(case):
    device = setup_device(case)
    with pytest.raises(PermissionDenied):
        case.flow.run(case.access, "begin", case.password)
    # Move the fixture deadline, not JWT validation or the workstation clock.
    review.Claim.objects.update(ready=case.now)
    case.now += 30
    case.session = SessionRefreshToken.for_user(case.user)
    case.access = str(case.session.access_token)
    issued = int(time.time())
    assert prove(case, "waiting", iat=issued, auth_time=issued, exp=issued+120) == "fresh_otp_required"
    otp = device.generate(case.now).decode()
    assert case.flow.run(case.access, "confirm", otp) == "control_proved"
    return otp


def test_wait_reproof_and_no_staff_authority(case):
    otp = complete(case)
    with pytest.raises(PermissionDenied):
        case.flow.run(case.access, "confirm", otp)
    assert not PermissionService.is_platform_admin(case.user) and identity(case.user) is None
    assert AuditLog.objects.filter(action="qa.custody.confirm", metadata__outcome="success").count() == 1


def test_lost_primary_requires_prebound_device_and_atomic_code_claim(case, monkeypatch):
    complete(case)

    def assertion(device):
        now = int(time.time())
        payload = dict(iss=review.ISSUER, aud=review.AUDIENCE, sub=str(case.user.pk),
                       nonce=review.Claim.objects.get().device["recovery_nonce"], purpose="recovery_freeze",
                       sid="no-session", iat=now, exp=now+120, auth_time=now,
                       amr=["mfa", "webauthn", "user_verified"], devices=[device])
        return jwt.encode(payload, case.signer, algorithm="RS256")

    with pytest.raises(PermissionDenied):
        case.flow.recovery_freeze(assertion("unknown-device-test"), case.offline)
    with pytest.raises(PermissionDenied):
        case.flow.recovery_freeze(assertion("backup-device-test"), "invalid")
    proof = assertion("backup-device-test")
    with monkeypatch.context() as patch:
        def unavailable(**kwargs):
            raise AuditUnavailable()
        patch.setattr(review.AuditService, "required", unavailable)
        with pytest.raises(AuditUnavailable):
            case.flow.recovery_freeze(proof, case.offline)
    assert len(review.Claim.objects.get().device["backups"]) == 7
    assert case.flow.recovery_freeze(proof, case.offline) == "frozen"
    assert len(review.Claim.objects.get().device["backups"]) == 6
    with pytest.raises(PermissionDenied):
        case.flow.recovery_freeze(proof, case.offline)
    with pytest.raises(TokenError):
        SessionRefreshToken(str(case.session))
    case.user.refresh_from_db()
    assert case.user.check_password(case.password)
    assert not PermissionService.is_platform_admin(case.user) and identity(case.user) is None


@pytest.mark.parametrize("changes", [
    {"amr": ["mfa"]}, {"devices": ["primary-device-test"] * 2},
    {"nonce": "unrelated"}, {"purpose": "waiting"}, {"sid": "another-session"},
    {"sub": "another-user"}, {"exp": 1},
])
def test_invalid_gateway_evidence(case, changes):
    with pytest.raises(PermissionDenied):
        prove(case, **changes)
    assert not mail.outbox and not review.Claim.objects.get().device


def test_freeze_audit_failure_and_atomic_revocation(case, monkeypatch):
    setup_device(case)
    other = SessionRefreshToken.for_user(case.user)
    unrelated = SessionRefreshToken.for_user(case.roster["student"])
    access = str(other.access_token)
    auth = review.SessionAuthentication()
    with monkeypatch.context() as patch:
        def fail(**kwargs):
            raise AuditUnavailable()
        patch.setattr(review.AuditService, "required", fail)
        with pytest.raises(AuditUnavailable):
            case.flow.run(case.access, "freeze", case.password)
    assert review.Claim.objects.get().phase == "waiting"
    assert auth.get_user(auth.get_validated_token(access)) == case.user
    assert case.flow.run(case.access, "freeze", case.password) == "frozen"
    for token in (case.access, access):
        with pytest.raises(InvalidToken):
            auth.get_user(auth.get_validated_token(token))
    for token in (case.session, other):
        with pytest.raises(TokenError):
            SessionRefreshToken(str(token))
    assert SessionRefreshToken(str(unrelated))
    assert not PermissionService.is_platform_admin(case.user)


def test_role_drift_and_attempt_lock(case):
    for _ in range(5):
        with pytest.raises(PermissionDenied):
            case.flow.run(case.access, "begin", "not-it")
    with pytest.raises(PermissionDenied):
        case.flow.run(case.access, "begin", case.password)
    assert review.Claim.objects.get().locked > case.now
    user = case.roster["instructor"]
    user.is_active = False
    user.save(update_fields=["is_active"])
    case.now += 301
    with pytest.raises(PermissionDenied):
        case.flow.run(case.access, "begin", case.password)
