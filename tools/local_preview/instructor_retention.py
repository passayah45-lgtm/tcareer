"""Local-only control plane for synthetic ID evidence. Not part of the Django app.

The recovery set never includes the live key register. Its wrapping key stays
in the test process. Never import a historical register from a document backup.
"""
import json
import os
import stat
from datetime import datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from django.utils import timezone

ACTIVE = timedelta(days=90)
APPEAL = timedelta(days=30)
HISTORY = timedelta(days=30)
MAX_REVIEW = timedelta(days=30)
CLOSED = {"approved", "rejected"}
OPEN = {"submitted", "under_review", "more_info_required"}


def instant(value):
    when = datetime.fromisoformat(value)
    if timezone.is_naive(when):
        raise PermissionError("Invalid clock")
    return when


def seal(key, raw, aad):
    nonce = os.urandom(12)
    return nonce + AESGCM(key).encrypt(nonce, raw, aad)


def unseal(key, packet, aad):
    return AESGCM(key).decrypt(packet[:12], packet[12:], aad)


def check_path(path):
    if path.resolve() != path or path.is_symlink():
        raise PermissionError("Unsafe location")
    if path.exists():
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise PermissionError("Not a private file")


def read(path, bound):
    check_path(path)
    with path.open("rb") as stream:
        raw = stream.read(bound + 1)
    if not 28 < len(raw) <= bound:
        raise PermissionError("Invalid object size")
    return raw


def write(path, data, replace=False):
    check_path(path)
    temp = path.with_name(uuid4().hex) if replace else path
    fd = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if replace:
            os.replace(temp, path)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise


class Register:
    def __init__(self, directory: Path, reviewer: Ed25519PublicKey | None = None):
        self.directory = directory
        directory.mkdir(mode=0o700)
        self._key = AESGCM.generate_key(bit_length=256)
        self.reviewer = reviewer

    def save(self, doc, state, new=False):
        aad = b"tc-id-register-v1:" + doc.pk.bytes
        data = json.dumps(state, sort_keys=True).encode("ascii")
        write(self.directory / doc.pk.hex, seal(self._key, data, aad), replace=not new)

    def create(self, doc, case):
        key = AESGCM.generate_key(bit_length=256)
        self.save(doc, dict(case=case.pk.hex, submitted=case.submitted_at.isoformat(),
                            closed=None, deleted=None, hold=None, revision=0, key=key.hex()), new=True)
        return key

    def current(self, doc, case, now):
        packet = read(self.directory / doc.pk.hex, 4096)
        state = json.loads(unseal(self._key, packet, b"tc-id-register-v1:" + doc.pk.bytes))
        if state["case"] != case.pk.hex or instant(state["submitted"]) != case.submitted_at:
            raise PermissionError("Case mismatch")
        if state["deleted"]:
            return state
        if now < case.submitted_at or case.status not in OPEN | CLOSED:
            raise PermissionError("Invalid case state")
        if case.status in CLOSED:
            if not case.reviewed_at or not case.submitted_at <= case.reviewed_at <= now:
                raise PermissionError("Unconfirmed closure")
            if not state["closed"] or case.reviewed_at < instant(state["closed"]):
                state["closed"] = case.reviewed_at.isoformat()
                self.save(doc, state)
        elif case.reviewed_at:
            raise PermissionError("Inconsistent closure")
        return state

    @staticmethod
    def deadline(state):
        cutoff = instant(state["submitted"]) + ACTIVE
        if state["closed"]:
            cutoff = min(cutoff, instant(state["closed"]) + APPEAL)
        return cutoff

    def usable_key(self, doc, state, now):
        if (not doc.is_active or state["deleted"] or state["hold"] or state["closed"]
                or now >= self.deadline(state) or (doc.expires_at and doc.expires_at <= now.date())):
            raise PermissionError("No longer eligible")
        return bytes.fromhex(state["key"])

    def retire(self, doc, state, now):
        if state["hold"] or state["deleted"]:
            raise PermissionError("Retention conflict")
        # Destruction precedes file removal. Even a database rollback cannot
        # restore this key. Subsequent sweeps finish any interrupted unlink.
        state.pop("key")
        state["deleted"] = now.isoformat()
        self.save(doc, state)

    def change_hold(self, doc, state, decision, signature, now):
        if not self.reviewer or state["deleted"] or not isinstance(decision, bytes) or len(decision) > 1024:
            raise PermissionError("No retention authority")
        self.reviewer.verify(signature, decision)
        fields = json.loads(decision)
        # The reason code and reference identify separately held restricted
        # justification. Never accept the underlying document or free text.
        if (set(fields) != {"scope","case","document","revision","reason","reference","issued","review_by"}
                or fields["scope"] != "tc-id-legal-v1" or fields["case"] != state["case"]
                or fields["document"] != doc.pk.hex or fields["revision"] != state["revision"] + 1
                or UUID(fields["reference"]).hex != fields["reference"]
                or not now - timedelta(hours=24) < instant(fields["issued"]) <= now):
            raise PermissionError("Invalid or replayed decision")
        if fields["reason"] == "release":
            if not state["hold"] or fields["reference"] != state["hold"]["reference"] or fields["review_by"]:
                raise PermissionError("Unmatched release")
            state["hold"] = None
        else:
            if (fields["reason"] not in {"court_order","statutory_duty","legal_dispute"}
                    or not now < instant(fields["review_by"]) <= instant(fields["issued"]) + MAX_REVIEW
                    or (not state["hold"] and now >= self.deadline(state))):
                raise PermissionError("Justification and review required")
            state["hold"] = fields
        state["revision"] += 1
