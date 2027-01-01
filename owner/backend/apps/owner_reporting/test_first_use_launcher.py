"""Synthetic launcher protocol checks; never read host evidence or require root."""
from hashlib import sha256
import json
import socket
import sys
import time
from types import SimpleNamespace

import pytest

import first_use_launcher as launcher


pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux monitor sockets")
RELEASE = "a" * 40
PACKAGE = "b" * 64
MANIFEST = sha256(b"synthetic").hexdigest()
SUPERVISOR = (4001, 2001, 2002)
CHILD = 4002


@pytest.fixture
def context(monkeypatch):
    service = SimpleNamespace(SOURCE_PINS="/unused", protected_read=lambda _: b"synthetic",
                              host_observation=lambda _: {"checked": int(time.time())})
    pins = launcher.TrustedHost(RELEASE, PACKAGE, MANIFEST, service)
    monkeypatch.setattr(launcher, "os", SimpleNamespace(getuid=lambda: 0, geteuid=lambda: 0,
                                                       getpid=lambda: 4000, getppid=lambda: 3999))
    monkeypatch.setattr(launcher, "sys", SimpleNamespace(platform="linux", dont_write_bytecode=True,
                        flags=SimpleNamespace(isolated=True, no_site=True),
                        modules={"first_use_publication": service}))
    return pins


def grant():
    now = int(time.time())
    return dict(release=RELEASE, target="c" * 64, binding="d" * 64, until=now + 120, valid_until=now + 180)


@pytest.mark.parametrize("fault", ["valid", "pid", "worker", "nonce", "release", "package", "extra",
                                   "manifest", "expired", "stale", "wrong-ack", "rollback", "replaced"])
def test_parent_requires_matching_decision_and_ack(context, monkeypatch, fault):
    request = dict(protocol=launcher.PROTOCOL, child=CHILD, nonce="e" * 64, package=PACKAGE, release=RELEASE)
    decision = grant()
    worker = 2003
    if fault == "pid":
        request["child"] += 1
    elif fault == "worker":
        worker = SUPERVISOR[2]
    elif fault == "nonce":
        request["nonce"] = False
    elif fault == "release":
        decision["release"] = "9" * 40
    elif fault == "package":
        request["package"] = "9" * 64
    elif fault == "extra":
        decision["ticket"] = "forbidden"
    elif fault == "expired":
        decision["until"] -= 150
    elif fault == "manifest":
        context.service.protected_read = lambda _: b"drift"
    elif fault == "replaced":
        launcher.sys.modules.clear()
    elif fault == "stale":
        context.service.host_observation = lambda _: {"checked": int(time.time()) - 30}
    elif fault == "rollback":
        now = int(time.time())
        observations = iter([now, now - 1])
        context.service.host_observation = lambda _: {"checked": next(observations)}

    parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    life, other = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    duplicate = life.dup()
    monkeypatch.setattr(launcher, "peer", lambda sock: (4000, 0, 0) if sock is parent else SUPERVISOR)
    with child, other, duplicate:
        other.settimeout(1)
        child.settimeout(1)
        child.sendall(launcher.encoded(request))
        ack = dict(nonce="f" * 64 if fault == "wrong-ack" else request["nonce"], status="observing")
        child.sendall(launcher.encoded(ack))
        args = dict(child_pid=CHILD, supervisor=SUPERVISOR, worker_gid=worker, decision=decision, pins=context)
        if fault == "valid":
            assert launcher.admit_child(parent, life, **args)
            msg = json.loads(child.recv(2048))
            assert msg == dict(request, **decision, supervisor_uid=SUPERVISOR[1], supervisor_gid=SUPERVISOR[2],
                               supervisor_pid=SUPERVISOR[0], worker_gid=worker, decision="admit-first-use-monitor")
            duplicate.sendall(b"alive")
            assert other.recv(8) == b"alive"
        else:
            with pytest.raises(ValueError):
                launcher.admit_child(parent, life, **args)
            assert not other.recv(8)
        assert parent.fileno() == life.fileno() == -1


@pytest.mark.parametrize("fault", ["valid", "bad-parent", "replay", "wrong-uid", "extra", "duplicate",
                                   "oversize", "changed-package", "pre-ready-drift"])
def test_child_consumes_one_bound_message(context, monkeypatch, fault):
    control, remote = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    life, other = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    nonce = "e" * 64
    monkeypatch.setattr(launcher.secrets, "token_hex", lambda _: nonce)
    parent = (3999, 1 if fault == "bad-parent" else 0, 0)
    monkeypatch.setattr(launcher, "peer", lambda sock: parent if sock is control else SUPERVISOR)
    response = dict(grant(), protocol=launcher.PROTOCOL, child=4000, nonce=nonce, package=PACKAGE,
                    supervisor_pid=4001, supervisor_uid=2001, supervisor_gid=2002, worker_gid=2003,
                    decision="admit-first-use-monitor")
    response.update({"replay": {"nonce": "f" * 64}, "wrong-uid": {"supervisor_uid": True},
                     "extra": {"hold": False}, "changed-package": {"package": "0"*64}}.get(fault, {}))
    raw = launcher.encoded(response)
    if fault == "duplicate":
        raw = b'{"child":4000,' + raw[1:]
    if fault == "oversize":
        raw += b" " * 2049
    ready = []

    def monitor(**params):
        if fault == "pre-ready-drift":
            context.service.protected_read = lambda _: b"drift"
        ready.append(params["ready"]())

    context.service.supervise_attended = monitor
    with remote, other:
        remote.settimeout(1)
        remote.sendall(raw)
        if fault == "valid":
            launcher.launch(control, life, pins=context)
            assert json.loads(remote.recv(1024))["nonce"] == nonce
            assert json.loads(remote.recv(1024)) == {"nonce": nonce, "status": "observing"}
            assert ready == [True]
        else:
            with pytest.raises(ValueError):
                launcher.launch(control, life, pins=context)
            assert not ready
        assert control.fileno() == life.fileno() == -1


def test_bootstrap_requires_pinned_manifest_path(context, monkeypatch):
    stub = SimpleNamespace(load_host=lambda **params: context.service)
    monkeypatch.setitem(sys.modules, "first_use_bootstrap", stub)
    args = dict(directory="/unused-dir", manifest="/unused", release=RELEASE, package=PACKAGE,
                manifest_sha256=MANIFEST)
    assert launcher.bootstrap(**args) == context
    for key, value in (("manifest", "/other"), ("manifest_sha256", "0"*64), ("package", None)):
        with pytest.raises(ValueError):
            launcher.bootstrap(**{**args, key: value})
