"""Candidate private stream endpoint. No shell, caller-selected address, DNS or TLS termination."""
import grp
import os
from pathlib import Path
import pwd
import selectors
import socket
import stat
import struct
import sys
import time

DIRECTORY = Path("/run/tcareer-private-center")
ENDPOINT = DIRECTORY / "https.sock"


def checked_link():
    user = pwd.getpwnam("tc_owner_connector").pw_uid
    group = grp.getgrnam("tc_owner_connector").gr_gid
    gateway = pwd.getpwnam("tc_owner_gateway").pw_uid
    if (not sys.flags.isolated or len(sys.argv) != 1 or not user or not group or not gateway
            or user == gateway or os.getuid() != user or os.geteuid() != user
            or os.getgid() != group or os.getegid() != group or set(os.getgroups()) - {group}
            or os.isatty(0) or os.isatty(1)):
        raise PermissionError

    def identity():
        result = []
        for path, kind, mode in ((DIRECTORY, stat.S_ISDIR, 0o710), (ENDPOINT, stat.S_ISSOCK, 0o660)):
            info = path.lstat()
            if (not kind(info.st_mode) or stat.S_IMODE(info.st_mode) != mode
                    or info.st_uid != gateway or info.st_gid != group):
                raise PermissionError
            result.append((info.st_dev, info.st_ino))
        return result

    before = identity()
    stream = socket.socket(socket.AF_UNIX)
    try:
        stream.settimeout(3)
        stream.connect(str(ENDPOINT))
        peer = stream.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        if struct.unpack("3i", peer)[1] != gateway or identity() != before:
            raise PermissionError
        return stream
    except BaseException:
        stream.close()
        raise


def relay(stream):
    # Backpressure is per direction; never buffer more than one block per side.
    remote = stream.fileno()
    targets = {0: remote, remote: 1}
    pending = {}
    end = time.monotonic() + 300
    for fd in (0, 1, remote):
        os.set_blocking(fd, False)
    while targets or pending:
        watches = {}
        for src in targets:
            if src not in pending:
                watches[src] = selectors.EVENT_READ
        for src in pending:
            dst = targets[src]
            watches[dst] = watches.get(dst, 0) | selectors.EVENT_WRITE
        with selectors.DefaultSelector() as selector:
            for fd, event in watches.items():
                selector.register(fd, event)
            # A zero timeout still reports ready descriptors on a busy stream.
            remaining = end - time.monotonic()
            if remaining <= 0:
                raise TimeoutError
            ready = {key.fd: mask for key, mask in selector.select(min(45, remaining))}
        if not ready or time.monotonic() >= end:
            raise TimeoutError
        for src, dst in list(targets.items()):
            try:
                if src in pending and ready.get(dst, 0) & selectors.EVENT_WRITE:
                    written = os.write(dst, pending[src])
                    pending[src] = pending[src][written:]
                    if not pending[src]:
                        del pending[src]
                elif src not in pending and ready.get(src, 0) & selectors.EVENT_READ:
                    data = os.read(src, 32768)
                    if data:
                        pending[src] = data
                    elif src == remote:
                        return
                    else:
                        stream.shutdown(socket.SHUT_WR)
                        del targets[src]
            except BlockingIOError:
                continue


if __name__ == "__main__":
    try:
        with checked_link() as link:
            relay(link)
    except (KeyError, OSError, ValueError):
        sys.exit(77)
