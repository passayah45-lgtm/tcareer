"""Synthetic supervisor review. No production grants or external services."""
import socket
from unittest.mock import MagicMock

import pytest

from apps.owner_reporting.held_handoff import Review
import pair_review_channel as channel

REVIEWER = (12004, 204)
WORKER = (12001, 201)
CONNECTOR = (12002, 202)
APPROVED = Review("1" * 64, "2" * 64, 150, "3" * 64)


def setup_channel(monkeypatch):
    conn = MagicMock()
    conn.__enter__.return_value = conn
    window = MagicMock(spec=channel.Window)
    monkeypatch.setattr(channel, "Window", type(window))
    window.snapshot.return_value = dict(purpose="first-use", hold=False, target=APPROVED.target,
                                        binding=APPROVED.binding, until=APPROVED.until)
    monkeypatch.setattr(channel, "verify_peer", MagicMock())
    monkeypatch.setattr(channel, "send", MagicMock())
    monkeypatch.setattr(channel.time, "time", lambda: 120)
    monkeypatch.setattr(channel.select, "select", lambda read, *_: (read, [], []))
    return conn, window


@pytest.mark.parametrize("fault", [
    "none", "replay", "wrong_purpose", "wrong_target", "wrong_binding", "wrong_expiry",
    "stale", "future", "boolean", "wrong_pin_type", "extra", "withdrawn", "same_uid", "same_pid",
])
def test_review_receipt(monkeypatch, fault):
    conn, window = setup_channel(monkeypatch)

    def answer(sock):
        assert sock is conn
        request = channel.send.call_args.args[1]
        assert request[:4] == [channel.PURPOSE, APPROVED.target, APPROVED.binding, APPROVED.until]
        assert len(request) == 5 and len(request[4]) == 64 and APPROVED.pin not in request
        reply = [*request, 119, APPROVED.pin]
        changes = {"replay": (4, "0" * 64), "wrong_purpose": (0, "login"),
                   "wrong_target": (1, "4" * 64), "wrong_binding": (2, "5" * 64),
                   "wrong_expiry": (3, 150.0), "stale": (5, 90), "future": (5, 121),
                   "boolean": (5, True), "wrong_pin_type": (6, True)}
        if fault in changes:
            index, value = changes[fault]
            reply[index] = value
        if fault == "extra":
            reply.append(0)
        if fault == "withdrawn":
            window.snapshot.return_value["hold"] = True
        return reply

    monkeypatch.setattr(channel, "receive", answer)
    peer = {"same_uid": (WORKER[0], REVIEWER[1]), "same_pid": (REVIEWER[0], CONNECTOR[1])}.get(fault, REVIEWER)
    args = (conn, peer, WORKER, CONNECTOR, window)
    if fault == "none":
        assert channel.read_review(*args) == APPROVED
        channel.verify_peer.assert_called_once_with(conn, *REVIEWER)
    else:
        with pytest.raises(PermissionError):
            channel.read_review(*args)
    conn.__exit__.assert_called_once()


@pytest.mark.skipif(not hasattr(socket, "SOCK_SEQPACKET"), reason="Local sequenced packets only")
def test_reviewer_disconnected_before_challenge(monkeypatch):
    # The reviewer can reject a bad assertion before the worker finishes.
    # The supervisor must report refusal instead of leaking a transport error.
    window = MagicMock(spec=channel.Window)
    monkeypatch.setattr(channel, "Window", type(window))
    window.snapshot.return_value = dict(purpose="first-use", hold=False, target=APPROVED.target,
                                        binding=APPROVED.binding, until=APPROVED.until)
    monkeypatch.setattr(channel, "verify_peer", MagicMock())
    local, remote = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    with local, remote:
        remote.close()
        local.settimeout(1)
        with pytest.raises(PermissionError, match="Private review refused"):
            channel.read_review(local, REVIEWER, WORKER, CONNECTOR, window)
        assert local.fileno() == -1
