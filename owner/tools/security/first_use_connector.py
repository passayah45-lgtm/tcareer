"""Single attended connector handoff. No HTTP route, file or command-line ticket."""
import re
import time

from apps.owner_reporting import proofs
from first_use_channel import check, receive, send, verify_peer

TAG = "tcareer-first-use-connector-v1"


def _fields(target, binding, until):
    check(type(until) is int and int(time.time()) < until <= int(time.time()) + 600)
    check(all(type(v) is str and re.fullmatch("[0-9a-f]{64}", v) for v in (target, binding)))
    return [TAG, target, binding, until]


def _live(window, ticket):
    state = window.snapshot()
    fields = _fields(state["target"], state["binding"], state["until"])
    check(state["hold"] is False and state["purpose"] == "first-use")
    check(proofs.fingerprint("first-use-browser-v1", fields[1], ticket) == fields[2])
    return fields


def admit(worker_conn, worker_peer, connector_conn, connector_peer, window, publish):
    """Both sockets and the two distinct role identities come from a trusted launcher."""
    from first_use_admission import handover

    try:
        with worker_conn, connector_conn:
            check(worker_peer[0] != connector_peer[0] and worker_peer[1] != connector_peer[1])
            verify_peer(connector_conn, *connector_peer)
            ticket = handover(worker_conn, worker_peer, window, publish)
            request = receive(connector_conn)
            check(request == _live(window, ticket) and type(request[-1]) is int)
            send(connector_conn, [*request, ticket])
            check(request == _live(window, ticket))
    except BaseException:
        window.close()
        raise


def connect(conn, supervisor, target, binding, until, consume):
    """The launcher pins the public tuple separately. Only the isolated sink sees the ticket."""
    with conn:
        verify_peer(conn, *supervisor)
        fields = _fields(target, binding, until)
        send(conn, fields)
        reply = receive(conn)
        check(len(reply) == 5 and reply[:-1] == fields and type(reply[3]) is int)
        ticket = reply[-1]
        check(type(ticket) is str and re.fullmatch("[0-9a-f]{64}", ticket))
        check(proofs.fingerprint("first-use-browser-v1", target, ticket) == binding)
        check(fields == _fields(target, binding, until))
        consume(ticket)
