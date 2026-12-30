"""Single attended Linux publisher. Only the operator supplies a pairing decision."""
import fcntl
import json
import os
import secrets
import stat
from contextlib import contextmanager

from owner_admission import Admission, require

DIRECTORY = "/run/tcareer-owner-authority"
ACTIVE = "active.json"


def _replace(directory, group, state):
    temp = ".grant-" + secrets.token_hex(16)
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                 0o600, dir_fd=directory)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(json.dumps(state, separators=(",", ":")).encode("ascii"))
            output.flush()
            os.fchown(fd, 0, group)
            os.fchmod(fd, 0o640)
            os.fsync(fd)
        os.replace(temp, ACTIVE, src_dir_fd=directory, dst_dir_fd=directory)
        os.fsync(directory)
    finally:
        try:
            os.unlink(temp, dir_fd=directory)
        except FileNotFoundError:
            pass


class Publisher:
    def __init__(self, directory, group, admission):
        self.directory, self.group, self.admission = directory, group, admission

    def revoke(self):
        self.admission.close()
        if self.directory is None:
            return
        directory, self.directory = self.directory, None
        try:
            os.unlink(ACTIVE, dir_fd=directory)
            os.fsync(directory)
        except FileNotFoundError:
            pass

    def refresh(self):
        require(self.directory is not None)
        try:
            _replace(self.directory, self.group, self.admission.snapshot())
        except Exception:
            self.revoke()
            raise

    def approve(self, candidate, *, operator_reference):
        require(self.directory is not None and isinstance(self.admission, Admission))
        try:
            self.admission.approve(candidate, operator_reference=operator_reference)
            self.refresh()
        except Exception:
            self.revoke()
            raise


@contextmanager
def publish(*, group, release, policy, purpose, observe):
    """Caller must refresh while supervised. Never adopt or replace a stale publisher's file."""
    admission = Admission(release=release, policy=policy, purpose=purpose, observe=observe)
    with _publish(DIRECTORY, group, admission) as publisher:
        yield publisher


class NoticeMonitor:
    """A separate protected observer must attest this exact delivery decision."""
    def __init__(self, approval, observe):
        self.approval, self.observe = approval, observe
        self.closed = False

    def snapshot(self):
        require(not self.closed)
        state = self.observe().copy()
        self.approval.validate_snapshot(state)
        return state

    def close(self):
        self.closed = True


@contextmanager
def publish_notices(*, group, approval, observe):
    from apps.owner_reporting.delivery import DIRECTORY as notice_directory, DeliveryApproval
    require(type(approval) is DeliveryApproval)
    with _publish(notice_directory, group, NoticeMonitor(approval, observe)) as publisher:
        yield publisher


@contextmanager
def _publish(location, group, admission):
    require(os.getuid() == os.geteuid() == 0 and type(group) is int and group > 0)
    directory = os.open(location, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        meta = os.fstat(directory)
        require(meta.st_uid == 0 and meta.st_gid == group and stat.S_IMODE(meta.st_mode) == 0o750)
        fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(not os.listdir(directory))
        publisher = Publisher(directory, group, admission)
        try:
            publisher.refresh()
            yield publisher
        finally:
            publisher.revoke()
    finally:
        os.close(directory)
