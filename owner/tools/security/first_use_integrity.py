"""Read-only Linux precondition for the first-use host. Never issues an admission."""
from contextlib import contextmanager
from hashlib import sha256
import os
import re
import stat

SOURCES = ("first_use_publication.py", "first_use_integrity.py", "owner_admission.py", "owner_publisher.py",
           "owner_vps_confirmation.py", "owner_vps_operator.py")
FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK


def require(ok):
    if not ok:
        raise ValueError("First-use host integrity check failed")


def identity(meta):
    return (meta.st_dev, meta.st_ino, meta.st_mode, meta.st_uid, meta.st_gid,
            meta.st_nlink, meta.st_size, meta.st_ctime_ns, meta.st_mtime_ns)


@contextmanager
def directory(path):
    require(type(path) is str and path.startswith("/") and path != "/")
    fd = os.open("/", FLAGS | os.O_DIRECTORY)
    try:
        for part in path.split("/")[1:]:
            require(part not in ("", ".", ".."))
            child = os.open(part, FLAGS | os.O_DIRECTORY, dir_fd=fd)
            os.close(fd)
            fd = child
            meta = os.fstat(fd)
            require(meta.st_uid == 0 and not meta.st_mode & 0o022)
        require(stat.S_IMODE(meta.st_mode) in (0o500, 0o700))
        yield fd
    finally:
        os.close(fd)


def verify_host(path, release, expected):
    """Compare a dedicated source directory to externally pinned Git blob content.

    The trusted caller supplies the release, directory and separate hashes.
    A match does not establish an operator decision, process identity,
    virtual environment, or recovery readiness.
    """
    require(os.getuid() == os.geteuid() == 0 and type(release) is str
            and re.fullmatch("[0-9a-f]{40}", release))
    require(type(expected) is dict and set(expected) == {"release", "files"}
            and expected["release"] == release and type(expected["files"]) is dict)
    pins = expected["files"].copy()
    require(set(pins) == set(SOURCES))
    with directory(path) as fd:
        start = identity(os.fstat(fd))
        require(set(os.listdir(fd)) == set(SOURCES))
        verified = {}
        for name in SOURCES:
            before = os.stat(name, dir_fd=fd, follow_symlinks=False)
            require(stat.S_ISREG(before.st_mode) and before.st_uid == 0 and before.st_nlink == 1
                    and stat.S_IMODE(before.st_mode) in (0o400, 0o600) and 0 < before.st_size <= 131072)
            with os.fdopen(os.open(name, FLAGS, dir_fd=fd), "rb") as stream:
                verified[name] = identity(before)
                require(identity(os.fstat(stream.fileno())) == verified[name])
                data = stream.read(before.st_size + 1)
                require(len(data) == before.st_size and sha256(data).hexdigest() == pins[name])
                require(identity(os.fstat(stream.fileno())) == verified[name])
        # Re-open from the trusted root to catch a replaced directory or earlier file.
        with directory(path) as current:
            require(identity(os.fstat(current)) == start)
            for name in SOURCES:
                require(identity(os.stat(name, dir_fd=current, follow_symlinks=False)) == verified[name])
            require(identity(os.fstat(current)) == start)
