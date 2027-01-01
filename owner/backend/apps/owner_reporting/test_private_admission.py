"""Protocol tests only. No host approvals, real credentials or public handlers."""
from contextlib import nullcontext
import json
import time
from unittest.mock import MagicMock, Mock

import pytest
from apps.owner_reporting import proofs
import first_use_admission as admission
import first_use_channel as channel
import first_use_connector as connector


@pytest.fixture
def envelope():
    target, ticket = "a"*64, "b"*64
    binding = proofs.fingerprint("first-use-browser-v1", target, ticket)
    return [connector.TAG, target, binding, int(time.time()) + 60, ticket]


@pytest.mark.parametrize("fault", [
    "none", "peer", "protocol", "target", "deadline", "binding", "ticket", "extra", "expired",
])
def test_private_consumer(monkeypatch, envelope, fault):
    _, target, binding, until, ticket = envelope
    reply = envelope.copy()
    if fault == "extra":
        reply.append("untrusted")
    elif fault == "expired":
        until = int(time.time())
    elif fault not in ("none", "peer"):
        reply[["protocol", "target", "binding", "deadline", "ticket"].index(fault)] = "e"*64
    peer = Mock(side_effect=PermissionError if fault == "peer" else None)
    monkeypatch.setattr(connector, "verify_peer", peer)
    sent = []
    monkeypatch.setattr(connector, "send", lambda sock, data: sent.append(data))
    monkeypatch.setattr(connector, "receive", lambda sock: reply)
    delivered = []
    with nullcontext() if fault == "none" else pytest.raises(PermissionError):
        connector.connect(nullcontext(), (101, 102), target, binding, until, delivered.append)
    assert delivered == ([ticket] if fault == "none" else [])
    assert sent == ([] if fault in ("peer", "expired") else [envelope[:-1]])


@pytest.mark.parametrize("fault", ["none", "same-user", "same-process", "target", "withdrawn", "send"])
def test_operator_handoff(monkeypatch, envelope, fault):
    _, target, binding, until, ticket = envelope
    window = Mock()
    window.snapshot.return_value = dict(target=target, binding=binding, until=until,
                                        hold=fault == "withdrawn", purpose="first-use")
    handover = Mock(return_value=ticket)
    monkeypatch.setattr(admission, "handover", handover)
    monkeypatch.setattr(connector, "verify_peer", Mock())
    request = envelope[:-1]
    if fault == "target":
        request[1] = "f"*64
    monkeypatch.setattr(connector, "receive", lambda conn: request)
    sender = Mock(side_effect=BrokenPipeError if fault == "send" else None)
    monkeypatch.setattr(connector, "send", sender)
    peer = (101 if fault == "same-user" else 201, 102 if fault == "same-process" else 202)
    browser = nullcontext()
    with nullcontext() if fault == "none" else pytest.raises(OSError):
        connector.admit(nullcontext(), (101, 102), browser, peer, window, Mock())
    if fault in ("same-user", "same-process"):
        handover.assert_not_called()
    if fault in ("none", "send"):
        sender.assert_called_once_with(browser, envelope)
    else:
        sender.assert_not_called()
    assert window.close.call_count == int(fault != "none")


def test_no_second_delivery_on_consumed_channel(monkeypatch, envelope):
    _, target, binding, until, ticket = envelope
    packets = iter([(json.dumps(envelope).encode(), [], 0, None), (b"", [], 0, None)])
    sock = MagicMock()
    sock.recvmsg.side_effect = packets
    sock.recv.return_value = b""
    monkeypatch.setattr(connector, "verify_peer", Mock())
    monkeypatch.setattr(connector, "send", Mock())
    delivered = []
    for attempt in range(2):
        with pytest.raises(PermissionError) if attempt else nullcontext():
            connector.connect(sock, (101, 102), target, binding, until, delivered.append)
    assert delivered == [ticket]


@pytest.mark.parametrize("raw,flags,tail", [(b"", 0, b""), (b"[]", 1, b""), (b"[]", 0, b"x"), (b"{}", 0, b"")])
def test_bad_framing(raw, flags, tail):
    sock = Mock()
    sock.recvmsg.return_value = raw, [], flags, None
    sock.recv.return_value = tail
    with pytest.raises(PermissionError):
        channel.receive(sock)
