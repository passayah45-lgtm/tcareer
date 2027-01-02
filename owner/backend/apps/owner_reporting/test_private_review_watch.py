"""No host files, grants, sessions or actual root processes."""
from contextlib import contextmanager
import socket
import stat
import struct
import time
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from apps.owner_reporting import runtime
from first_use_publication import FirstUseLease
import owner_publisher
import private_review_watch as watch


@pytest.fixture
def scope():
    now = int(time.time())
    return dict(purpose="first-use", release="a"*40, target="b"*64, binding="c"*64,
                until=now+300, checked=now, hold=False)


@pytest.mark.parametrize("fault", [
    "none", "disconnect", "wrong_parent", "extra", "foreign_role", "stale", "future", "binding",
    "wrong_release", "hold", "unsafe_mode", "wrong_group", "clock_back", "lifeline_data", "wrong_expiry",
])
def test_reader(scope, monkeypatch, fault):
    parent = 331
    meta = SimpleNamespace(st_mode=stat.S_IFDIR | 0o750, st_uid=0, st_gid=137)
    ids = SimpleNamespace(getuid=lambda: 137, geteuid=lambda: 137, getgid=lambda: 137, getegid=lambda: 137,
                          getppid=lambda: parent, stat=lambda path, follow_symlinks: meta)
    monkeypatch.setattr(watch, "os", ids)
    lifeline = MagicMock(family=socket.AF_UNIX)
    lifeline.get_inheritable.return_value = False
    lifeline.getsockopt.side_effect = lambda *args: (socket.SOCK_SEQPACKET if len(args) == 2
                                                     else struct.pack("3i", parent, 0, 0))
    ready = []
    monkeypatch.setattr(watch, "select", SimpleNamespace(select=lambda *args: (ready, [], [])))
    view = dict(scope, role="reviewer")

    def read(path):
        assert path == "/run/tcareer-review-reviewer"
        if fault == "lifeline_data":
            ready.append(True)
        return view.copy()

    monkeypatch.setattr(runtime, "read_snapshot", read)
    args = (scope["release"], scope["target"], scope["binding"], scope["until"])
    if fault == "wrong_parent":
        with pytest.raises(PermissionError):
            watch.ReviewWatch("reviewer", lifeline, parent+1, *args)
        lifeline.close.assert_called_once()
        return
    reader = watch.ReviewWatch("reviewer", lifeline, parent, *args)
    if fault == "none":
        assert reader() == {k: v for k, v in scope.items() if k != "release"}
        lifeline.close.assert_not_called()
        return
    if fault == "disconnect":
        ready.append(True)
    elif fault == "unsafe_mode":
        meta.st_mode |= 0o002
    elif fault == "wrong_group":
        meta.st_gid += 1
    elif fault == "clock_back":
        reader.tick += 10
    elif fault != "lifeline_data":
        view.update({
            "extra": {"unexpected": True}, "foreign_role": {"role": "client"},
            "stale": {"checked": scope["checked"]-30}, "future": {"checked": scope["checked"]+60},
            "wrong_expiry": {"until": scope["until"]-1}, "hold": {"hold": True},
            "binding": {"binding": "d"*64}, "wrong_release": {"release": "f"*40},
        }[fault])
    with pytest.raises(PermissionError):
        reader()
    lifeline.close.assert_called_once()


@pytest.mark.parametrize("fault", ["none", "duplicate_group", "worker_group", "missing_role", "revocation"])
def test_views_retire_together(monkeypatch, scope, fault):
    groups = {"supervisor": 141, "reviewer": 142, "client": 143}
    monkeypatch.setattr(watch, "os", SimpleNamespace(getuid=lambda: 0, geteuid=lambda: 0))
    active = {}

    @contextmanager
    def publish(path, gid, view):
        assert path == "/run/tcareer-review-" + view.role and gid == groups[view.role]
        assert view.snapshot() == dict(scope, role=view.role)
        active[gid] = view
        try:
            yield SimpleNamespace(refresh=view.snapshot)
        finally:
            active.pop(gid).close()

    monkeypatch.setattr(owner_publisher, "_publish", publish)
    lease = FirstUseLease(release=scope["release"], target=scope["target"], binding=scope["binding"],
                          until=scope["until"], valid_until=scope["until"],
                          observe=scope.copy, connected=lambda: True)
    if fault == "duplicate_group":
        groups["reviewer"] = groups["client"]
    elif fault == "worker_group":
        groups["supervisor"] = 140
    elif fault == "missing_role":
        del groups["client"]
    if fault in ("none", "revocation"):
        with watch.watch_views(lease, groups, worker_group=140) as refresh:
            refresh()
            assert len(active) == 3
            if fault == "revocation":
                scope["hold"] = True
                with pytest.raises(ValueError):
                    refresh()
                assert not active and lease.closed
    else:
        with pytest.raises(PermissionError), watch.watch_views(lease, groups, worker_group=140):
            pytest.fail("Invalid group admitted")
    assert lease.closed and not active
