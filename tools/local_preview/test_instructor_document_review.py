"""No uploaded personal information or live verification actions."""
import io
import json
from datetime import timedelta
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from django.contrib.auth.models import Group, Permission
from django.core import mail
from django.utils import timezone
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.audit.models import AuditLog
from apps.profiles.models import InstructorProfile
from apps.users.tests.factories import UserFactory
from instructor_document_review import Document, ReviewVault, VerificationRequest, scan_local

pytestmark = pytest.mark.django_db


@pytest.fixture
def setup(tmp_path):
    teacher = UserFactory(role="instructor", is_email_verified=True)
    profile, _ = InstructorProfile.objects.get_or_create(user=teacher)
    reviewer = UserFactory(is_email_verified=True)
    reviewers = Group.objects.get_or_create(name="verification_staff")[0]
    reviewers.permissions.add(Permission.objects.get(content_type__app_label="verification",
                                                   codename="view_identityverificationdocument"))
    reviewer.groups.add(reviewers)
    case = VerificationRequest.objects.create(
        subject_type="instructor", subject_id=profile.pk, submitted_by=teacher, assigned_to=reviewer)
    out = io.BytesIO()
    Image.new("RGB", (4, 4)).save(out, format="PNG")
    vault = ReviewVault(tmp_path, scanner=lambda data: data == out.getvalue())
    return vault, teacher, reviewer, case, out.getvalue()


def file(raw):
    return SimpleUploadedFile("sample.png", raw, content_type="image/png")


def staged(setup):
    vault, teacher, reviewer, case, raw = setup
    doc = vault.submit(teacher, case.pk, file(raw))
    case.status = "under_review"
    case.save()
    return vault, reviewer, case, doc


def test_only_ciphertext_and_audited_open(setup):
    vault, reviewer, case, doc = staged(setup)
    path = vault.root / doc.hex
    assert setup[-1] not in path.read_bytes()
    assert vault.review(reviewer, case.pk, doc) == setup[-1]
    assert AuditLog.objects.filter(action="test_document_opened").count() == 1
    path.write_bytes(b"x" * path.stat().st_size)
    with pytest.raises(InvalidTag):
        vault.review(reviewer, case.pk, doc)


@pytest.mark.parametrize("change", ["closed", "different", "self", "inactive", "revoked", "hold", "superseded",
                                    "no_explicit_grant", "unverified"])
def test_recheck_access(setup, settings, change):
    vault, reviewer, case, doc = staged(setup)
    if change == "closed":
        case.status = "approved"
    elif change == "different":
        case.assigned_to = UserFactory()
    elif change == "self":
        reviewer = case.assigned_to = setup[1]
        reviewer.groups.add(Group.objects.get(name="verification_staff"))
    elif change == "inactive":
        reviewer.is_active = False
        reviewer.save()
    elif change == "revoked":
        reviewer.groups.clear()
    elif change == "no_explicit_grant":
        reviewer.groups.get().permissions.clear()
    elif change == "unverified":
        reviewer.is_email_verified = False
        reviewer.save()
    elif change == "hold":
        settings.CORE_PRIVILEGE_HOLD = True
    else:
        Document.objects.filter(pk=doc).update(is_active=False)
    case.save()
    with pytest.raises(PermissionError):
        vault.review(reviewer, case.pk, doc)


@pytest.mark.parametrize("result", [None, False, "pending", "no scanner"])
def test_quarantine(setup, result):
    vault, teacher, _, case, raw = setup
    vault.scan = None if result == "no scanner" else lambda data: result
    with pytest.raises(PermissionError):
        vault.submit(teacher, case.pk, file(raw))
    assert not list(vault.root.iterdir()) and not Document.objects.exists()


def test_malformed_image_and_foreign_upload(setup):
    vault, teacher, _, case, raw = setup
    vault.scan = lambda data: True
    with pytest.raises(OSError):
        vault.submit(teacher, case.pk, file(b"not an image"))
    with pytest.raises(PermissionError):
        vault.submit(UserFactory(role="instructor"), case.pk, file(raw))
    assert not list(vault.root.iterdir())


def clock(when):
    return patch("django.utils.timezone.now", return_value=when)


