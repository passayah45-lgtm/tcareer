"""Local first-pair supervisor adapter. No permit issuer, account writes or delivery."""
from contextlib import ExitStack
import os
import re
import secrets
import select
import socket

from apps.owner_reporting.held_handoff import Review
from first_use_channel import HeldProxy, check, encode, verify_peer
from first_use_connector import admit
from first_use_window import Window


def _worker(listener, peer):
    check(select.select([listener], [], [], 3)[0])
    conn, _ = listener.accept()
    try:
        verify_peer(conn, *peer)
        return conn
    except BaseException:
        conn.close()
        raise


def _binding(window, target):
    state = window.snapshot()
    check(state["hold"] is False and state["target"] == target.reference)
    return state["target"], state["binding"], state["until"]


def supervise(listener, worker_peer, connector, connector_peer, target, window, publish, decision):
    """Consume an already authorized window. The launcher supplies pinned peers.

    The separate reviewer must supply its own Review, never a boolean or an
    echo of the worker's packet. No browser ticket is returned to this caller.
    """
    with ExitStack() as stack:
        stack.enter_context(listener)
        stack.enter_context(connector)
        check(type(window) is Window)
        stack.callback(window.close)
        check(listener.family == socket.AF_UNIX and not listener.get_inheritable()
              and listener.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) == socket.SOCK_SEQPACKET
              and listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN))
        check(os.geteuid() > 0 and worker_peer[0] != connector_peer[0]
              and worker_peer[1] != connector_peer[1])
        verify_peer(connector, *connector_peer)
        life = stack.enter_context(_worker(listener, worker_peer))
        start = stack.enter_context(_worker(listener, worker_peer))
        admit(start, worker_peer, connector, connector_peer, window, publish)

        binding = _binding(window, target)
        while not select.select([life], [], [], 0.5)[0]:
            check(_binding(window, target) == binding)
        pin, _, flags, _ = life.recvmsg(64)
        check(not flags and re.fullmatch(b"[a-f0-9]{64}", pin))
        check(_binding(window, target) == binding)
        review = decision()
        check(type(review) is Review)
        encode(review)
        check((review.target, review.binding, review.until) == binding)
        check(secrets.compare_digest(pin, review.pin.encode("ascii")))
        check(_binding(window, target) == binding)
        check(not select.select([life, listener], [], [], 0)[0])
        check(life.send(b"review") == 6)
        handoff = stack.enter_context(_worker(listener, worker_peer))
        check(_binding(window, target) == binding and not select.select([life], [], [], 0)[0])
        held = window.finish(HeldProxy(handoff, worker_peer, target), review)
        check(held["hold"] is True and held["enabled"] is False)
        return held
