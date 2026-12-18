"""Held-account service tests, confined to the synthetic founder database."""
from concurrent.futures import ThreadPoolExecutor
import json
import secrets
from threading import Barrier
from types import SimpleNamespace
from uuid import UUID

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.core import mail
from django.db import connection, connections
from django.urls import reverse
from django.utils import timezone
import pytest
from rest_framework.exceptions import PermissionDenied
from rest_framework.test import APIClient
from rest_framework_simplejwt.exceptions import InvalidToken

from apps.audit.models import AuditLog
from apps.users.governance import attest
from apps.users.session_security import SessionRefreshToken, revoke_family
from apps.users.staff_access import identity
from apps.users.staff_models import StaffIdentityDecision
from apps.users.tests.factories import AdminFactory, UserFactory
from common.audit import AuditService
from common.permission_service import PermissionService
import founder_security_settings as lab
from founder_recovery_review import EnrollmentReview
from founder_mfa_review import generator

pytestmark = pytest.mark.django_db


@pytest.fixture(name="case")
def held_account(settings, monkeypatch):
    settings.CORE_PRIVILEGE_HOLD = True
    settings.CLASSROOM_LOCAL = True
    lab.require_lab()
    with connection.schema_editor() as schema:
        schema.create_model(lab.Staging)
    try:
        password = secrets.token_urlsafe()
        user = AdminFactory(role="super_admin", email="owner@example.invalid",
                            is_email_verified=True, password=password)
        refresh = SessionRefreshToken.for_user(user)
        keys = {name: Ed25519PrivateKey.generate() for name in lab.TARGETS}
        item = SimpleNamespace(user=user, password=password, access=str(refresh.access_token),
                               signer=Ed25519PrivateKey.generate(),
                               refresh=refresh, keys=keys, key=secrets.token_bytes(32), clock=1800000000)
        monkeypatch.setattr(lab, "time", SimpleNamespace(time=lambda: item.clock))
        yield item
    finally:
        with connection.schema_editor() as schema:
            schema.delete_model(lab.Staging)


def service(case, verifier=None):
    return lab.RestrictedSettings(case.user.pk, verifier,
                                  {n: k.public_key() for n, k in case.keys.items()}, case.key,
                                  recovery_review_key=case.signer.public_key())


def reviewed(case):
    # Pre-existing approval fixture, never an action available to the applicant.
    case.verifier = AdminFactory(email="reviewer@example.invalid", is_email_verified=True)
    case.decision = attest(case.verifier, case.user.pk, "verified", "qa_fixture", "Synthetic")
    return service(case, case.verifier.pk)


def begin(case, flow):
    pending = flow.run(case.access, "begin", case.password)
    return {key: case.keys[key].sign(value) for key, value in pending.items()}


def device(case, flow, proofs=None):
    if proofs is None:
        proofs = begin(case, flow)
    before = len(mail.outbox)
    assert flow.run(case.access, "send", proofs=proofs) == "address_pending"
    assert len(mail.outbox) == before+1 and mail.outbox[-1].to == [lab.ADDRESS]
    challenge = mail.outbox[-1].body
    assert challenge not in json.dumps(lab.Staging.objects.get().data)
    qr = flow.run(case.access, "address", challenge, proofs)
    assert qr.startswith(b"\x89PNG")
    with pytest.raises(PermissionDenied):
        flow.run(case.access, "address", challenge, proofs)
    return proofs, pending_generator(case)


def pending_generator(case):
    data = lab.Staging.objects.get().data
    sealed = bytes.fromhex(data["sealed"])
    secret = AESGCM(case.key).decrypt(sealed[:12], sealed[12:], ("tc-mfa-v1:" + data["device"]).encode())
    return generator(secret)


def backups(case, flow, proofs=None):
    proofs, device_key = device(case, flow, proofs)
    first = device_key.generate(case.clock).decode()
    assert flow.run(case.access, "device", first, proofs) == "next_time_step_required"
    with pytest.raises(PermissionDenied):
        flow.run(case.access, "device", first, proofs)
    case.clock += 60
    assert flow.run(case.access, "device", device_key.generate(case.clock).decode(), proofs) == "next_time_step_required"
    case.clock += 30
    codes = flow.run(case.access, "device", device_key.generate(case.clock).decode(), proofs)
    assert len(set(codes)) == 8
    return proofs, codes


