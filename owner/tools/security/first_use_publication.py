"""Linux first-use lifecycle adapter. Requires an external monitor and launcher decision."""
from contextlib import contextmanager
import os
import re
import select
import socket
import struct
import time

from owner_admission import require
from first_use_integrity import SOURCES, verify_host
from owner_vps_operator import MACHINE, document, protected_read
from owner_vps_confirmation import AUDIENCE, digest

DIRECTORY = "/run/tcareer-owner-first-use"


class FirstUseLease:
    """Publish only a separately admitted tuple, never worker-provided fields or a ticket."""

    def __init__(self, *, release, target, binding, until, valid_until, observe, connected):
        now = int(time.time())
        require(all(type(s) is str and re.fullmatch(pattern, s) for s, pattern in (
            (release, "[0-9a-f]{40}"), (target, "[0-9a-f]{64}"), (binding, "[0-9a-f]{64}"))))
        require(type(until) is int and type(valid_until) is int and now < until <= min(now + 600, valid_until))
        require(callable(observe) and callable(connected))
        self.identity = (release, target, binding, until)
        self.observe, self.connected = observe, connected
        self.wall, self.tick, self.checked = now, time.monotonic(), 0
        self.deadline = self.tick + (until - now)
        self.closed = False

    def close(self):
        self.closed = True

    def snapshot(self):
        try:
            require(not self.closed and self.connected() is True)
            record = self.observe()
            require(type(record) is dict and set(record) == {
                "release", "target", "binding", "until", "checked", "hold", "purpose"})
            state = record.copy()
            release, target, binding, until = self.identity
            require(state["purpose"] == "first-use" and state["hold"] is False)
            require(type(state["until"]) is int and self.identity == (
                state["release"], state["target"], state["binding"], state["until"]))
            require(self.connected() is True and not self.closed)
            now, tick, checked = int(time.time()), time.monotonic(), state["checked"]
            require(type(checked) is int and self.checked <= checked <= now < checked + 30)
            require(self.wall <= now < until <= checked + 600 and self.tick <= tick < self.deadline)
            self.wall, self.tick, self.checked = now, tick, checked
            return dict(purpose="first-use", target=target, binding=binding, until=until,
                        checked=checked, hold=False)
        except BaseException:
            self.close()
            raise


@contextmanager
def publish_first_use(*, group, **decision):
    """A single trusted caller supervises refresh and teardown, not the browser."""
    from owner_publisher import _publish

    lease = FirstUseLease(**decision)
    with _publish(DIRECTORY, group, lease) as publisher:
        yield publisher


def supervise(*, lifeline, ready, **decision):
    """Monitor a dedicated, pre-authenticated launcher channel, never the HTTP stream.

    The launcher passes an already connected endpoint, not a path. No messages
    are valid on this descriptor. EOF, data or an error withdraws the lease.
    """
    with lifeline:
        require(lifeline.family == socket.AF_UNIX and not lifeline.get_inheritable())
        require(lifeline.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) == socket.SOCK_SEQPACKET)
        lifeline.getpeername()
        watcher = select.poll()
        watcher.register(lifeline, select.POLLIN | select.POLLRDHUP)
        with publish_first_use(connected=lambda: not watcher.poll(0), **decision) as publisher:
            require(ready() is True)
            while not watcher.poll(2000):
                publisher.refresh()


PINS = "/etc/tcareer-owner/first-use.json"
MONITOR = "/run/tcareer-owner/first-use-current.json"
SOURCE_PINS = "/etc/tcareer-owner/first-use-sources.json"


def host_observation(decision):
    """Read actual monitor evidence separately from the fixed host and launcher decision."""
    require(type(decision) is dict and set(decision) == {"release", "target", "binding", "until", "valid_until"})
    machine = protected_read(MACHINE).decode("ascii").removesuffix("\n")
    require(re.fullmatch("[0-9a-f]{32}", machine) and int(machine, 16))
    host = digest(AUDIENCE, "operator-host", machine)
    expected = dict(host=host, purpose="first-use", release=decision["release"],
                    target=decision["target"], expires=decision["valid_until"])
    before = protected_read(PINS)
    pins = document(before)
    require(type(pins.get("expires")) is int and pins == expected)
    record = document(protected_read(MONITOR))
    require(protected_read(PINS) == before)
    require(record.pop("host", None) == host)
    require(type(record.get("until")) is int and type(record.get("checked")) is int)
    require(record.get("hold") is False and record.get("purpose") == "first-use")
    require(all(record.get(name) == decision[name] for name in ("release", "target", "binding", "until")))
    return record


def checked_observer(decision):
    """Pin the external source manifest for this window; never refresh the evidence timestamp."""
    import sys
    import owner_publisher

    directory = os.path.dirname(__file__)
    require(os.path.isabs(directory) and owner_publisher.__file__ == os.path.join(directory, "owner_publisher.py"))
    for name in SOURCES:
        module = sys.modules.get(name.removesuffix(".py"))
        require(getattr(module, "__file__", None) == os.path.join(directory, name))
    original = protected_read(SOURCE_PINS)
    pins = document(original)

    def observe():
        require(protected_read(SOURCE_PINS) == original)
        verify_host(directory, decision["release"], pins)
        record = host_observation(decision)
        require(protected_read(SOURCE_PINS) == original)
        return record

    return observe


def supervise_attended(*, lifeline, supervisor_uid, supervisor_pid, worker_gid, ready,
                       release, target, binding, until, valid_until):
    """A trusted launcher pins both identities. No ticket, policy minting or browser input."""
    with lifeline:
        require(os.getuid() == os.geteuid() == 0)
        # This root-only liveness endpoint is never an enrollment or ticket channel.
        require(lifeline.family == socket.AF_UNIX and not lifeline.get_inheritable())
        require(lifeline.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) == socket.SOCK_SEQPACKET)
        require(type(supervisor_uid) is int and supervisor_uid > 0)
        require(type(supervisor_pid) is int and supervisor_pid > 1 and supervisor_pid != os.getpid())
        require(type(worker_gid) is int and worker_gid > 0 and worker_gid != supervisor_uid)
        peer_pid, peer_uid, peer_gid = struct.unpack("3i", lifeline.getsockopt(
            socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")))
        require((peer_pid, peer_uid) == (supervisor_pid, supervisor_uid) and peer_gid not in (0, worker_gid))
        decision = dict(release=release, target=target, binding=binding,
                        until=until, valid_until=valid_until)
        supervise(lifeline=lifeline, group=worker_gid, ready=ready,
                  observe=checked_observer(decision), **decision)
