"""Private, web-only Docker mounts. Neither path belongs to MEDIA_ROOT."""
import hashlib
import os
from pathlib import Path
import shutil
import stat

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings


ROOT = Path("/var/lib/tcareer-photos")
KEY = Path("/run/secrets/tcareer-photo-key")
RESERVE = 18 * 1024**3
PREFIX = "vps-learner-photos"


def mounted():
    if os.name != "posix":
        return False
    mounts = {}
    with open("/proc/self/mountinfo", encoding="utf8") as stream:
        for line in stream:
            fields = line.split()
            if fields[4] in (str(ROOT), str(KEY)):
                mounts[fields[4]] = fields[5].split(",")
    return "rw" in mounts.get(str(ROOT), ()) and "ro" in mounts.get(str(KEY), ())


def private_path(path, mode):
    info = path.lstat()
    return info.st_mode == mode and info.st_uid == os.geteuid() and path.resolve() == path


def cipher():
    if not mounted() or os.geteuid() == 0:
        raise OSError("Private photo mounts unavailable")
    for public in (settings.MEDIA_ROOT, settings.STATIC_ROOT):
        if public and any(path.is_relative_to(Path(public).resolve()) for path in (ROOT, KEY)):
            raise OSError("Unsafe photo location")
    if (not private_path(ROOT, stat.S_IFDIR | 0o700) or not private_path(KEY, stat.S_IFREG | 0o400)
            or KEY.stat().st_size != 32 or not os.access(ROOT, os.W_OK | os.X_OK | os.R_OK)):
        raise OSError("Invalid photo permissions")
    return AESGCM(KEY.read_bytes())


def ready():
    try:
        cipher()
        return True
    except (OSError, ValueError):
        return False


def access(action, key, data, limit):
    box = cipher()
    # Bind the ciphertext to the complete owner-specific key. Never interpret a
    # database value, browser filename or URL as a filesystem path.
    aad = key.encode("ascii")
    path = ROOT / hashlib.sha256(aad).hexdigest()
    if action == "write":
        if not data or len(data) > limit or shutil.disk_usage(ROOT).free < RESERVE + len(data) + 4096:
            raise OSError("Insufficient private storage")
        nonce = os.urandom(12)
        payload = nonce + box.encrypt(nonce, data, aad)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        return
    if not private_path(path, stat.S_IFREG | 0o600) or path.stat().st_nlink != 1:
        raise OSError("Unexpected photo object")
    if action == "delete":
        path.unlink()
        return
    if action != "read":
        raise ValueError("Unknown operation")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as stream:
        payload = stream.read(limit + 29)
    if not 28 < len(payload) <= limit + 28:
        raise OSError("Invalid photo size")
    return box.decrypt(payload[:12], payload[12:], aad)
