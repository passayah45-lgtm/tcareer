"""One attended monitor child, called after isolated, pinned bootstrap.

A separately trusted root parent must create and retain the control endpoint
and make the actual decision. The unprivileged supervisor owns only the
lifeline. This module never issues permissions, tickets or monitor evidence.
"""
from dataclasses import dataclass
from types import ModuleType
from hashlib import sha256
import json
import os
import re
import secrets
import select
import socket
import struct
import sys
import time

PROTOCOL = "tcareer.first-use.monitor.v1"


def require(ok):
    if not ok:
        raise ValueError("First-use launch denied")


def peer(link):
    require(link.family == socket.AF_UNIX and not link.get_inheritable())
    require(link.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) == socket.SOCK_SEQPACKET)
    link.getpeername()
    return struct.unpack("3i", link.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))


def encoded(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode("ascii")


@dataclass(frozen=True)
class TrustedHost:
    release: str
    package: str
    manifest_sha256: str
    service: ModuleType

    def __post_init__(self):
        for value, size in ((self.release, 40), (self.package, 64), (self.manifest_sha256, 64)):
            require(type(value) is str and re.fullmatch("[a-f0-9]{%d}" % size, value))


def bootstrap(*, directory, manifest, release, package, manifest_sha256):
    """Call once before fork with pins from a separately authenticated release.

    The launcher, its bootstrap module and Python dependencies must come
    from a trusted runtime outside the monitored source directory.
    """
    from first_use_bootstrap import load_host

    require(type(package) is str and re.fullmatch("[a-f0-9]{64}", package))
    service = load_host(directory=directory, manifest=manifest, release=release,
                        manifest_sha256=manifest_sha256)
    require(service.SOURCE_PINS == manifest)
    pins = TrustedHost(release, package, manifest_sha256, service)
    host(pins)
    return pins


def host(pins):
    require(sys.platform == "linux" and sys.flags.isolated and sys.flags.no_site
            and sys.dont_write_bytecode and os.getuid() == os.geteuid() == 0)
    service = sys.modules.get("first_use_publication")
    require(type(pins) is TrustedHost and service is not None and service is pins.service)
    require(sha256(service.protected_read(service.SOURCE_PINS)).hexdigest() == pins.manifest_sha256)
    return service


def admit_child(control, lifeline, *, pins, child_pid, supervisor, worker_gid, decision):
    """Parent half. Consume private pre-fork descriptors, not a listening socket.

    The caller supplies the PID it spawned, independent supervisor credentials
    and an already authorized one-window decision. Never use a worker snapshot.
    """
    with control, lifeline:
        try:
            service = host(pins)
            require(peer(control) == (os.getpid(), 0, 0))
            require(type(child_pid) is int and child_pid > 1 and child_pid != os.getpid())
            require(type(supervisor) is tuple and all(type(v) is int and v > 0 for v in supervisor))
            require(peer(lifeline) == supervisor and supervisor[0] not in (1, child_pid, os.getpid()))
            require(type(worker_gid) is int and worker_gid > 0 and worker_gid not in supervisor[1:])
            require(type(decision) is dict and set(decision) == {
                "release", "target", "binding", "until", "valid_until"})
            grant = decision.copy()
            require(grant["release"] == pins.release)
            require(all(type(grant[k]) is str and re.fullmatch("[0-9a-f]{64}", grant[k])
                        for k in ("target", "binding")))
            require(all(type(grant[k]) is int for k in ("until", "valid_until")))
            deadline = time.monotonic() + 5

            def observed():
                require(host(pins) is service)
                record = service.host_observation(grant)
                now = int(time.time())
                require(record["checked"] <= now < record["checked"] + 30)
                require(now < grant["until"] <= min(grant["valid_until"], record["checked"] + 600))
                require(time.monotonic() < deadline)
                return record["checked"]

            control.settimeout(5)
            raw = control.recv(1025)
            require(0 < len(raw) <= 1024)
            request = json.loads(raw.decode("ascii"))
            require(type(request) is dict)
            nonce = request.get("nonce")
            require(type(nonce) is str and re.fullmatch("[0-9a-f]{64}", nonce))
            hello = dict(protocol=PROTOCOL, nonce=nonce, child=child_pid, release=pins.release, package=pins.package)
            require(raw == encoded(hello))
            checked = observed()
            control.sendall(encoded(dict(hello, **grant, decision="admit-first-use-monitor",
                supervisor_pid=supervisor[0], supervisor_uid=supervisor[1],
                supervisor_gid=supervisor[2], worker_gid=worker_gid)))
            require(control.recv(513) == encoded(dict(nonce=nonce, status="observing")))
            require(observed() >= checked)
            return True
        except BaseException:
            # Revoke the child's duplicate too if readiness cannot be established.
            try:
                lifeline.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            raise


def launch(control, lifeline, *, pins):
    """Consume exactly one parent decision. No command-line or browser input."""
    with control, lifeline:
        service = host(pins)
        parent = os.getppid()
        require(parent > 0 and peer(control) == (parent, 0, 0))
        pid, uid, gid = peer(lifeline)
        require(pid > 1 and pid not in (parent, os.getpid()) and min(uid, gid) > 0)

        # The nonce binds a decision to this live child, not just a previous
        # snapshot or signed package. The parent independently pins the peer.
        deadline = time.monotonic() + 5
        hello = dict(protocol=PROTOCOL, nonce=secrets.token_hex(32), child=os.getpid(),
                     release=pins.release, package=pins.package)
        control.settimeout(5)
        control.sendall(encoded(hello))
        data = control.recv(2049)
        require(0 < len(data) <= 2048)
        doc = json.loads(data.decode("ascii"))
        require(type(doc) is dict and encoded(doc) == data and set(doc) == set(hello) | {
            "decision", "supervisor_pid", "supervisor_uid", "supervisor_gid", "worker_gid",
            "target", "binding", "until", "valid_until"})
        require(all(type(doc[k]) is type(v) and doc[k] == v for k, v in hello.items()))
        require(doc["decision"] == "admit-first-use-monitor")
        ids = [doc[k] for k in ("supervisor_pid", "supervisor_uid", "supervisor_gid", "worker_gid")]
        require(all(type(v) is int and 0 < v < 2**32 - 1 for v in ids))
        require(ids[:3] == [pid, uid, gid] and ids[3] not in (uid, gid))
        watcher = select.poll()
        watcher.register(control, select.POLLIN | select.POLLRDHUP)

        def current():
            require(os.getppid() == parent and time.monotonic() < deadline and not watcher.poll(0))
            require(host(pins) is service)

        def ready():
            current()
            control.sendall(encoded(dict(nonce=hello["nonce"], status="observing")))
            return True

        current()
        # The parent channel handles startup only. Continued authority requires
        # both the live supervisor and independently refreshed host observations.
        service.supervise_attended(lifeline=lifeline, supervisor_uid=uid, supervisor_pid=pid,
            worker_gid=ids[3], ready=ready, release=pins.release, target=doc["target"],
            binding=doc["binding"], until=doc["until"], valid_until=doc["valid_until"])
