"""No external pins, live credentials or host changes."""
from hashlib import sha256
import json
import os
import sys

import pytest

import first_use_integrity as integrity
import first_use_publication as service


RELEASE = "1" * 40


@pytest.fixture
def sources(tmp_path):
    # Keep fixture files under pytest's temporary root, never real system paths.
    folder = tmp_path / "modules"
    folder.mkdir(mode=0o700)
    pins = {}
    for name in integrity.SOURCES:
        path = folder / name
        path.write_bytes(name.encode())
        path.chmod(0o600)
        pins[name] = sha256(path.read_bytes()).hexdigest()
    return folder, {"release": RELEASE, "files": pins}


@pytest.mark.skipif(sys.platform != "linux", reason="Linux supervisor")
@pytest.mark.parametrize("fault", ["missing", "extra", "digest", "release", "symlink", "hardlink", "mode"])
def test_source_rejection(sources, monkeypatch, fault):
    from contextlib import contextmanager
    from types import SimpleNamespace

    folder, pins = sources
    source = folder / integrity.SOURCES[0]

    @contextmanager
    def directory(path):
        assert path == str(folder)
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            yield fd
        finally:
            os.close(fd)

    # Exercise file checks without requiring CI to run as root.
    def metadata(entry):
        return SimpleNamespace(**{k: 0 if k == "st_uid" else getattr(entry, k)
                                  for k in dir(entry) if k.startswith("st_")})

    proxy = SimpleNamespace(**vars(os))
    proxy.getuid = proxy.geteuid = lambda: 0
    proxy.fstat = lambda fd: metadata(os.fstat(fd))
    proxy.stat = lambda *args, **kw: metadata(os.stat(*args, **kw))
    monkeypatch.setattr(integrity, "os", proxy)
    monkeypatch.setattr(integrity, "directory", directory)
    integrity.verify_host(str(folder), RELEASE, pins)
    if fault == "missing":
        source.unlink()
    elif fault == "extra":
        (folder / "extra").touch()
    elif fault == "digest":
        source.write_bytes(b"changed")
    elif fault == "release":
        pins["release"] = "2" * 40
    elif fault == "symlink":
        source.unlink()
        source.symlink_to(folder / integrity.SOURCES[1])
    elif fault == "hardlink":
        os.link(source, folder.parent / "other")
    else:
        source.chmod(0o644)
    with pytest.raises(ValueError):
        integrity.verify_host(str(folder), RELEASE, pins)


@pytest.mark.skipif(sys.platform != "linux", reason="Linux supervisor")
@pytest.mark.parametrize("fault", ["manifest", "during-read", "files", "stale"])
def test_recheck_each_refresh(monkeypatch, fault):
    decision = dict(release=RELEASE, target="2"*64, binding="3"*64, until=1100, valid_until=1200)
    raw = [json.dumps({"release": RELEASE, "files": {}}).encode()]
    calls = []

    def read(path):
        assert path == service.SOURCE_PINS
        return raw[0]

    def verify(path, release, pins):
        assert release == pins["release"] == RELEASE
        calls.append(path)
        if len(calls) == 2 and fault == "files":
            raise ValueError("changed")

    def observe(current):
        if len(calls) == 2 and fault == "during-read":
            raw[0] += b" "
        checked = 970 if len(calls) == 2 and fault == "stale" else 999
        return dict(release=RELEASE, target=current["target"], binding=current["binding"],
                    until=1100, hold=False, purpose="first-use", checked=checked)

    monkeypatch.setattr(service, "protected_read", read)
    monkeypatch.setattr(service, "verify_host", verify)
    monkeypatch.setattr(service, "host_observation", observe)
    monkeypatch.setattr(service.time, "time", lambda: 1000)
    lease = service.FirstUseLease(**decision, observe=service.checked_observer(decision), connected=lambda: True)
    assert lease.snapshot()["checked"] == 999
    if fault == "manifest":
        raw[0] += b" "
    with pytest.raises(ValueError):
        lease.snapshot()
    assert lease.closed
    with pytest.raises(ValueError):
        lease.snapshot()
