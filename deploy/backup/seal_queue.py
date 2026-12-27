"""Publish a completed, independently validated T-Career checkpoint. No AWS access."""
import fcntl
import grp
import hashlib
import io
import os
from pathlib import Path
import re
import stat
import tarfile
import tempfile
from datetime import datetime, timezone

import vault


QUEUE = Path("/var/lib/tcareer-sealed/database")
MEMBERS = ("database.dump", "image.txt", "records.json")


def pack(parts):
    """Preserve the existing recovery worker's four-member database tar format."""
    vault.require(set(parts) == {*MEMBERS, "SHA256SUMS"}, "checkpoint members")
    vault.require(all(type(body) is bytes and body for body in parts.values())
                  and sum(map(len, parts.values())) <= 32 * vault.MIB, "checkpoint size")
    sums = b"".join((hashlib.sha256(parts[k]).hexdigest() + "  " + k + "\n").encode()
                    for k in MEMBERS)
    vault.require(parts["SHA256SUMS"] == sums and parts["database.dump"].startswith(b"PGDMP")
                  and re.fullmatch(rb"sha256:[a-f0-9]{64}\n", parts["image.txt"]), "checkpoint")
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:") as archive:
        for name, body in sorted(parts.items()):
            entry = tarfile.TarInfo(name)
            entry.mode = 0o600
            entry.size = len(body)
            archive.addfile(entry, io.BytesIO(body))
    return buffer.getvalue()


def _publish(path, data, gid):
    # Hard-link publication is create-only. A crash never exposes partial bytes.
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".sealing-") as temp:
        temp.write(data)
        temp.flush()
        os.fchown(temp.fileno(), -1, gid)
        os.fchmod(temp.fileno(), 0o640)
        os.fsync(temp.fileno())
        os.link(temp.name, path)


def _check_directory(info, gid):
    vault.require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and info.st_gid == gid
                  and stat.S_IMODE(info.st_mode) == 0o750, "queue permissions")


def enqueue(parts, stamp, public_home, fingerprint):
    """Called only by the separate snapshot producer, never by the uploader."""
    vault.require(os.geteuid() == 0, "producer account")
    gid = grp.getgrnam("tcareer-vault").gr_gid
    vault.require(gid > 0 and QUEUE.resolve(strict=True) == QUEUE, "queue location")
    now = datetime.now(timezone.utc)
    vault.object_key("database", stamp, now)
    created = datetime.strptime(stamp, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    vault.require((now - created).total_seconds() < 86400, "stale checkpoint")
    for parent in QUEUE.parents:
        info = parent.stat()
        vault.require(info.st_uid == 0 and not info.st_mode & 0o022, "queue parent")
    directory = os.open(QUEUE, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        _check_directory(os.fstat(directory), gid)
        fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        _seal(QUEUE, directory, gid, parts, stamp, public_home, fingerprint)
    finally:
        os.close(directory)


def _seal(folder, directory, gid, parts, stamp, public_home, fingerprint):
    names = set(os.listdir(directory))
    # Orphan sidecars, temporary files and duplicate timestamps require review.
    archives = {n for n in names if re.fullmatch(r"[0-9]{8}T[0-9]{6}Z\.gpg", n)}
    vault.require(names == archives | {n[:-4] + ".sha256" for n in archives}
                  and all(n < stamp + ".gpg" for n in archives), "queue reconciliation")
    sealed = vault.seal_database(pack(parts), public_home, fingerprint)
    digest = hashlib.sha256(sealed).hexdigest().encode() + b"\n"
    # ship.due only discovers .gpg files. Make the matching sidecar durable first.
    _publish(folder / (stamp + ".sha256"), digest, gid)
    os.fsync(directory)
    _publish(folder / (stamp + ".gpg"), sealed, gid)
    os.fsync(directory)
