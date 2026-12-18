"""Failure and concurrency drills for the held QA account. No code grants access."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.core import mail
from django.db import connection, connections
from rest_framework.exceptions import PermissionDenied

from apps.audit.models import AuditLog
from apps.users.governance import attest
from apps.users.session_security import SessionRefreshToken
from common.audit import AuditService
from common.permission_service import PermissionService
from founder_security_settings import Staging
from test_founder_security_settings import (
    backups, device, held_account as held_account, pending_generator, reviewed, service,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def staged(case):
    flow = reviewed(case)
    proofs, codes = backups(case, flow)
    assert flow.run(case.access, "confirm", codes[0], proofs) == "staged_inactive"
    case.clock += 300
    return flow, codes[1:]


def sign(case, challenges):
    proofs = {name: key.sign(challenges[name]) for name, key in case.keys.items()}
    proofs["review"] = case.signer.sign(challenges["review"])
    return proofs


@pytest.mark.django_db(transaction=True)
def test_failure_before_start_commit_preserves_even_the_submitted_code(case, staged, monkeypatch):
    flow, codes = staged
    before = Staging.objects.get().data

    def unavailable(message):
        raise ConnectionError("synthetic notification outage")

    with monkeypatch.context() as patch:
        patch.setattr("founder_security_settings.notify", unavailable)
        with pytest.raises(ConnectionError):
            flow.run(case.access, "recover", case.password, recovery_code=codes[0])
    connection.close()
    restored = Staging.objects.get()
    assert restored.phase == "staged_inactive" and restored.data == before
    assert not restored.prior_device
    assert not AuditLog.objects.filter(action="qa.settings.recovery_pending").exists()
    fresh = service(case, case.verifier.pk)
    assert fresh.run(case.access, "recover", case.password, recovery_code=codes[0])


@pytest.mark.django_db(transaction=True)
def test_disconnect_and_commit_failure(case, staged, monkeypatch):
    flow, codes = staged
    before = Staging.objects.get().data
    pending = flow.run(case.access, "recover", case.password, recovery_code=codes[0])
    connection.close()
    restarted = service(case, case.verifier.pk)
    assert restarted.run(case.access, "resume", case.password) == pending
    proofs, new_codes = backups(case, restarted, sign(case, pending))

    def unavailable(**kwargs):
        raise RuntimeError("audit service unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(AuditService, "required", unavailable)
        with pytest.raises(RuntimeError, match="audit service unavailable"):
            restarted.run(case.access, "confirm", new_codes[0], proofs)
    connection.close()
    saved = Staging.objects.get()
    assert saved.phase == "backup_pending"
    assert saved.prior_device["sealed"] == before["sealed"]
    assert saved.prior_device["backups"] == {k: v for k, v in before["backups"].items() if k != "1"}
    assert len(saved.data["backups"]) == 8
    final = service(case, case.verifier.pk)
    assert final.run(case.access, "confirm", new_codes[0], proofs) == "staged_inactive"
    connection.close()
    saved.refresh_from_db()
    assert not saved.prior_device and saved.data["sealed"] != before["sealed"]
    assert len(saved.data["backups"]) == 7
    with pytest.raises(PermissionDenied):
        final.run(case.access, "confirm", new_codes[0], proofs)
    case.clock += 300
    with pytest.raises(PermissionDenied):
        final.run(case.access, "recover", case.password, recovery_code=codes[1])
    assert final.run(case.access, "recover", case.password, recovery_code=new_codes[1])
    assert not PermissionService.is_platform_admin(case.user)


@pytest.mark.parametrize("reason", ["cancel", "expired", "revoked", "locked"])
def test_interruption_preserves_unused_codes(case, staged, reason):
    flow, codes = staged
    original = Staging.objects.get().data
    pending = flow.run(case.access, "recover", case.password, recovery_code=codes[0])
    proofs = sign(case, pending)
    device(case, flow, proofs)
    if reason == "cancel":
        assert flow.run(case.access, "cancel") == "cancelled"
    elif reason == "expired":
        case.clock += 86400
        assert flow.run(case.access) == "staged_inactive"
    elif reason == "revoked":
        attest(case.verifier, case.user.pk, "revoked", "qa_fixture", "Withdrawn")
        assert flow.run(case.access) == "review_blocked"
    else:
        for _ in range(5):
            with pytest.raises(PermissionDenied):
                flow.run(case.access, "device", "bad", proofs)
        assert flow.run(case.access) == "locked"
    saved = Staging.objects.get()
    assert saved.phase == "staged_inactive" and not saved.prior_device
    assert saved.data["sealed"] == original["sealed"]
    assert len(saved.data["backups"]) == 6 and "1" not in saved.data["backups"]
    case.clock += 300
    with pytest.raises(PermissionDenied):
        flow.run(case.access, "recover", case.password, recovery_code=codes[0])
    if reason != "revoked":
        retry = flow.run(case.access, "recover", case.password, recovery_code=codes[1])
        assert retry != pending
        mixed = sign(case, retry)
        mixed["review"] = proofs["review"]
        with pytest.raises(PermissionDenied):
            flow.run(case.access, "send", proofs=mixed)


def test_last_code_lost_response_can_resume_but_cannot_replay(case, staged):
    flow, codes = staged
    for code in codes[:-1]:
        flow.run(case.access, "recover", case.password, recovery_code=code)
        assert flow.run(case.access, "cancel") == "cancelled"
        case.clock += 300
    flow.run(case.access, "recover", case.password, recovery_code=codes[-1])
    pending = Staging.objects.get()
    assert not pending.prior_device["backups"]
    fresh = service(case, case.verifier.pk)
    with pytest.raises(PermissionDenied):
        fresh.run(case.access, "recover", case.password, recovery_code=codes[-1])
    challenges = fresh.run(case.access, "resume", case.password)
    proofs, replacement = backups(case, fresh, sign(case, challenges))
    assert fresh.run(case.access, "confirm", replacement[0], proofs) == "staged_inactive"
    assert len(Staging.objects.get().data["backups"]) == 7
    assert not PermissionService.is_platform_admin(case.user)


def test_require_fresh_primary_and_independent_review(case, staged):
    flow, codes = staged
    for password, code in [(case.password, None), ("incorrect", codes[0])]:
        with pytest.raises(PermissionDenied):
            flow.run(case.access, "recover", password, recovery_code=code)
    assert len(Staging.objects.get().data["backups"]) == 7
    pending = flow.run(case.access, "recover", case.password, recovery_code=codes[0])
    proofs = sign(case, pending)
    sent = len(mail.outbox)
    for forged in [None, case.keys["dns"].sign(pending["review"])]:
        with pytest.raises(PermissionDenied):
            flow.run(case.access, "send", proofs={**proofs, "review": forged})
    assert len(mail.outbox) == sent
    other = str(SessionRefreshToken.for_user(case.user).access_token)
    with pytest.raises(PermissionDenied):
        flow.run(other, "resume", case.password)


@pytest.mark.django_db(transaction=True)
def test_only_one_concurrent_attempt_consumes_a_code(case, staged):
    _, codes = staged
    gate = Barrier(2, timeout=10)

    def submit(code):
        try:
            fresh = service(case, case.verifier.pk)
            gate.wait()
            fresh.run(case.access, "recover", case.password, recovery_code=code)
            return True
        except PermissionDenied:
            return False
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, codes[:2]))
    assert sorted(results) == [False, True]
    remaining = Staging.objects.get().prior_device["backups"]
    assert len(remaining) == 6 and str(results.index(True) + 1) not in remaining
    assert AuditLog.objects.filter(action="qa.settings.recovery_pending").count() == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lost", ["qr", "codes"])
def test_one_restart_after_lost_response_needs_fresh_review(case, staged, lost):
    flow, codes = staged
    original = flow.run(case.access, "recover", case.password, recovery_code=codes[0])
    proofs = sign(case, original)
    if lost == "qr":
        device(case, flow, proofs)
    else:
        _, lost_codes = backups(case, flow, proofs)
    before = Staging.objects.get()
    connection.close()
    fresh = service(case, case.verifier.pk)
    with pytest.raises(PermissionDenied):
        fresh.run(case.access, "restart_device", "incorrect")
    assert Staging.objects.get().data == before.data
    challenges = fresh.run(case.access, "restart_device", case.password)
    pending = Staging.objects.get()
    assert pending.issued == before.issued and pending.prior_device == before.prior_device
    assert len(pending.prior_device["backups"]) == 6
    assert not {"device", "sealed", "backups", "step", "mail"}.intersection(pending.data)
    new_proofs = sign(case, challenges)
    with pytest.raises(PermissionDenied):
        fresh.run(case.access, "reissue", proofs={**new_proofs, "review": proofs["review"]})
    assert fresh.run(case.access, "reissue", proofs=new_proofs).startswith(b"\x89PNG")
    assert Staging.objects.get().data["sealed"] != before.data["sealed"]
    with pytest.raises(PermissionDenied):
        fresh.run(case.access, "reissue", proofs=new_proofs)
    with pytest.raises(PermissionDenied):
        fresh.run(case.access, "restart_device", case.password)
    otp = pending_generator(case)
    assert fresh.run(case.access, "device", otp.generate(case.clock).decode(), new_proofs) == "next_time_step_required"
    case.clock += 30
    replacement = fresh.run(case.access, "device", otp.generate(case.clock).decode(), new_proofs)
    if lost == "codes":
        with pytest.raises(PermissionDenied):
            fresh.run(case.access, "confirm", lost_codes[0], new_proofs)
    assert fresh.run(case.access, "confirm", replacement[0], new_proofs) == "staged_inactive"
    assert not PermissionService.is_platform_admin(case.user)


def test_restart_cannot_extend_expiry_or_skip_mailbox(case, staged):
    flow, codes = staged
    challenges = flow.run(case.access, "recover", case.password, recovery_code=codes[0])
    with pytest.raises(PermissionDenied):
        flow.run(case.access, "restart_device", case.password)
    device(case, flow, sign(case, challenges))
    case.clock += 299
    restart = flow.run(case.access, "restart_device", case.password)
    case.clock += 1
    with pytest.raises(PermissionDenied):
        flow.run(case.access, "reissue", proofs=sign(case, restart))
    assert flow.run(case.access) == "staged_inactive"
    assert len(Staging.objects.get().data["backups"]) == 6


def test_changed_recovery_signer_invalidates_pending_case(case, staged):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    flow, codes = staged
    challenges = flow.run(case.access, "recover", case.password, recovery_code=codes[0])
    case.signer = Ed25519PrivateKey.generate()
    changed = service(case, case.verifier.pk)
    with pytest.raises(PermissionDenied):
        changed.run(case.access, "send", proofs=sign(case, challenges))
    assert changed.run(case.access) == "staged_inactive"
    assert len(Staging.objects.get().data["backups"]) == 6
