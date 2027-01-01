"""Local Linux prototype. One connected Unix socket per held handoff, never an HTTP endpoint."""
import json
import os
import re
import secrets
import socket
import struct

TAG = "tcareer-held-pair-v1"
LIMIT = 24576


def check(ok):
    if not ok:
        raise PermissionError("Private handoff refused")


def verify_peer(conn, uid, pid):
    check(conn.family == socket.AF_UNIX and conn.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE)
          == socket.SOCK_SEQPACKET and not conn.get_inheritable())
    check(type(uid) is int and type(pid) is int and uid > 0 and pid > 1
          and os.geteuid() not in (0, uid) and pid != os.getpid())
    ident = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    actual_pid, actual_uid, _ = struct.unpack("3i", ident)
    check((actual_pid, actual_uid) == (pid, uid))
    conn.settimeout(3)


def encode(review):
    values = [review.target, review.binding, review.until, review.pin]
    check(type(review.until) is int and review.until > 0)
    check(all(type(x) is str and re.fullmatch("[0-9a-f]{64}", x)
              for x in (review.target, review.binding, review.pin)))
    return [TAG, *values]


def send(conn, message):
    data = json.dumps(message, separators=(",", ":"), allow_nan=False).encode("ascii")
    check(0 < len(data) <= LIMIT and conn.send(data) == len(data))
    conn.shutdown(socket.SHUT_WR)


def receive(conn):
    data, _, flags, _ = conn.recvmsg(LIMIT)
    check(data and not flags and not conn.recv(1))
    message = json.loads(data.decode("ascii"))
    check(type(message) is list)
    return message


def public_pair(pair):
    check(type(pair) is list and len(pair) == 2 and pair[0] != pair[1])
    check(all(type(key) is str and len(key) % 2 == 0 and re.fullmatch("[0-9a-f]{2,8192}", key)
              for key in pair))
    return pair


def serve_once(conn, supervisor, worker, make_review):
    """Called after the trusted launcher has pinned both peer identities out of band."""
    try:
        with conn:
            verify_peer(conn, *supervisor)
            message = receive(conn)
            check(len(message) == 5 and message[0] == TAG)
            review = make_review(*message[1:])
            check(encode(review) == message)
            held = worker.collect(review)
            check(held["enabled"] is False and held["hold"] is True and held["pin"] == review.pin)
            # Only public registrations leave the worker, not the generated service
            # secret, browser ticket, Gmail address, or other policy inputs.
            send(conn, [*message, public_pair(held["policy"]["credentials"])])
    except BaseException:
        # collect() already consumed the page on success. Only the supervisor
        # can retire the window after its last monitor read.
        worker.close()
        raise


class HeldProxy:
    """For Window.finish only. Its supervisor validates the policy and rebuilds the held document."""
    def __init__(self, conn, worker, target):
        self.conn = conn
        self.worker = worker
        self.target = target

    def collect(self, review):
        with self.conn as conn:
            verify_peer(conn, *self.worker)
            check(self.target.reference == review.target)
            sent = encode(review)
            send(conn, sent)
            reply = receive(conn)
            check(len(reply) == 6 and reply[:5] == sent and type(reply[3]) is int)
            policy = dict(self.target.fields(), credentials=public_pair(reply[5]))
            return dict(release=self.target.release, policy=policy, pin=review.pin,
                        secret_key=secrets.token_hex(32), enabled=False, hold=True)

    def close(self):
        self.conn.close()
