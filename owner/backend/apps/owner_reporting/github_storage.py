"""Read only the fixed, service-scoped systemd credential, never an env secret."""
import os
import re
import stat
import struct
import sys

DIRECTORY = "/run/credentials/tcareer-owner-reporting.service"
RUNTIME = "/run/credentials/tcareer-owner-runtime.service"
NAME = "tcareer-owner.github"
CLIENT = "tcareer-owner.client-id"


def require_private(condition):
    if not condition:
        raise PermissionError("Credential unavailable")


def _service_acl(uid):
    # Linux posix_acl_xattr v2. The group bits in 0440 are the ACL mask,
    # not a group grant. Only root and this exact service UID may read.
    undefined = 0xffffffff
    entries = ((1, 4, undefined), (2, 4, uid), (4, 0, undefined),
               (16, 4, undefined), (32, 0, undefined))
    return struct.pack("<I", 2) + b"".join(struct.pack("<HHI", *entry) for entry in entries)


def _private_file(fd, info, uid):
    mode = stat.S_IMODE(info.st_mode)
    if info.st_uid == uid and mode == 0o400:
        return True
    return (info.st_uid == 0 and mode == 0o440
            and os.getxattr(fd, "system.posix_acl_access") == _service_acl(uid))


def _read(name, minimum, maximum, *, location=DIRECTORY):
    require_private(sys.platform == "linux" and os.getuid() == os.geteuid() != 0
                    and os.environ.get("CREDENTIALS_DIRECTORY") == location)
    uid = os.geteuid()
    flags = os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK
    directory = os.open(location, os.O_PATH | os.O_DIRECTORY | os.O_CLOEXEC | os.O_NOFOLLOW)
    try:
        info = os.fstat(directory)
        require_private(info.st_uid in (0, uid) and not info.st_mode & 0o022
                        and os.fstatvfs(directory).f_flag & os.ST_RDONLY)
        fd = os.open(name, flags, dir_fd=directory)
        try:
            info = os.fstat(fd)
            require_private(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                            and _private_file(fd, info, uid)
                            and minimum <= info.st_size <= maximum)
            data = os.read(fd, maximum + 1)
            require_private(len(data) == info.st_size)
            return data
        finally:
            os.close(fd)
    finally:
        os.close(directory)


def read_credential():
    location = RUNTIME if os.environ.get("CREDENTIALS_DIRECTORY") == RUNTIME else DIRECTORY
    return _read(NAME, 53, 533, location=location)


def runtime_inputs():
    return (_read("tcareer-owner.runtime", 128, 16384, location=RUNTIME),
            _read(CLIENT, 20, 20, location=RUNTIME))


def bound_secret(raw, expected_client):
    require_private(isinstance(raw, bytes) and re.fullmatch(rb"[A-Za-z0-9_-]{20}\n[!-~]{32,512}", raw))
    client, secret = raw.split(b"\n")
    require_private(client.decode("ascii") == expected_client)
    return secret.decode("ascii")


def preflight():
    import resource
    require_private(sys.flags.isolated and len(sys.argv) == 1
                    and resource.getrlimit(resource.RLIMIT_CORE) == (0, 0))
    require_private("OWNER_GITHUB_CLIENT_SECRET" not in os.environ)
    client = _read(CLIENT, 20, 20)
    require_private(re.fullmatch(rb"[A-Za-z0-9_-]{20}", client))
    bound_secret(read_credential(), client.decode("ascii"))


if __name__ == "__main__":
    try:
        preflight()
    except Exception:
        sys.exit(77)
