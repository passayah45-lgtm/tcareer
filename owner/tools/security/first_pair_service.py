"""One supervised, socket-activated first-pair session. No issuer, DB or mail."""
import os
from pathlib import Path
import re
import select
import socket
import stat
import struct
import sys
import time

if __name__ == "__main__":
    if not (sys.platform == "linux" and sys.flags.isolated and sys.dont_write_bytecode
            and os.getuid() == os.geteuid() != 0 and os.getgid() == os.getegid() != 0):
        sys.exit(1)
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from apps.owner_reporting import runtime
from apps.owner_reporting.first_use import Target
from apps.owner_reporting.held_handoff import Review
from first_use_admission import start_worker
from first_use_channel import check, serve_once, verify_peer

LISTENER = "/run/tcareer-owner-first-pair.sock"
CONTROL = "/run/tcareer-owner-pair-control/supervisor.sock"
INPUT = "/run/tcareer-owner-pair-input"
ASSETS = "/opt/tcareer-owner/first-pair/assets"


def profile(document):
    fields = document.copy()
    pid = fields.pop("supervisor_pid")
    check(type(pid) is int and pid > 1 and pid != os.getpid())
    for name in ("deployment_key", "receipt_key"):
        check(re.fullmatch("[0-9a-f]{64}", fields[name]))
        fields[name] = bytes.fromhex(fields[name])
    target = Target(**fields)
    check(all(type(v) is int and v > 0 for v in (target.owner_id, target.repository_id, target.valid_until)))
    check(target.valid_until > time.time() and target.deployment_key != target.receipt_key)
    check(target.installation != target.epoch and all(re.fullmatch("[0-9a-f]{64}", value)
          for value in (target.installation, target.epoch)))
    check(re.fullmatch(r"[a-z0-9]{6,30}@gmail\.com", target.gmail))
    check(re.fullmatch("[0-9a-f]{40}", target.release) and re.fullmatch("[a-zA-Z0-9_-]{20}", target.client_id))
    return target, pid


def listener_check(listener, group):
    check(listener.family == socket.AF_UNIX and listener.getsockname() == LISTENER)
    check(listener.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) == socket.SOCK_STREAM
          and listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) == 1)
    meta = os.lstat(LISTENER)
    check(stat.S_ISSOCK(meta.st_mode) and meta.st_uid == 0 and meta.st_gid == group
          and stat.S_IMODE(meta.st_mode) == 0o660 and meta.st_nlink == 1)


def control(peer):
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    try:
        sock.settimeout(3)
        sock.connect(CONTROL)
        verify_peer(sock, *peer)
        return sock
    except BaseException:
        sock.close()
        raise


def request(conn, gateway_uid, worker, live):
    pid, uid, _ = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    check(conn.family == socket.AF_UNIX and pid > 1 and uid == gateway_uid != os.geteuid() and uid > 0)
    from gunicorn.config import Config
    from gunicorn.http import RequestParser, wsgi

    conn.settimeout(3)
    cfg = Config()
    cfg.set("limit_request_line", 2048)
    cfg.set("limit_request_fields", 16)
    cfg.set("limit_request_field_size", 4096)
    req = next(RequestParser(cfg, conn, ""))
    names = [key for key, _ in req.headers]
    check(len(names) == len(set(names)) and set(names) <= {
        "HOST", "CONNECTION", "X-FORWARDED-PROTO", "CONTENT-TYPE", "CONTENT-LENGTH",
        "ORIGIN", "X-CSRFTOKEN", "COOKIE"})
    check(req.method in ("GET", "POST") and req.uri == req.path
          and req.path.startswith("/owner/first-pair") and "%" not in req.path)
    response, env = wsgi.create(req, conn, "", LISTENER, cfg)
    response.force_close()
    live()
    body = worker(env, response.start_response)
    live()
    for chunk in body:
        response.write(chunk)
    response.close()


def run(listener, gateway_uid, supervisor_uid):
    original = runtime.read_snapshot(INPUT)
    target, pid = profile(original)
    peer = (supervisor_uid, pid)
    check(len({gateway_uid, supervisor_uid, os.geteuid(), 0}) == 4)
    deadline = time.monotonic() + 600
    revoked = False

    def revoke():
        nonlocal revoked
        revoked = True

    with control(peer) as lifeline:
        def live():
            check(time.monotonic() < deadline and not select.select([lifeline], [], [], 0)[0])
            check(runtime.read_snapshot(INPUT) == original)

        live()
        worker = start_worker(control(peer), peer, target, ASSETS, revoke)
        try:
            while not revoked:
                live()
                if worker.awaiting_review():
                    # Only the pinned supervisor receives the commitment. It must
                    # independently approve the exact review on a separate socket.
                    lifeline.sendall(worker.pending_pin().encode("ascii"))
                    while not select.select([lifeline], [], [], 0.5)[0]:
                        live()
                        check(worker.awaiting_review())
                    check(lifeline.recv(32) == b"review")
                    live()
                    with control(peer) as handoff:
                        serve_once(handoff, peer, worker, Review)
                    return
                if listener in select.select([listener, lifeline], [], [], 0.5)[0]:
                    with listener.accept()[0] as conn:
                        request(conn, gateway_uid, worker, live)
        finally:
            worker.close()


def main():
    import pwd
    worker = pwd.getpwnam("tc_owner_pair")
    gateway = pwd.getpwnam("tc_owner_gateway")
    supervisor = pwd.getpwnam("tc_owner_supervisor")
    check(os.geteuid() == worker.pw_uid and os.getegid() == worker.pw_gid
          and set(os.getgroups()) <= {worker.pw_gid})
    check(os.environ.pop("LISTEN_PID", "") == str(os.getpid()) and os.environ.pop("LISTEN_FDS", "") == "1")
    with socket.socket(fileno=3) as listener:
        listener.set_inheritable(False)
        listener_check(listener, gateway.pw_gid)
        run(listener, gateway.pw_uid, supervisor.pw_uid)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit(1)