@pytest.mark.parametrize("status", ["submitted", "under_review", "more_info_required"])
def test_expiry_and_old_snapshot_cannot_resurrect(setup, status):
    vault, reviewer, case, doc = staged(setup)
    case.status = status
    case.save()
    vault.backup(case.pk, doc)
    cutoff = case.submitted_at + timedelta(days=90)
    path = vault.root / doc.hex
    history = vault.history / doc.hex
    old, previous = path.read_bytes(), history.read_bytes()
    assert old != previous and setup[-1] not in previous
    with clock(cutoff - timedelta(microseconds=1)):
        assert vault.sweep(case.pk, doc) == "retained"
    with clock(cutoff):
        with pytest.raises(PermissionError):
            vault.review(reviewer, case.pk, doc)
        assert vault.sweep(case.pk, doc) == "deleted"
        assert not path.exists() and history.exists()
        assert not Document.objects.get(pk=doc).is_active
        assert AuditLog.objects.filter(action="test_evidence_deleted").count() == 1
    # Simulate rollback of both the business DB and the data volume to before
    # deletion, including its clock. The external register is never rolled back.
    case.status = "under_review"
    case.save()
    Document.objects.filter(pk=doc).update(is_active=True)
    path.write_bytes(old)
    with pytest.raises(PermissionError):
        vault.review(reviewer, case.pk, doc)
    path.unlink()
    with pytest.raises(PermissionError):
        vault.restore(case.pk, doc)
    with clock(cutoff + timedelta(days=30) - timedelta(seconds=1)):
        assert vault.sweep(case.pk, doc) == "deleted"
        assert history.exists()
    with clock(cutoff + timedelta(days=30)):
        assert vault.sweep(case.pk, doc) == vault.sweep(case.pk, doc) == "expired"
        assert not history.exists()
        assert AuditLog.objects.filter(action="test_evidence_backup_expired").count() == 1
    assert not mail.outbox


@pytest.mark.parametrize("status,day,deadline", [("approved", 7, 37), ("rejected", 81, 90)])
def test_closed_case_appeal_window_is_not_download_access(setup, status, day, deadline):
    vault, reviewer, case, doc = staged(setup)
    case.status = status
    case.reviewed_at = case.submitted_at + timedelta(days=day)
    case.save()
    cutoff = case.submitted_at + timedelta(days=deadline)
    with clock(cutoff - timedelta(seconds=1)):
        assert vault.sweep(case.pk, doc) == "retained"
        with pytest.raises(PermissionError):
            vault.review(reviewer, case.pk, doc)
    with clock(cutoff):
        assert vault.sweep(case.pk, doc) == "deleted"
    case.refresh_from_db()
    assert case.status == status and case.reviewed_at
    assert not (vault.root / doc.hex).exists()


def test_restore_requires_live_key_and_valid_backup(setup):
    vault, reviewer, case, doc = staged(setup)
    vault.backup(case.pk, doc)
    assert len(list(vault.history.iterdir())) == 1
    archive = vault.history / doc.hex
    original = archive.read_bytes()
    path = vault.root / doc.hex
    with pytest.raises(FileExistsError):
        vault.restore(case.pk, doc)
    path.unlink()
    archive.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
    with pytest.raises(InvalidTag):
        vault.restore(case.pk, doc)
    archive.write_bytes(original)
    with patch.object(vault, "scan", return_value=False), pytest.raises(PermissionError):
        vault.restore(case.pk, doc)
    assert not path.exists()
    vault.restore(case.pk, doc)
    assert vault.review(reviewer, case.pk, doc) == setup[-1]
    assert AuditLog.objects.filter(action="test_evidence_restored").count() == 1
    path.unlink()
    (vault.register.directory / doc.hex).unlink()
    with pytest.raises(FileNotFoundError):
        vault.restore(case.pk, doc)
    assert not path.exists()


def test_no_deletion_or_release_of_bytes_when_audit_fails(setup):
    vault, reviewer, case, doc = staged(setup)
    with patch("instructor_document_review.AuditService.required", side_effect=RuntimeError):
        with pytest.raises(RuntimeError):
            vault.review(reviewer, case.pk, doc)
        with clock(case.submitted_at + timedelta(days=91)), pytest.raises(RuntimeError):
            vault.sweep(case.pk, doc)
    assert (vault.root / doc.hex).exists()
    assert vault.review(reviewer, case.pk, doc) == setup[-1]


def test_https_and_private_response_only(setup, rf, settings):
    vault, teacher, reviewer, case, raw = setup
    insecure = rf.post("/", {"file": file(raw)})
    insecure.user = teacher
    with pytest.raises(PermissionError):
        vault.secure_request(insecure, case.pk)
    settings.FILE_UPLOAD_MAX_MEMORY_SIZE = 1
    request = rf.post("/", {"file": file(raw)}, secure=True)
    request.user = teacher
    receipt = vault.secure_request(request, case.pk)
    assert receipt.status_code == 201 and not receipt.content
    doc = Document.objects.get()
    assert "sample" not in doc.file_name and doc.file_name not in doc.s3_key
    case.status = "under_review"
    case.save()
    request = rf.get("/", secure=True)
    request.user = teacher
    with pytest.raises(PermissionError):
        vault.secure_request(request, case.pk, doc.pk)
    assert AuditLog.objects.filter(action="test_document_denied").exists()
    request.user = reviewer
    response = vault.secure_request(request, case.pk, doc.pk)
    assert response.content == raw and response["Content-Disposition"] == "inline"
    assert response["X-Content-Type-Options"] == "nosniff"
    assert "no-store" in response["Cache-Control"] and "Location" not in response
    assert not mail.outbox