def test_sole_owner_has_no_approval_path(case):
    flow = service(case)
    assert flow.run(case.access) == "independent_review_required"
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION="Bearer " + case.access)
    response = client.post("/api/v1/staff/management/identities/", {
        "account": str(case.user.pk), "status": "verified", "method": "qa_fixture", "remarks": "Self",
    }, format="json", secure=True)
    assert response.status_code == 403
    with pytest.raises(PermissionDenied):
        attest(case.user, case.user.pk, "verified", "qa_fixture", "Self")
    with pytest.raises(PermissionDenied):
        attest(UserFactory(is_verified=True), case.user.pk, "verified", "qa_fixture", "Other")
    for action in ("begin", "send", "address", "device", "confirm", "approve", "activate"):
        with pytest.raises(PermissionDenied):
            flow.run(case.access, action, case.password)
    assert not mail.outbox and not lab.Staging.objects.exists() and not identity(case.user)


def test_preexisting_denial_cannot_be_used_as_approval(case):
    reviewed(case)
    attest(case.verifier, case.user.pk, "rejected", "qa_fixture", "Rejected")
    flow = service(case, case.verifier.pk)
    assert flow.run(case.access) == "review_blocked"
    with pytest.raises(PermissionDenied):
        flow.run(case.access, "begin", case.password)
    assert not mail.outbox and not lab.Staging.objects.exists()


@pytest.mark.parametrize("held", [True, False])
def test_tied_decisions_never_authorize_even_if_verified_uuid_sorts_first(case, settings, held, monkeypatch):
    settings.CORE_PRIVILEGE_HOLD = held
    reviewer = AdminFactory(email="reviewer@example.invalid", is_email_verified=True)
    instant = timezone.now()
    monkeypatch.setattr(timezone, "now", lambda: instant)
    for pk, status in [(2, "verified"), (1, "revoked")]:
        StaffIdentityDecision.objects.create(pk=UUID(int=pk), status=status, holder=case.user,
                                             verifier=reviewer, method="qa_fixture", local_qa=True)
    with pytest.raises(PermissionDenied):
        if held:
            service(case, reviewer.pk).run(case.access, "begin", case.password)
        else:
            EnrollmentReview(case.access, lab.ADDRESS, case.password, case.clock)
    assert not mail.outbox and not lab.Staging.objects.exists()


def test_held_session_stages_only_once_without_expanding_access(case, settings):
    client = APIClient()
    login = client.post(reverse("users:login"), {"email": case.user.email, "password": case.password},
                        format="json", secure=True)
    assert login.status_code == 200
    case.access = login.json()["data"]["access"]
    client.credentials(HTTP_AUTHORIZATION="Bearer " + case.access)
    assert client.get("/api/v1/staff/management/accounts/", secure=True).status_code == 403
    flow = reviewed(case)
    proofs, codes = backups(case, flow)
    assert flow.run(case.access, "confirm", codes[0], proofs) == "staged_inactive"
    state = lab.Staging.objects.get()
    assert state.data["contact"] == lab.ADDRESS and len(state.data["backups"]) == 7
    assert "0" not in state.data["backups"]
    for action in ("begin", "confirm", "activate", "cancel"):
        with pytest.raises(PermissionDenied):
            flow.run(case.access, action, codes[0], proofs)
    case.user.refresh_from_db()
    assert case.user.email == "owner@example.invalid" and case.user.check_password(case.password)
    assert identity(case.user) == case.decision and not case.user.staff_appointments.exists()
    assert settings.CORE_PRIVILEGE_HOLD and not PermissionService.is_platform_admin(case.user)
    assert client.get(reverse("users:me"), secure=True).status_code == 200
    assert client.get("/api/v1/staff/management/accounts/", secure=True).status_code == 403
    assert client.post("/api/v1/staff/management/appointments/", {}, format="json", secure=True).status_code == 403
    events = AuditLog.objects.filter(action__startswith="qa.settings.")
    assert events.filter(action="qa.settings.staged_inactive").count() == 1
    log = str(list(events.values()))
    for value in [case.password, case.access, mail.outbox[0].body, *codes, state.data["sealed"]]:
        assert value not in log and value not in json.dumps(state.data.get("backups"))


@pytest.mark.parametrize("reason", ["different_user", "new_session", "revoked", "withdrawn",
                                    "demoted", "password", "expired", "forged", "different_reviewer"])
