"""One supervised handoff only. No operator UI, approval issuer, account or mail."""
import secrets
import select
import time

from apps.owner_reporting.held_handoff import Review
from first_use_channel import check, encode, receive, send, verify_peer
from first_use_window import Window
from pair_supervisor import supervise

PURPOSE = "tcareer-held-pair-review-v1"


def _scope(window):
    state = window.snapshot()
    check(state["purpose"] == "first-use" and state["hold"] is False)
    return [state["target"], state["binding"], state["until"]]


def read_review(conn, reviewer_peer, worker_peer, connector_peer, window):
    """A fresh challenge binds this response to one waiting supervisor."""
    with conn:
        check(type(window) is Window)
        peers = (reviewer_peer, worker_peer, connector_peer)
        check(all(type(p) is tuple and len(p) == 2 and all(type(i) is int for i in p) for p in peers))
        check(len({p[0] for p in peers}) == len({p[1] for p in peers}) == 3)
        verify_peer(conn, *reviewer_peer)
        scope = _scope(window)
        request = [PURPOSE, *scope, secrets.token_hex(32)]
        start = time.monotonic()
        try:
            # A failed assertion may close the reviewer before this first write.
            send(conn, request)
            while not select.select([conn], [], [], 0.25)[0]:
                check(time.monotonic() - start < 30 and _scope(window) == scope)
            answer = receive(conn)
        except (OSError, ValueError, RecursionError):
            raise PermissionError("Private review refused") from None
        check(len(answer) == 7 and type(answer[3]) is int and answer[:5] == request)
        approved_at, pin = answer[5:]
        review = Review(*scope, pin)
        encode(review)
        check(type(approved_at) is int and approved_at <= int(time.time()) < approved_at + 30)
        check(0 <= time.monotonic() - start < 30 and _scope(window) == scope)
        return review


def supervise_reviewed(listener, worker_peer, connector, connector_peer, target, window,
                       publish, reviewer, reviewer_peer):
    """The launcher must pin all three remote identities out of band."""
    with reviewer:
        def decision():
            return read_review(reviewer, reviewer_peer, worker_peer, connector_peer, window)

        return supervise(listener, worker_peer, connector, connector_peer, target, window, publish, decision)