@pytest.mark.parametrize("replies,allowed", [
    ([b"stream: ", b"OK\x00", b""], True),
    ([b"stream: Untrusted FOUND\x00", b""], False),
    ([b"stream: OK", b""], False),
    ([b"stream: OK\x00extra", b""], False),
    ([b"stream: ERROR\x00", b""], False),
    ([TimeoutError()], False),
])
def test_clamd_protocol_and_denial(replies, allowed):
    connection = MagicMock()
    connection.recv.side_effect = replies
    with patch("socket.AF_UNIX", 1, create=True), patch("socket.socket") as factory:
        factory.return_value.__enter__.return_value = connection
        assert scan_local(b"test") is allowed
    connection.connect.assert_called_once_with("/run/tcareer-id-scanner/clamd.sock")
    assert b"".join(call.args[0] for call in connection.sendall.call_args_list) == (
        b"zINSTREAM\x00\x00\x00\x00\x04test\x00\x00\x00\x00")


def test_signed_legal_hold_requires_periodic_review_and_separate_release(setup):
    vault, reviewer, case, doc = staged(setup)
    signer = Ed25519PrivateKey.generate()
    vault.register.reviewer = signer.public_key()
    start = timezone.now()
    terms = dict(scope="tc-id-legal-v1", case=case.pk.hex, document=doc.hex, revision=1,
                 reason="legal_dispute", reference=uuid4().hex, issued=start.isoformat(),
                 review_by=(start + timedelta(days=28)).isoformat())

    def apply(**changes):
        data = json.dumps({**terms, **changes}).encode()
        vault.legal_decision(case.pk, doc, data, signer.sign(data))

    with pytest.raises(InvalidSignature):
        vault.legal_decision(case.pk, doc, b"{}", b"0"*64)
    for changes in (dict(reason=""), dict(document=uuid4().hex), dict(case=uuid4().hex),
                    dict(review_by=(start + timedelta(days=31)).isoformat())):
        with pytest.raises(PermissionError):
            apply(**changes)
    apply()
    assert vault.sweep(case.pk, doc) == "held"
    with pytest.raises(PermissionError):
        apply()
    with pytest.raises(PermissionError):
        vault.review(reviewer, case.pk, doc)
    later = start + timedelta(days=91)
    with clock(later):
        assert vault.sweep(case.pk, doc) == "review_required"
        assert (vault.root / doc.hex).exists()
        apply(reason="release", revision=2, issued=later.isoformat(), review_by=None)
        assert vault.sweep(case.pk, doc) == "deleted"
    assert AuditLog.objects.filter(action="test_evidence_release").count() == 1


def test_guard_rejects_production_configuration(setup, settings):
    vault, reviewer, case, doc = staged(setup)
    settings.DEPLOY_ENVIRONMENT = "production"
    for method in (vault.sweep, vault.backup, vault.restore):
        with pytest.raises(PermissionError):
            method(case.pk, doc)
    with pytest.raises(PermissionError):
        vault.review(reviewer, case.pk, doc)
    assert (vault.root / doc.hex).exists()


def test_other_case_and_same_profile_cannot_reuse_evidence(setup):
    vault, reviewer, case, doc = staged(setup)
    other = VerificationRequest.objects.create(
        subject_type="instructor", subject_id=case.subject_id, submitted_by=case.submitted_by,
        status="under_review", assigned_to=reviewer)
    with pytest.raises(PermissionError):
        vault.review(reviewer, other.pk, doc)
    with pytest.raises(PermissionError):
        vault.sweep(other.pk, doc)
    assert vault.review(reviewer, case.pk, doc) == setup[-1]


def test_deletion_interruption_does_not_restore_key(setup):
    vault, reviewer, case, doc = staged(setup)
    vault.backup(case.pk, doc)
    path = vault.root / doc.hex
    with clock(case.submitted_at + timedelta(days=90)):
        with patch.object(type(path), "unlink", side_effect=OSError), pytest.raises(OSError):
            vault.sweep(case.pk, doc)
    assert path.exists()
    with pytest.raises(PermissionError):
        vault.review(reviewer, case.pk, doc)
    assert vault.sweep(case.pk, doc) == "deleted"
    assert not path.exists()
    assert AuditLog.objects.filter(action="test_evidence_deleted").count() == 1
