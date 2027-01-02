"""Role-specific observation of one private pair ceremony. Never creates a lease or extends its lifetime."""
from contextlib import ExitStack, contextmanager
import os
import re
import select
import socket
import stat
import struct
import time

_PATH = {role: "/run/tcareer-review-" + role for role in ("reviewer", "client", "supervisor")}


def _check(ok):
    if not ok:
        raise PermissionError("Review monitor unavailable")


class _View:
    def __init__(self, lease, role):
        self.lease = lease
        self.role = role

    def snapshot(self):
        return dict(self.lease.snapshot(), role=self.role, release=self.lease.identity[0])

    def close(self):
        self.lease.close()


@contextmanager
def watch_views(lease, groups, *, worker_group):
    """Host only. Consume an existing admitted lease. All views retire together."""
    from first_use_publication import FirstUseLease
    from owner_publisher import _publish

    _check(type(lease) is FirstUseLease and os.getuid() == os.geteuid() == 0)
    with ExitStack() as stack:
        stack.callback(lease.close)
        _check(type(groups) is dict and set(groups) == set(_PATH))
        identities = [worker_group, *groups.values()]
        _check(all(type(i) is int and i > 0 for i in identities) and len(set(identities)) == 4)
        views = [stack.enter_context(_publish(location, groups[role], _View(lease, role)))
                 for role, location in _PATH.items()]

        def refresh():
            try:
                for view in views:
                    view.refresh()
            except BaseException:
                stack.close()
                raise

        yield refresh


class ReviewWatch:
    """Unprivileged reader. A distinct launcher lifeline and scope are pinned before first use."""
    def __init__(self, role, lifeline, parent, release, target, binding, until):
        self.link = lifeline
        try:
            self._pin(role, parent, release, target, binding, until)
        except Exception:
            self.link.close()
            raise PermissionError("Review monitor unavailable") from None

    def _pin(self, role, parent, release, target, binding, until):
        lifeline = self.link
        self.path = _PATH[role]
        self.role = role
        self.identity = (release, target, binding, until)
        self.wall = int(time.time())
        self.tick = time.monotonic()
        self.last = 0
        _check(os.getuid() == os.geteuid() != 0 and os.getgid() == os.getegid() != 0)
        _check(type(parent) is int and parent > 0 and parent == os.getppid())
        _check(lifeline.family == socket.AF_UNIX and not lifeline.get_inheritable()
               and lifeline.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) == socket.SOCK_SEQPACKET)
        _check(struct.unpack("3i", lifeline.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
               == (parent, 0, 0))
        _check(all(type(value) is str and re.fullmatch("[0-9a-f]{%d}" % n, value)
                   for value, n in ((release, 40), (target, 64), (binding, 64))))
        _check(type(until) is int and self.wall < until <= self.wall + 600)
        self.deadline = self.tick + (until - self.wall)

    def _live(self):
        _check(not select.select([self.link], [], [], 0)[0])

    def __call__(self):
        from apps.owner_reporting.runtime import read_snapshot
        try:
            self._live()
            meta = os.stat(self.path, follow_symlinks=False)
            _check(stat.S_ISDIR(meta.st_mode) and stat.S_IMODE(meta.st_mode) == 0o750
                   and meta.st_uid == 0 and meta.st_gid == os.getegid())
            state = read_snapshot(self.path)
            _check(set(state) == {"role", "release", "purpose", "target", "binding", "until", "checked", "hold"})
            _check(state.pop("role") == self.role and state["purpose"] == "first-use" and state["hold"] is False)
            _check(type(state["until"]) is int and self.identity ==
                   (state.pop("release"), state["target"], state["binding"], state["until"]))
            wall, tick, checked = int(time.time()), time.monotonic(), state["checked"]
            _check(type(checked) is int and self.last <= checked <= wall < checked + 30)
            _check(self.wall <= wall < state["until"] <= checked + 600 and self.tick <= tick < self.deadline)
            self._live()
            self.wall, self.tick, self.last = wall, tick, checked
            return state
        except Exception:
            self.link.close()
            raise PermissionError("Review monitor unavailable") from None
