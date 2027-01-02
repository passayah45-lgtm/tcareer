"""Synthetic socket and authority tests. No host accounts or real grants."""
import os
import runpy
import socket
import sys
import time
from unittest.mock import patch

import pytest

if sys.platform == "linux":
    import first_pair_service as service
    from apps.owner_reporting import proofs
    from apps.owner_reporting.first_use_worker import Worker
    from apps.owner_reporting.first_use_http import TYPES

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux credentialed sockets")


def inputs():
    return dict(release="1"*40, installation="a"*64, epoch="b"*64, owner_id=123,
                repository_id=456, client_id="a"*20, gmail="exampletest@gmail.com",
                deployment_key="c"*64, receipt_key="d"*64, valid_until=int(time.time())+60,
                supervisor_pid=os.getpid()+1)


def test_supervisor_import_without_http_worker():
    blocked = {"apps.owner_reporting." + name: None for name in ("first_use_worker", "first_use_http")}
    with patch.dict(sys.modules, blocked):
        admission = runpy.run_module("first_use_admission")
        assert callable(admission["handover"])
        assert "Worker" not in admission


@pytest.mark.parametrize("change", [dict(supervisor_pid=1), dict(valid_until=0),
                                    dict(deployment_key="d"*64), dict(owner_id=True),
                                    dict(installation="b"*64), dict(ticket="x"), dict(gmail="")])
def test_input_rejected(change):
    with pytest.raises((ValueError, TypeError, PermissionError)):
        service.profile(dict(inputs(), **change))


def test_private_socket_only():
    with socket.socket() as listener, pytest.raises(PermissionError):
        service.listener_check(listener, 1)
    a, b = socket.socketpair()
    with a, b, pytest.raises(PermissionError):
        service.request(a, os.geteuid(), None, None)


@pytest.mark.parametrize("field", ["until", "checked", "hold"])
def test_idle_grant_withdrawal(tmp_path, field):
    target, _ = service.profile(inputs())
    for name in TYPES:
        (tmp_path / name).write_bytes(b"asset")
    (tmp_path / "index.html").write_bytes(b"<head></head>")
    now = int(time.time())
    ticket = "f"*64
    state = dict(target=target.reference, purpose="first-use", hold=False, checked=now,
                 until=now+35, binding=proofs.fingerprint("first-use-browser-v1", target.reference, ticket))
    with patch.object(service.runtime, "read_snapshot", return_value=state):
        revoked = []
        worker = Worker(target, ticket, tmp_path, lambda: revoked.append(True))
        assert not worker.awaiting_review()
        state[field] = True if field == "hold" else now-60
        with pytest.raises(PermissionError):
            worker.awaiting_review()
        assert revoked == [True]


def test_deny_on_revocation():
    a, b = socket.socketpair()
    with a, b:
        b.close()
        with patch.object(service, "control", return_value=a), \
                patch.object(service.runtime, "read_snapshot", return_value=inputs()), \
                patch.object(service, "start_worker") as start, pytest.raises(PermissionError):
            service.run(None, os.geteuid()+11, os.geteuid()+12)
        start.assert_not_called()


def test_idle_revocation_closes_worker():
    a, b = socket.socketpair()
    source = inputs()
    with a, b, patch.object(service, "control", return_value=a), \
            patch.object(service.runtime, "read_snapshot", return_value=source), \
            patch.object(service, "start_worker") as start:
        start.return_value.awaiting_review.side_effect = PermissionError
        with pytest.raises(PermissionError):
            service.run(None, os.geteuid()+11, os.geteuid()+12)
        start.return_value.close.assert_called_once()


def test_review_channel_only():
    a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    source = inputs()
    with a, b, patch.object(service, "control", return_value=a), \
            patch.object(service.runtime, "read_snapshot", return_value=source), \
            patch.object(service, "start_worker") as start, patch.object(service, "serve_once") as serve:
        def pending():
            b.sendall(b"not-approved")
            return "e"*64
        start.return_value.pending_pin.side_effect = pending
        with pytest.raises(PermissionError):
            service.run(None, os.geteuid()+11, os.geteuid()+12)
        assert b.recv(128) == b"e"*64
        serve.assert_not_called()
        start.return_value.close.assert_called_once()
