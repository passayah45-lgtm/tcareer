"""Synthetic two-passkey verifier and operator refusals. No enrollment or delivery."""
import os
import re
import secrets
import socket
import time
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from fido2.cose import ES256
from fido2.webauthn import (AttestedCredentialData, AuthenticationResponse,
                            AuthenticatorAssertionResponse, AuthenticatorData, CollectedClientData)

from apps.owner_reporting import first_use, proofs, runtime
import attended_pair_review as review
import pair_review_channel as channel


@pytest.mark.parametrize("fault", [
    "none", "wrong_key", "wrong_origin", "wrong_id", "no_uv", "bad_challenge", "old_assertion",
    "duplicate", "revoked", "stale_monitor", "changed_scope", "wrong_window", "wrong_purpose",
    "refused", "operator_timeout", "revoked_at_prompt", "expired_assertion", "other_order", "clock_back",
    "extra_field", "bad_nonce", "changed_expiry", "expiry_type", "wrong_target",
    "linked", "linked_cancel", "linked_revoked",
])
def test_attended(monkeypatch, fault):
    now = int(time.time())
    monkeypatch.setattr(review.time, "time", lambda: now)
    target = first_use.Target("1"*40, "2"*64, "3"*64, 123, 456, "test-client-00000001",
                              "syntheticfixture@gmail.com", b"a"*32, b"b"*32, now+300)
    state = dict(purpose="first-use", target=target.reference, binding="a"*64,
                 checked=now, until=now+300, hold=False)
    devices = [ec.generate_private_key(ec.SECP256R1()) for _ in range(2)]
    pair = [AttestedCredentialData.create(bytes(16), secrets.token_bytes(32),
            ES256.from_cryptography_key(key.public_key())) for key in devices]
    public = [item.hex() for item in pair]
    policy = runtime.policy_from(dict(target.fields(), credentials=public), target.client_id.encode())
    frame = [review.PURPOSE, state["target"], state["binding"], state["until"], "b"*64]
    if fault == "wrong_window":
        frame[2] = "0"*64
    if fault == "wrong_purpose":
        frame[0] = "login"
    if fault == "extra_field":
        frame.append(True)
    if fault == "bad_nonce":
        frame[4] = "short"
    if fault == "changed_expiry":
        frame[3] -= 1
    if fault == "expiry_type":
        frame[3] = float(frame[3])
    if fault == "wrong_target":
        frame[1] = "0"*64
    linked = fault.startswith("linked")
    if linked:
        window = channel.Window(target, lambda: dict(release=target.release, target=target.reference,
                                                      checked=now, hold=False))
        window.claim()
        state = window.snapshot()
        monkeypatch.setattr(channel, "verify_peer", MagicMock())
    else:
        conn = MagicMock()
        monkeypatch.setattr(review, "receive", lambda _: frame)
        monkeypatch.setattr(review, "send", MagicMock())
    binding = state["binding"]
    monkeypatch.setattr(review, "verify_peer", MagicMock())
    tick = [200.0]
    if not linked:
        monkeypatch.setattr(review.time, "monotonic", lambda: tick[0])
    if fault == "stale_monitor":
        state["checked"] -= 30
    prompts, replies, comparisons = [], [], []

    def prove(index, options, nonce):
        assert options["userVerification"] == "required"
        observed = public[::-1] if fault == "other_order" else public
        comparisons.append(proofs.fingerprint(
            proofs.AUDIENCE, review.PURPOSE, target.release, target.reference, binding,
            now+300, observed, nonce))
        origin = "https://example.test" if fault == "wrong_origin" else first_use.ORIGIN
        challenge = "Z"*44 if fault == "bad_challenge" else options["challenge"]
        client = CollectedClientData.create("webauthn.get", challenge, origin)
        auth = AuthenticatorData.create(proofs.server().rp.id_hash, 1 if fault == "no_uv" else 5, 0)
        key = devices[1-index] if fault == "wrong_key" else devices[index]
        sig = key.sign(auth + client.hash, ec.ECDSA(hashes.SHA256()))
        raw_id = pair[1-index if fault == "wrong_id" else index].credential_id
        response = AuthenticationResponse(raw_id=raw_id, response=AuthenticatorAssertionResponse(
            client_data=client, authenticator_data=auth, signature=sig))
        if fault == "revoked":
            state["hold"] = True
        if fault == "changed_scope":
            state["binding"] = "f"*64
        if fault == "expired_assertion":
            tick[0] += 120
        if fault == "clock_back":
            tick[0] -= 1
        replies.append(dict(response))
        return replies[0] if fault == "old_assertion" else replies[-1]

    def confirm(release, reference, current):
        assert current()
        assert len(replies) == 2 and release == target.release
        prompts.append(reference)
        if fault in ("refused", "linked_cancel") or comparisons != [reference, reference]:
            raise PermissionError()
        if fault in ("revoked_at_prompt", "linked_revoked"):
            state["hold"] = True
        if fault == "operator_timeout":
            tick[0] += 30

    monkeypatch.setattr(review, "_confirm", confirm)
    if linked:
        # Real packet framing and half-closes; process identities are simulated here.
        left, right = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        with left, right, ThreadPoolExecutor(max_workers=1) as pool:
            left.settimeout(3)
            right.settimeout(3)
            response = pool.submit(channel.read_review, left, (10004, 204), (10001, 201),
                                   (10003, 203), window)
            args = (right, (10002, 202), target, state.copy, public, prove)
            if fault == "linked":
                review.attend(*args)
                assert response.result(timeout=4) == review.Review(target.reference, binding, now+300, policy.pin)
            else:
                with pytest.raises(PermissionError):
                    review.attend(*args)
                with pytest.raises(PermissionError):
                    response.result(timeout=4)
            assert len(prompts) == 1 and left.fileno() == right.fileno() == -1
        window.close()
        return
    args = (conn, (10002, 202), target, state.copy, public if fault != "duplicate" else [public[0]]*2, prove)
    if fault == "none":
        review.attend(*args)
        assert len(prompts) == 1
        review.verify_peer.assert_called_once_with(conn, 10002, 202)
        review.send.assert_called_once_with(conn, [*frame, now, policy.pin])
    else:
        with pytest.raises((PermissionError, ValueError)):
            review.attend(*args)
        review.send.assert_not_called()
        assert len(prompts) == int(fault in {"refused", "operator_timeout", "revoked_at_prompt", "other_order"})
    conn.__exit__.assert_called_once()


