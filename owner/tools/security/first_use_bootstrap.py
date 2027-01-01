"""Trusted launcher component, installed separately from the observed host sources.

The caller must pin the release and manifest digest from an independently
authenticated package, and supply a trusted isolated Python runtime. A source
match is not an admission or evidence that a production hold was released.
"""
from contextlib import contextmanager
from hashlib import sha256
from importlib.abc import SourceLoader
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
import re
import stat
import sys

MODULES = ("first_use_integrity", "owner_admission", "owner_vps_confirmation",
           "owner_vps_operator", "owner_publisher", "first_use_publication")
FLAGS = os.O_NOFOLLOW | os.O_CLOEXEC | os.O_RDONLY | os.O_NONBLOCK


def require(value):
    if not value:
        raise ValueError("Unverified first-use host")


@contextmanager
def folder(path):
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
        yield fd
    finally:
        os.close(fd)


def read(fd, name, limit):
    meta = os.stat(name, dir_fd=fd, follow_symlinks=False)
    require(stat.S_ISREG(meta.st_mode) and meta.st_uid == 0 and meta.st_nlink == 1
            and stat.S_IMODE(meta.st_mode) in (0o400, 0o600) and 0 < meta.st_size <= limit)
    with os.fdopen(os.open(name, FLAGS, dir_fd=fd), "rb") as fp:
        require(os.fstat(fp.fileno()) == meta)
        data = fp.read(limit + 1)
        require(len(data) == meta.st_size)
        return data


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs))
    return result


class PinnedSource(SourceLoader):
    """Only the verified bytes; never consult a path or bytecode cache."""
    def __init__(self, filename, data):
        self.filename = filename
        self.data = data

    def get_filename(self, fullname):
        return self.filename

    def get_data(self, path):
        require(path == self.filename)
        return self.data


def load_host(*, directory, manifest, release, manifest_sha256):
    require(sys.platform == "linux" and sys.flags.isolated and sys.flags.no_site
            and sys.dont_write_bytecode and os.getuid() == os.geteuid() == 0)
    require(not set(MODULES).intersection(sys.modules) and directory not in sys.path)
    require(type(release) is str and re.fullmatch("[0-9a-f]{40}", release))
    require(type(manifest) is str and os.path.isabs(manifest))
    parent, manifest_name = os.path.split(manifest)

    def read_manifest():
        with folder(parent) as fd:
            raw = read(fd, manifest_name, 2048)
        require(sha256(raw).hexdigest() == manifest_sha256)
        return raw

    raw = read_manifest()
    pins = json.loads(raw.decode("ascii"), object_pairs_hook=unique)
    names = {name + ".py" for name in MODULES}
    require(type(pins) is dict and set(pins) == {"release", "files"} and pins["release"] == release
            and type(pins["files"]) is dict and set(pins["files"]) == names)
    with folder(directory) as fd:
        require(stat.S_IMODE(os.fstat(fd).st_mode) in (0o500, 0o700) and set(os.listdir(fd)) == names)
        sources = {name: read(fd, name, 131072) for name in names}
    require(all(sha256(data).hexdigest() == pins["files"][name] for name, data in sources.items()))
    require(read_manifest() == raw)

    # Do not put the host directory on sys.path. Preload dependencies in order.
    loaded = []
    try:
        for name in MODULES:
            filename = name + ".py"
            path = os.path.join(directory, filename)
            loader = PinnedSource(path, sources[filename])
            spec = spec_from_file_location(name, path, loader=loader)
            module = module_from_spec(spec)
            require(name not in sys.modules)
            sys.modules[name] = module
            loaded.append(name)
            loader.exec_module(module)
        sys.modules["first_use_integrity"].verify_host(directory, release, pins)
        require(read_manifest() == raw)
        return sys.modules["first_use_publication"]
    except BaseException:
        for name in reversed(loaded):
            sys.modules.pop(name, None)
        raise