def test_recheck_before_delivery(case, reason):
    flow = reviewed(case)
    proofs = begin(case, flow)
    if reason == "different_user":
        case.access = str(SessionRefreshToken.for_user(AdminFactory()).access_token)
    elif reason == "new_session":
        case.access = str(SessionRefreshToken.for_user(case.user).access_token)
    elif reason == "revoked":
        revoke_family(case.user, str(case.refresh), None)
    elif reason == "withdrawn":
        attest(case.verifier, case.user.pk, "revoked", "qa_fixture", "Withdrawn")
    elif reason == "demoted":
        case.verifier.is_superuser = False
        case.verifier.save(update_fields=["is_superuser"])
    elif reason == "password":
        case.user.set_password(secrets.token_urlsafe())
        case.user.save(update_fields=["password"])
    elif reason == "expired":
        case.clock += 300
    elif reason == "forged":
        proofs["vps"] = proofs["github"]
    else:
        flow = service(case, case.user.pk)
    with pytest.raises((PermissionDenied, InvalidToken)):
        flow.run(case.access, "send", proofs=proofs)
    assert not mail.outbox


@pytest.mark.parametrize("gate", ["CORE_PRIVILEGE_HOLD", "CLASSROOM_LOCAL", "FREE_PILOT",
                                  "EMAIL_BACKEND", "DEPLOY_ENVIRONMENT"])
def test_lab_cannot_be_reused_in_another_environment(case, settings, gate):
    flow = reviewed(case)
    setattr(settings, gate, gate == "FREE_PILOT")
    with pytest.raises(PermissionDenied):
        flow.run(case.access)
    assert not lab.Staging.objects.exists()


@pytest.mark.parametrize("reason", ["expired", "cancel", "revoked", "locked"])
def test_pending_secrets_discarded(case, reason):
    flow = reviewed(case)
    proofs, _ = device(case, flow)
    if reason == "expired":
        case.clock += 300
        assert flow.run(case.access) == "eligible_for_rehearsal"
    if reason == "cancel":
        flow.run(case.access, "cancel")
        fresh = begin(case, flow)
        with pytest.raises(PermissionDenied):
            flow.run(case.access, "send", proofs=fresh)
        assert len(mail.outbox) == 1
        flow.run(case.access, "cancel")
    if reason == "revoked":
        attest(case.verifier, case.user.pk, "revoked", "qa_fixture", "Withdrawn")
        with pytest.raises(PermissionDenied):
            flow.run(case.access, "device", "invalid", proofs)
        assert flow.run(case.access) == "review_blocked"
    if reason == "locked":
        for _ in range(5):
            with pytest.raises(PermissionDenied):
                service(case, case.verifier.pk).run(case.access, "device", "invalid", proofs)
        assert flow.run(case.access) == "locked" and len(mail.outbox) == 2
        with pytest.raises(PermissionDenied):
            flow.run(case.access, "begin", case.password)
    assert lab.Staging.objects.get().data == {}


def test_no_sign_in_or_resend_after_failed_password_or_address(case):
    flow = reviewed(case)
    with pytest.raises(PermissionDenied):
        flow.run(case.access, "begin", "wrong")
    assert not mail.outbox
    proofs = begin(case, flow)
    flow.run(case.access, "send", proofs=proofs)
    for _ in range(4):
        with pytest.raises(PermissionDenied):
            flow.run(case.access, "address", "incorrect", proofs)
    assert flow.run(case.access) == "locked"
    assert not lab.Staging.objects.get().data


def test_finalization_requires_backup_and_atomic_audit(case, monkeypatch):
    flow = reviewed(case)
    proofs, codes = backups(case, flow)
    with pytest.raises(PermissionDenied):
        flow.run(case.access, "confirm", "0-" + "X"*32, proofs)

    def fail(**kwargs):
        raise RuntimeError("synthetic failure")

    with monkeypatch.context() as patch:
        patch.setattr(AuditService, "required", fail)
        with pytest.raises(RuntimeError, match="synthetic failure"):
            flow.run(case.access, "confirm", codes[0], proofs)
    row = lab.Staging.objects.get()
    assert row.phase == "backup_pending" and len(row.data["backups"]) == 8
    assert "contact" not in row.data and len(mail.outbox) == 1
    attest(case.verifier, case.user.pk, "revoked", "qa_fixture", "Withdrawn")
    with pytest.raises(PermissionDenied):
        flow.run(case.access, "confirm", codes[0], proofs)
    assert not lab.Staging.objects.get().data


@pytest.mark.django_db(transaction=True)
def test_concurrent_confirmation_claims_once(case):
    flow = reviewed(case)
    proofs, codes = backups(case, flow)
    gate = Barrier(2, timeout=10)

    def finish(code):
        try:
            gate.wait()
            return flow.run(case.access, "confirm", code, proofs)
        except PermissionDenied:
            return "denied"
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(finish, codes[:2])) == ["denied", "staged_inactive"]
    assert len(lab.Staging.objects.get().data["backups"]) == 7
    assert AuditLog.objects.filter(action="qa.settings.staged_inactive").count() == 1
