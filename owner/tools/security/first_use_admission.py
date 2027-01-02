"""Local private first-use startup. No HTTP entry, real approvals or ticket persistence."""
import re

from apps.owner_reporting import first_use, proofs, runtime
from first_use_channel import check, receive, send, verify_peer

TAG = "tcareer-first-use-start-v1"


def handover(conn, peer, window, publish):
    """Consume once. The trusted publisher sees only the binding, never the ticket."""
    try:
        with conn:
            verify_peer(conn, *peer)
            ticket = window.claim()
            state = window.snapshot()
            check(publish(state.copy()) is True)
            current = window.snapshot()
            fields = (state["target"], state["binding"], state["until"])
            check((current["target"], current["binding"], current["until"]) == fields)
            send(conn, [TAG, state["target"], state["until"], ticket])
            reply = receive(conn)
            check(reply == [TAG, "ready", *fields] and type(reply[-1]) is int)
            window.snapshot()
            # The authenticated browser connector is a separate trusted consumer.
            return ticket
    except BaseException:
        window.close()
        raise


def start_worker(conn, peer, target, assets, revoke):
    """Only an authenticated supervisor can start one worker for the pinned target."""
    # The supervisor imports handover from this module without the HTTP worker.
    from apps.owner_reporting.first_use_worker import Worker

    with conn:
        try:
            verify_peer(conn, *peer)
            message = receive(conn)
            check(len(message) == 4 and message[:2] == [TAG, target.reference])
            until, ticket = message[2:]
            check(type(until) is int and type(ticket) is str and re.fullmatch("[0-9a-f]{64}", ticket))
            binding = proofs.fingerprint("first-use-browser-v1", target.reference, ticket)
            state = runtime.read_snapshot(first_use.AUTHORITY)
            check(state["binding"] == binding and state["until"] == until)
        except BaseException:
            revoke()
            raise
        worker = Worker(target, ticket, assets, revoke)
        try:
            state = runtime.read_snapshot(first_use.AUTHORITY)
            check(state["binding"] == binding and state["until"] == until and state["hold"] is False)
            send(conn, [TAG, "ready", target.reference, binding, until])
            return worker
        except BaseException:
            worker.close()
            raise
