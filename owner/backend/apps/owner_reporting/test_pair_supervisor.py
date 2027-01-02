"""Synthetic Linux socket messages. No grants, database, mail or real passkeys."""
from dataclasses import replace
import json
import secrets
import socket
import struct
import sys
import time
from unittest.mock import MagicMock

import pytest

if sys.platform == "linux":
    from cryptography.hazmat.primitives.asymmetric import ec
    from fido2.cose import ES256
    from fido2.webauthn import AttestedCredentialData

    from apps.owner_reporting import first_use, runtime
    from apps.owner_reporting.held_handoff import Review
    import first_use_admission
    import first_use_channel
    import first_use_connector
    import pair_supervisor as supervisor

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux peer credentials")
WORKER = (12001, 201)
CONNECTOR = (12002, 202)


def channel(peer):
    sock = MagicMock(spec=socket.socket)
    sock.__enter__.return_value = sock
    sock.family = socket.AF_UNIX
    sock.get_inheritable.return_value = False
    sock.send.side_effect = len
    sock.recv.return_value = b""
    options = {socket.SO_TYPE: socket.SOCK_SEQPACKET, socket.SO_ACCEPTCONN: 1,
               socket.SO_PEERCRED: struct.pack("3i", peer[1], peer[0], peer[0])}
    sock.getsockopt.side_effect = lambda level, option, *args: options[option]
    return sock


def frame(*values):
    return json.dumps(values).encode("ascii"), [], 0, None


@pytest.mark.parametrize("fault", [
    "none", "same_role", "wrong_connector", "wrong_life", "wrong_start", "wrong_handoff",
    "no_publication", "disconnected", "truncated", "boolean", "wrong_pin", "wrong_binding",
    "wrong_target", "wrong_expiry", "withdrawn", "extra_connection", "substituted_keys",
])
def test_supervised_pair(monkeypatch, fault):
    monkeypatch.setattr(supervisor.os, "geteuid", lambda: 12003)
    monkeypatch.setattr(supervisor.os, "getpid", lambda: 203)
    target = first_use.Target("1"*40, "2"*64, "3"*64, 123, 456, "test-client-00000001",
                              "syntheticfixture@gmail.com", b"a"*32, b"b"*32, int(time.time())+300)
    keys = [AttestedCredentialData.create(bytes(16), secrets.token_bytes(32),
            ES256.from_cryptography_key(ec.generate_private_key(ec.SECP256R1()).public_key())).hex()
            for _ in range(2)]
    policy = runtime.policy_from(dict(target.fields(), credentials=keys), target.client_id.encode())
    monitor = dict(release=target.release, target=target.reference, checked=int(time.time()), hold=False)
    window = supervisor.Window(target, monitor.copy)
    listener = channel((12003, 203))
    connector = channel(WORKER if fault == "wrong_connector" else CONNECTOR)
    life, start, handoff = [channel((WORKER[0], 999) if fault == "wrong_" + role else WORKER)
                            for role in ("life", "start", "handoff")]
    listener.accept.side_effect = [(sock, None) for sock in (life, start, handoff)]
    life.recvmsg.return_value = (b"" if fault == "disconnected" else policy.pin.encode(), [],
                                 socket.MSG_TRUNC if fault == "truncated" else 0, None)
    approvals = []

    def ready(read, write, error, timeout):
        if timeout == 0:
            return ([listener] if fault == "extra_connection" else []), [], []
        return read, [], []

    monkeypatch.setattr(supervisor.select, "select", ready)

    def publish(state):
        fields = [state[k] for k in ("target", "binding", "until")]
        start.recvmsg.return_value = frame(first_use_admission.TAG, "ready", *fields)
        connector.recvmsg.return_value = frame(first_use_connector.TAG, *fields)
        credentials = keys[::-1] if fault == "substituted_keys" else keys
        handoff.recvmsg.return_value = frame(first_use_channel.TAG, *fields, policy.pin, credentials)
        approvals.append(Review(*fields, policy.pin))
        return fault != "no_publication"

    def decision():
        approved = approvals.pop()
        if fault == "withdrawn":
            monitor["hold"] = True
        if fault == "boolean":
            return True
        changes = {"wrong_pin": {"pin": "0"*64}, "wrong_binding": {"binding": "0"*64},
                   "wrong_target": {"target": "0"*64}, "wrong_expiry": {"until": approved.until-1}}
        return replace(approved, **changes.get(fault, {}))

    def run():
        peer = WORKER if fault == "same_role" else CONNECTOR
        return supervisor.supervise(listener, WORKER, connector, peer, target, window, publish, decision)

    if fault == "none":
        result = run()
        assert result["enabled"] is False and result["hold"] is True
        assert result["policy"]["credentials"] == keys and result["pin"] == policy.pin
        life.send.assert_called_once_with(b"review")
    else:
        with pytest.raises(PermissionError):
            run()
        if fault not in ("wrong_handoff", "substituted_keys"):
            life.send.assert_not_called()
    with pytest.raises(PermissionError):
        window.snapshot()
    for sock in (listener, connector):
        assert sock.__exit__.called
