"""Linux-only owner relay protocol. No TCP, arbitrary destinations or fallback mail."""
import json
import os
import re
import socket
import struct
import time

INBOX = "/run/tcareer-owner-inbox/verify.sock"
NOTICES = "/run/tcareer-owner-notices/notify.sock"
SUBJECTS = ("New student registration", "New instructor registration", "New organisation registration")


def check(condition):
    if not condition:
        raise ValueError("Owner relay unavailable")


def peer(conn, uid):
    check(type(uid) is int and uid > 0 and uid != os.geteuid())
    info = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    pid, actual, _ = struct.unpack("3i", info)
    check(pid > 0 and actual == uid)


def send(conn, message):
    data = json.dumps(message, separators=(",", ":"), allow_nan=False).encode("ascii")
    check(len(data) <= 512)
    conn.sendall(data)
    conn.shutdown(socket.SHUT_WR)


def receive(conn, *, timeout=2):
    deadline = time.monotonic() + timeout
    data = bytearray()
    while len(data) <= 512:
        remaining = deadline - time.monotonic()
        check(remaining > 0)
        conn.settimeout(remaining)
        block = conn.recv(513 - len(data))
        if not block:
            value = json.loads(data.decode("ascii"))
            check(type(value) is list and all(type(v) in (str, int, bool) for v in value))
            return value
        data.extend(block)
    raise ValueError("Owner relay unavailable")


def exchange(path, uid, message):
    try:
        if uid is None:
            import pwd
            uid = pwd.getpwnam({INBOX: "tc_owner_inbox", NOTICES: "tc_owner_notices"}[path]).pw_uid
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
            conn.settimeout(1)
            conn.connect(path)
            peer(conn, uid)
            send(conn, message)
            reply = receive(conn, timeout=10)
            check(len(reply) == 1 and reply[0] is not False)
            return reply[0]
    except Exception:
        raise ValueError("Owner relay unavailable") from None


class InboxClient:
    def __init__(self, authority, uid):
        self.authority, self.uid = authority, uid

    def issue(self, pin, reference, started):
        binding = self.authority.reporting_binding(pin, browser=True)
        return exchange(INBOX, self.uid, ["issue", pin, binding, reference, started]) is True

    def confirm(self, pin, reference, code):
        binding = self.authority.reporting_binding(pin, browser=True)
        proof = exchange(INBOX, self.uid, ["confirm", pin, binding, reference, code])
        check(isinstance(proof, str) and re.fullmatch("[a-f0-9]{128}", proof))
        return bytes.fromhex(proof)


class NoticeClient:
    def __init__(self, approval, uid):
        self.approval, self.uid = approval, uid

    def __call__(self, recipient, subject):
        check(recipient == self.approval.gmail and subject in SUBJECTS)
        binding = self.approval.current()
        return exchange(NOTICES, self.uid, ["notice", self.approval.pin, binding, SUBJECTS.index(subject)]) is True
