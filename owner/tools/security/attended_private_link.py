"""Private client transport. Three one-use connections, no approval or ticket."""
from contextlib import ExitStack, contextmanager
import re
import select
import time

from fido2.utils import websafe_encode
from fido2.webauthn import AttestedCredentialData

from apps.owner_reporting import proofs
from first_use_channel import check, public_pair, receive, send, verify_peer

TAG = "tcareer-private-proof-v1"
REVIEW = "tcareer-held-pair-review-v1"


@contextmanager
def _session(links, peer, release, observe):
    with ExitStack() as stack:
        streams = [stack.enter_context(s) for s in links]
        check(len(streams) == len({s.fileno() for s in streams}) == 3)
        for stream in streams:
            verify_peer(stream, *peer)
        check(type(release) is str and re.fullmatch("[0-9a-f]{40}", release))
        started = tick = time.monotonic()
        wall, checked = int(time.time()), 0

        def current():
            nonlocal tick, wall, checked
            state = observe()
            now, moment = int(time.time()), time.monotonic()
            check(type(state) is dict and set(state) == {
                "purpose", "target", "binding", "until", "checked", "hold"})
            check(state["purpose"] == "first-use" and state["hold"] is False)
            check(all(type(state[k]) is str and re.fullmatch("[a-f0-9]{64}", state[k])
                      for k in ("target", "binding")))
            check(type(state["until"]) is int and type(state["checked"]) is int
                  and checked <= state["checked"] <= now < state["checked"] + 30
                  and wall <= now < state["until"] <= state["checked"] + 600
                  and tick <= moment < started + 600)
            wall, tick, checked = now, moment, state["checked"]
            return [TAG, release, state["target"], state["binding"], state["until"]]

        scope = current()

        def live():
            check(current() == scope)

        def read(stream, seconds):
            stop = time.monotonic() + seconds
            while not select.select([stream], [], [], 0.25)[0]:
                live()
                check(time.monotonic() < stop)
            frame = receive(stream)
            live()
            check(time.monotonic() < stop and len(frame) > 5
                  and type(frame[4]) is int and frame[:5] == scope)
            return frame[5:]

        yield scope, live, read, streams


def client(links, reviewer, release, observe, observer, assertion, display):
    """Trusted private client only. Never accept a proposed reference or role."""
    from private_pair_observer import PairObserver

    with ExitStack() as stack:
        if type(observer) is PairObserver:
            stack.callback(observer.close)
        scope, live, read, streams = stack.enter_context(_session(links, reviewer, release, observe))
        check(type(observer) is PairObserver and observer.binding.hex() == scope[3])
        pair = public_pair(observer.take())
        devices = [AttestedCredentialData(bytes.fromhex(item)) for item in pair]
        check(devices[0].credential_id != devices[1].credential_id and devices[0].public_key != devices[1].public_key)
        send(streams[0], [*scope, pair])
        nonce = None
        for index, device in enumerate(devices):
            stream = streams[index + 1]
            frame = read(stream, 120)
            check(len(frame) == 3 and type(frame[0]) is int and frame[0] == index)
            _, challenge_nonce, options = frame
            check(type(challenge_nonce) is str and re.fullmatch("[0-9a-f]{64}", challenge_nonce))
            check(index == 0 or challenge_nonce == nonce)
            nonce = challenge_nonce
            check(type(options) is dict and options.get("rpId") == "tcareerjobs.com"
                  and options.get("userVerification") == "required"
                  and options.get("allowCredentials") == [
                      {"type": "public-key", "id": websafe_encode(device.credential_id)}])
            check(set(options) <= {"rpId", "userVerification", "allowCredentials", "challenge", "timeout"}
                  and type(options.get("challenge")) is str
                  and re.fullmatch("[a-zA-Z0-9_-]{43}", options["challenge"]))
            live()
            reply = assertion(index, options)
            live()
            check(type(reply) is dict and reply.get("rawId") == websafe_encode(device.credential_id))
            send(stream, [*scope, index, reply])
        live()
        display(proofs.fingerprint(proofs.AUDIENCE, REVIEW, *scope[1:], pair, nonce))
        live()


def reviewer(links, client_peer, supervisor, supervisor_peer, target, observe):
    """No client credential, shared secret or operator approval enters the launcher."""
    from attended_pair_review import attend

    with supervisor, _session(links, client_peer, target.release, observe) as (scope, live, read, streams):
        check(client_peer[0] != supervisor_peer[0] and client_peer[1] != supervisor_peer[1])
        check(target.reference == scope[2])
        pair_frame = read(streams[0], 600)
        check(len(pair_frame) == 1)
        pair = public_pair(pair_frame[0])

        def prove(index, options, nonce):
            live()
            stream = streams[index + 1]
            send(stream, [*scope, index, nonce, options])
            frame = read(stream, 120)
            check(len(frame) == 2 and type(frame[0]) is int and frame[0] == index and type(frame[1]) is dict)
            return frame[1]

        attend(supervisor, supervisor_peer, target, observe, pair, prove)