@pytest.mark.skipif(not hasattr(os, "forkpty") or os.geteuid() == 0, reason="Unprivileged Linux PTY")
@pytest.mark.parametrize("action", ["confirm", "cancel", "wrong", "revoked", "timeout"])
def test_disposable_console(action):
    """No connection or handoff. Exercise the foreground prompt against synthetic values."""
    import select
    import signal

    pid, fd = os.forkpty()
    if not pid:
        signal.alarm(5)
        try:
            if action == "timeout":
                ticks = iter([0, 31])
                review.time.monotonic = lambda: next(ticks)
            review._confirm("1"*40, "2"*64, lambda: action != "revoked")
        except PermissionError:
            os._exit(2)
        except BaseException:
            os._exit(3)
        os._exit(0)
    try:
        prompt = b""
        while b"Enter to cancel:" not in prompt:
            assert select.select([fd], [], [], 3)[0]
            part = os.read(fd, 1024)
            assert part and len(prompt) < 2048
            prompt += part
        assert b"2"*64 in prompt
        if action in ("confirm", "cancel", "wrong"):
            phrase = re.search(rb"type (PAIR [0-9a-f]{6}) or", prompt)[1]
            value = {"confirm": phrase, "cancel": b"", "wrong": b"PAIR wrong"}[action]
            os.write(fd, value + b"\n")
    finally:
        _, status = os.waitpid(pid, 0)
        os.close(fd)
    assert os.waitstatus_to_exitcode(status) == (0 if action == "confirm" else 2)
