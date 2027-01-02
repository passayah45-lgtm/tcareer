"""Local attended verifier, outside the enrollment worker. Never provision or log."""
import os
import re
import secrets
import select
import sys
import time

from fido2.webauthn import AuthenticationResponse, UserVerificationRequirement

from apps.owner_reporting import first_use, proofs, runtime
from apps.owner_reporting.held_handoff import Review
from first_use_channel import check, encode, public_pair, receive, send, verify_peer
from pair_review_channel import PURPOSE


def _confirm(release, reference, current):
    """Private foreground terminal only; no approval argument, pipe or saved command."""
    import termios

    check(sys.platform == "linux" and os.getuid() == os.geteuid() != 0)
    check(all(os.isatty(fd) for fd in (0, 1, 2)))
    check(os.ttyname(0) == os.ttyname(1) == os.ttyname(2))
    check(os.tcgetpgrp(0) == os.getpgrp() and termios.tcgetattr(0)[3] & termios.ICANON)
    deadline = time.monotonic() + 30
    phrase = "PAIR " + secrets.token_hex(3)
    termios.tcflush(0, termios.TCIFLUSH)
    prompt = ("T-Career | Review two keys for a disabled reporting seat only.\n"
              f"Release: {release}\nOne-use review reference: {reference}\n"
              "Confirm two separately controlled devices and match the full reference on the trusted client.\n"
              f"If both match, type {phrase} or press Enter to cancel:\n").encode("ascii")
    check(os.write(1, prompt) == len(prompt))
    while not select.select([0], [], [], 0.25)[0]:
        check(time.monotonic() < deadline and current())
    check(time.monotonic() < deadline and current())
    check(os.tcgetpgrp(0) == os.getpgrp())
    check(os.read(0, 64) == phrase.encode("ascii") + b"\n")


def comparison(release, ref, binding, until, registrations, nonce):
    """Recompute on the private client using its own observed public pair and scope."""
    return proofs.fingerprint(proofs.AUDIENCE, PURPOSE, release, ref, binding, until,
                              public_pair(registrations), nonce)


def attend(conn, supervisor_peer, target, observe, registrations, prove):
    """One connection, one attempt. No authority can be supplied by the worker.

    The launcher pins the peer, target and revocable monitor. The private client
    supplies two observed public registrations and answers fresh assertions
    before the worker finishes. The supervisor request then starts the prompt.
    """
    with conn:
        verify_peer(conn, *supervisor_peer)
        check(type(target) is first_use.Target)
        policy = runtime.policy_from(dict(target.fields(), credentials=public_pair(registrations)),
                                     target.client_id.encode("ascii"))
        last_check = 0
        last_wall = int(time.time())
        started = last_tick = time.monotonic()

        def live():
            nonlocal last_check, last_wall, last_tick
            snapshot = observe()
            now, tick = int(time.time()), time.monotonic()
            check(type(snapshot) is dict and set(snapshot) == {
                "purpose", "target", "binding", "checked", "until", "hold"})
            check(snapshot["purpose"] == "first-use" and snapshot["hold"] is False)
            check(type(snapshot["checked"]) is int and type(snapshot["until"]) is int
                  and last_check <= snapshot["checked"] <= now < snapshot["checked"] + 30
                  and now < snapshot["until"] <= min(target.valid_until, snapshot["checked"] + 600))
            check(last_wall <= now and last_tick <= tick < started + 240)
            check(snapshot["target"] == target.reference)
            last_check, last_wall, last_tick = snapshot["checked"], now, tick
            return Review(snapshot["target"], snapshot["binding"], snapshot["until"], policy.pin)

        decision = live()
        _, ref, binding, until, pin = encode(decision)
        check(type(target.release) is str and re.fullmatch("[0-9a-f]{40}", target.release))
        nonce = secrets.token_hex(32)
        reference = comparison(target.release, ref, binding, until,
                               [item.hex() for item in policy.credentials], nonce)
        server = proofs.server()
        for index, device in enumerate(policy.devices):
            check(live() == decision)
            deadline = time.monotonic() + 120
            challenge = bytes.fromhex(proofs.fingerprint(PURPOSE, reference, index, secrets.token_hex(32)))
            options, state = server.authenticate_begin(
                [device], challenge=challenge, user_verification=UserVerificationRequirement.REQUIRED)
            response = AuthenticationResponse.from_dict(prove(index, dict(options.public_key), nonce))
            check(response.raw_id == device.credential_id)
            verified = server.authenticate_complete(state, [device], response)
            check(verified == device and time.monotonic() < deadline and live() == decision)

        # No approval in advance: require the pending supervisor challenge and
        # local user action on this exact pair, then re-check live revocation.
        frame = receive(conn)
        check(len(frame) == 5 and type(frame[3]) is int and frame[:4] == [PURPOSE, ref, binding, until]
              and type(frame[4]) is str and re.fullmatch("[a-f0-9]{64}", frame[4]))
        check(live() == decision)
        prompted = time.monotonic()
        _confirm(target.release, reference, lambda: live() == decision)
        check(live() == decision and 0 <= time.monotonic() - prompted < 30)
        send(conn, [*frame, last_wall, pin])
