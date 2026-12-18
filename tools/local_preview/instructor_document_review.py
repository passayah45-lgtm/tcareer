"""Synthetic PostgreSQL rehearsal only. No public URL, live key or S3 client."""
import io
import socket
import struct
import tempfile
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings
from django.core.files.uploadedfile import InMemoryUploadedFile
from django.core.files.uploadhandler import MemoryFileUploadHandler
from django.db import connection, transaction
from django.http import HttpResponse
from django.utils import timezone
from PIL import Image

from apps.profiles.models import InstructorProfile
from apps.users.models import User
from apps.verification.models import IdentityVerificationDocument as Document, VerificationRequest
from apps.verification.permissions import assigned_grant, may_open_document
from apps.verification.services import validate_document
from common.audit import AuditService
from common.core_security import held
from instructor_retention import ACTIVE, HISTORY, Register, check_path, instant, read, seal, unseal, write

LIMIT = 5 * 1024**2
STORE = "local-only.invalid"
SOCKET = "/run/tcareer-id-scanner/clamd.sock"


class EvidenceUpload(MemoryFileUploadHandler):
    def handle_raw_input(self, input_data, META, content_length, boundary, encoding=None):
        if not 0 < content_length <= LIMIT + 65536:
            raise PermissionError()
        self.activated = True


def scan_local(raw):
    """Stream to the private scanner socket only. No file paths, TCP or external upload."""
    guard()
    if not 0 < len(raw) <= LIMIT or not hasattr(socket, "AF_UNIX"):
        return False
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(8)
            client.connect(SOCKET)
            client.sendall(b"zINSTREAM\0")
            for start in range(0, len(raw), 65536):
                part = raw[start:start + 65536]
                client.sendall(struct.pack("!I", len(part)) + part)
            client.sendall(bytes(4))
            answer = b""
            while len(answer) <= 128:
                block = client.recv(129)
                if not block:
                    return answer == b"stream: OK\0"
                answer += block
    except OSError:
        return False
    return False


def guard():
    db = connection.settings_dict
    if (settings.DEPLOY_ENVIRONMENT != "test" or held() or db["HOST"] != "127.0.0.1"
            or str(db["PORT"]) != "59880" or db["NAME"] != "test_tc_founder_regression_04"):
        raise PermissionError("Requires isolated local regression database")


def binding(doc, case):
    return (f"review/v2:{case.pk}:{doc.pk}:{doc.owner_id}:{doc.uploaded_by_id}:"
            f"{doc.document_type}:{doc.file_size}:{doc.mime_type}:{doc.expires_at}").encode()


