"""Only virtual credentials and local packet sockets. Never publish approval or create a seat."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import secrets
import socket
import time

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from fido2.cose import ES256
from fido2.webauthn import (AttestedCredentialData, AttestationObject, AuthenticationResponse,
                            AuthenticatorAssertionResponse, AuthenticatorAttestationResponse,
                            AuthenticatorData, CollectedClientData, RegistrationResponse)
import pytest

from apps.owner_reporting import first_use, proofs
from apps.owner_reporting.first_pair import FirstPair
import attended_pair_review
import attended_private_link as link
from first_use_channel import receive, send
from private_pair_observer import PairObserver


def response(key, device, options, create=False):
    origin = first_use.ORIGIN
    client = CollectedClientData.create("webauthn.create" if create else "webauthn.get",
                                        options["challenge"], origin)
    rp = proofs.server().rp.id_hash
    if create:
        auth = AuthenticatorData.create(rp, 69, 0, device)
        reply = AuthenticatorAttestationResponse(client_data=client,
                                                  attestation_object=AttestationObject.create("none", auth, {}))
        return dict(RegistrationResponse(raw_id=device.credential_id, response=reply))
    auth = AuthenticatorData.create(rp, 5, 0)
    reply = AuthenticatorAssertionResponse(client_data=client, authenticator_data=auth,
                                            signature=key.sign(auth + client.hash, ec.ECDSA(hashes.SHA256())))
    return dict(AuthenticationResponse(raw_id=device.credential_id, response=reply))


@pytest.fixture
def observed():
    keys = [ec.generate_private_key(ec.SECP256R1()) for _ in range(2)]
    devices = [AttestedCredentialData.create(bytes(16), secrets.token_bytes(32),
               ES256.from_cryptography_key(key.public_key())) for key in keys]
    binding = secrets.token_bytes(32)
    worker = FirstPair(proofs.server(), lambda: binding)
    steps = []
    for key, device in zip(keys, devices):
        for create in (True, False):
            options = dict(worker.begin())
            reply = response(key, device, options, create)
            worker.finish(reply)
            steps.append((options, reply))
    return binding, steps, worker.take(), keys, devices


@pytest.mark.parametrize("fault", ["none", "origin", "weak", "wrong_user", "replay", "binding", "expired",
                                   "incomplete", "challenge", "substitution", "out_of_order"])
def test_direct_observation(observed, fault):
    binding, steps, expected, _, _ = observed
    now = [100]
    observer = PairObserver(proofs.server(), lambda: binding, lambda: now[0])
    if fault == "origin":
        steps[0][0]["rp"]["id"] = "other.invalid"
    if fault == "weak":
        steps[3][0]["userVerification"] = "preferred"
    if fault == "wrong_user":
        steps[2][0]["user"]["id"] = secrets.token_urlsafe(32)
    if fault == "challenge":
        steps[3][0]["challenge"] = steps[1][0]["challenge"]
    if fault == "substitution":
        steps[3][0]["allowCredentials"] = steps[1][0]["allowCredentials"]
    if fault == "out_of_order":
        steps.reverse()

    def exchange():
        nonlocal binding
        for index, (options, reply) in enumerate(steps):
            observer.begin(options)
            if index == 3:
                if fault == "binding":
                    binding = secrets.token_bytes(32)
                if fault == "expired":
                    now[0] += 120
                if fault == "incomplete":
                    observer.take()
                if fault == "replay":
                    reply = steps[1][1]
            observer.finish(reply)
        return observer.take()

    if fault == "none":
        assert exchange() == [key.hex() for key in expected]
    else:
        with pytest.raises(PermissionError):
            exchange()
    assert observer.closed and not observer.verified and observer.pending is None
    with pytest.raises(PermissionError):
        observer.take()


@pytest.mark.parametrize("fault", ["none", "foreign", "revoked", "stale", "disconnect", "wrong_device"])
def test_client_proof_path(observed, fault, monkeypatch):
    binding, steps, expected, keys, devices = observed
    observer = PairObserver(proofs.server(), lambda: binding)
    for options, reply in steps:
        observer.begin(options)
        observer.finish(reply)
    now = int(time.time())
    target = first_use.Target("1"*40, "2"*64, "3"*64, 123, 456, "test-client-00000001",
                              "syntheticfixture@gmail.com", b"a"*32, b"b"*32, now+300)
    state = dict(purpose="first-use", target=target.reference, binding=binding.hex(),
                 checked=now, until=now+300, hold=False)
    shown, prompts = [], []

    def assert_key(index, options):
        assert options["userVerification"] == "required"
        if fault == "revoked":
            state["hold"] = True
        return response(keys[1-index if fault == "wrong_device" else index], devices[index], options)

    def prompt(release, reference, current):
        assert current() and release == target.release and shown == [reference]
        prompts.append(reference)

    # Only peer identity and the human decision are simulated. Real packet framing and FIDO2 verification.
    monkeypatch.setattr(link, "verify_peer", lambda *args: None)
    monkeypatch.setattr(attended_pair_review, "verify_peer", lambda *args: None)
    monkeypatch.setattr(attended_pair_review, "_confirm", prompt)
    with ThreadPoolExecutor(max_workers=1) as pool, ExitStack() as stack:
        def pair():
            sockets = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
            for stream in sockets:
                stack.enter_context(stream)
                stream.settimeout(3)
            return sockets

        clients, reviews = zip(*(pair() for _ in range(3)))
        supervisor, reviewer = pair()
        if fault == "foreign":
            state["binding"] = "0"*64
        if fault == "stale":
            state["checked"] -= 30
        if fault == "disconnect":
            reviews[0].close()
        args = (clients, (103, 203), target.release, state.copy, observer, assert_key, shown.append)
        if fault in ("stale", "foreign", "disconnect"):
            with pytest.raises((PermissionError, OSError)):
                link.client(*args)
        else:
            result = pool.submit(link.reviewer, reviews, (101, 201), reviewer, (102, 202), target, state.copy)
            if fault in ("revoked", "wrong_device"):
                with pytest.raises(PermissionError):
                    link.client(*args)
                assert not shown
            else:
                link.client(*args)
            if fault == "none":
                request = [link.REVIEW, target.reference, binding.hex(), state["until"], secrets.token_hex(32)]
                send(supervisor, request)
                answer = receive(supervisor)
                result.result(timeout=4)
                assert answer[:5] == request and len(answer) == 7
                assert prompts == shown and len(shown) == 1
                assert [bytes(item) for item in devices] == list(expected)
            else:
                with pytest.raises((ValueError, PermissionError, OSError)):
                    result.result(timeout=4)
        if fault != "none":
            assert not prompts
        assert observer.closed and all(s.fileno() == -1 for s in clients)