class ReviewVault:
    def __init__(self, temp, scanner=scan_local, *, legal_public_key=None):
        guard()
        root = Path(temp).resolve()
        if (not root.is_relative_to(Path(tempfile.gettempdir()).resolve())
                or root.is_relative_to(Path(settings.MEDIA_ROOT).resolve())
                or (settings.STATIC_ROOT and root.is_relative_to(Path(settings.STATIC_ROOT).resolve()))):
            raise PermissionError("Use a private test directory")
        self.root = root / "instructor-evidence"
        self.root.mkdir(mode=0o700)
        self.history = root / "encrypted-history"
        self.history.mkdir(mode=0o700)
        self.register = Register(root / "independent-register", legal_public_key)
        self._backup_key = AESGCM.generate_key(bit_length=256)
        self.scan = scanner

    def secure_request(self, request, case_id, doc_id=None):
        """Test harness only; deliberately not routed or exempted from application security."""
        guard()
        if not request.is_secure() or not request.user.is_authenticated:
            raise PermissionError()
        if request.method == "POST" and doc_id is None:
            if not 0 < int(request.META.get("CONTENT_LENGTH") or 0) <= LIMIT + 65536:
                raise PermissionError()
            # No fallback to Django's temporary upload files.
            request.upload_handlers = [EvidenceUpload(request)]
            upload = request.FILES.get("file")
            if (not isinstance(upload, InMemoryUploadedFile) or len(request.FILES) != 1
                    or len(request.FILES.getlist("file")) != 1):
                raise PermissionError()
            self.submit(request.user, case_id, upload)
            response = HttpResponse(status=201)
        elif request.method == "GET" and doc_id:
            try:
                raw = self.review(request.user, case_id, doc_id)
            except PermissionError:
                AuditService.required(actor=request.user, action="test_document_denied",
                                      target=request.user, outcome="denied")
                raise
            mime = "image/png" if raw.startswith(b"\x89PNG\r\n\x1a\n") else "image/jpeg"
            response = HttpResponse(raw, content_type=mime)
            response["Content-Disposition"] = "inline"
        else:
            raise PermissionError()
        response["Cache-Control"] = "private, no-store, max-age=0"
        response["Referrer-Policy"] = "no-referrer"
        response["X-Content-Type-Options"] = "nosniff"
        response["Cross-Origin-Resource-Policy"] = "same-origin"
        response["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'; sandbox"
        return response

    @transaction.atomic
    def submit(self, actor, case_id, upload):
        guard()
        case = VerificationRequest.objects.select_for_update().get(pk=case_id)
        if (case.status not in ("submitted", "more_info_required") or case.reviewed_at
                or not case.submitted_at <= timezone.now() < case.submitted_at + ACTIVE
                or case.subject_type != "instructor"
                or case.submitted_by_id != actor.pk or not InstructorProfile.objects.filter(
                    pk=case.subject_id, user_id=actor.pk, user__is_active=True,
                    user__is_email_verified=True, user__role="instructor").exists()):
            raise PermissionError()
        if Document.objects.filter(s3_bucket=STORE, s3_key__startswith=case.pk.hex + "/",
                                   is_active=True).exists():
            raise PermissionError("Evidence already received for this case")
        validate_document(upload, "national_id")
        if not 0 < upload.size <= LIMIT or not isinstance(upload, InMemoryUploadedFile):
            raise PermissionError("Use a bounded memory upload")
        raw = upload.read(LIMIT + 1)
        if len(raw) != upload.size or not 0 < len(raw) <= LIMIT or not self.scan or self.scan(raw) is not True:
            raise PermissionError("Missing clean scan or invalid size")
        allowed = {"PNG": (".png", "image/png"), "JPEG": (".jpg", "image/jpeg")}
        with Image.open(io.BytesIO(raw), formats=list(allowed)) as image:
            if (allowed[image.format] != (Path(upload.name).suffix.lower(), upload.content_type)
                    or image.width * image.height > 12_000_000 or getattr(image, "n_frames", 1) != 1):
                raise PermissionError("Unsupported file")
            image.verify()
        with Image.open(io.BytesIO(raw), formats=list(allowed)) as image:
            image.load()
        doc = Document(owner_type="instructor", owner_id=case.subject_id, uploaded_by=actor,
                       document_type="national_id", s3_bucket=STORE, file_size=len(raw),
                       mime_type=upload.content_type, file_name="private", is_encrypted=True)
        doc.s3_key = case.pk.hex + "/" + doc.pk.hex
        doc.save(force_insert=True)
        AuditService.required(actor=actor, action="test_document_sealed", target=doc)
        key = self.register.create(doc, case)
        write(self.root / doc.pk.hex, seal(key, raw, binding(doc, case)))
        return doc.pk

    def _locked(self, case_id, doc_id):
        guard()
        case = VerificationRequest.objects.select_for_update().get(pk=case_id)
        doc = Document.objects.select_for_update().get(pk=doc_id)
        if (doc.owner_type != "instructor" or case.subject_type != "instructor"
                or case.subject_id != doc.owner_id or not doc.is_encrypted
                or case.submitted_by_id != doc.uploaded_by_id or doc.s3_bucket != STORE
                or doc.s3_key != case.pk.hex + "/" + doc.pk.hex or not 0 < doc.file_size <= LIMIT):
            raise PermissionError()
        now = timezone.now()
        return case, doc, self.register.current(doc, case, now), now

    @transaction.atomic
    def review(self, actor, case_id, doc_id):
        case, doc, state, now = self._locked(case_id, doc_id)
        reviewer = User.objects.get(pk=actor.pk)
        if (not reviewer.is_active or not reviewer.is_email_verified
                or case.status != "under_review" or case.assigned_to_id != reviewer.pk
                or doc.uploaded_by_id == reviewer.pk
                or not InstructorProfile.objects.filter(pk=doc.owner_id, user_id=doc.uploaded_by_id).exists()
                or not assigned_grant(reviewer, "view_identityverificationdocument")
                or not may_open_document(reviewer, doc)):
            raise PermissionError()
        key = self.register.usable_key(doc, state, now)
        raw = unseal(key, read(self.root / doc.pk.hex, doc.file_size + 28), binding(doc, case))
        AuditService.required(actor=reviewer, action="test_document_opened", target=doc)
        return raw

    @transaction.atomic
    def backup(self, case_id, doc_id):
        case, doc, state, now = self._locked(case_id, doc_id)
        key = self.register.usable_key(doc, state, now)
        aad = binding(doc, case)
        blob = read(self.root / doc.pk.hex, doc.file_size + 28)
        unseal(key, blob, aad)
        target = self.history / doc.pk.hex
        AuditService.required(actor=None, action="test_evidence_backup", target=doc)
        if not target.exists():
            write(target, seal(self._backup_key, blob, b"backup:" + aad))
        if unseal(self._backup_key, read(target, doc.file_size + 56), b"backup:" + aad) != blob:
            raise PermissionError("Backup mismatch")

    @transaction.atomic
    def restore(self, case_id, doc_id):
        # Only a missing object can be repaired; never restore keys or permissions.
        case, doc, state, now = self._locked(case_id, doc_id)
        key = self.register.usable_key(doc, state, now)
        aad = binding(doc, case)
        packet = read(self.history / doc.pk.hex, doc.file_size + 56)
        blob = unseal(self._backup_key, packet, b"backup:" + aad)
        raw = unseal(key, blob, aad)
        if not self.scan or self.scan(raw) is not True:
            raise PermissionError("Restore scan required")
        AuditService.required(actor=None, action="test_evidence_restored", target=doc)
        write(self.root / doc.pk.hex, blob)

    @transaction.atomic
    def legal_decision(self, case_id, doc_id, decision, signature):
        _, doc, state, now = self._locked(case_id, doc_id)
        self.register.change_hold(doc, state, decision, signature, now)
        AuditService.required(actor=None, action="test_evidence_hold" if state["hold"] else
                              "test_evidence_release", target=doc, metadata={"revision": state["revision"]})
        self.register.save(doc, state)

    @transaction.atomic
    def sweep(self, case_id, doc_id):
        """Explicit test invocation only. No scheduler, production paths or photo access."""
        _, doc, state, now = self._locked(case_id, doc_id)
        if state["hold"]:
            return "review_required" if now >= instant(state["hold"]["review_by"]) else "held"
        if not state["deleted"] and now < self.register.deadline(state):
            return "retained"
        active = self.root / doc.pk.hex
        check_path(active)
        if not state["deleted"] or doc.is_active or active.exists():
            AuditService.required(actor=None, action="test_evidence_deleted", target=doc)
            if not state["deleted"]:
                self.register.retire(doc, state, now)
            active.unlink(missing_ok=True)
            doc.is_active = False
            doc.save(update_fields=["is_active", "updated_at"])
        if now >= instant(state["deleted"]) + HISTORY:
            backup = self.history / doc.pk.hex
            check_path(backup)
            if backup.exists():
                AuditService.required(actor=None, action="test_evidence_backup_expired", target=doc)
                backup.unlink()
            return "expired"
        return "deleted"
