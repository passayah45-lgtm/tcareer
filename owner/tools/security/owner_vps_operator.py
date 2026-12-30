"""Attended, one-shot Linux operator. Not part of the application image."""
import json
import os
import re
import secrets
import stat
import sys
import time

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from owner_vps_confirmation import AUDIENCE, check, confirm, digest, opaque, validate_ticket

PINS = "/etc/tcareer-owner/installation.json"
CURRENT = "/run/tcareer-owner/current.json"
MACHINE = "/etc/machine-id"
CREDENTIAL = "/run/credentials/tcareer-owner-confirm.service/enrollment.key"


def protected_read(path):
    """Walk fixed paths without following links or opening writable directories."""
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
    directory = os.open("/", flags | os.O_DIRECTORY)
    try:
        parts = path.split("/")[1:]
        for component in parts[:-1]:
            child = os.open(component, flags | os.O_DIRECTORY, dir_fd=directory)
            os.close(directory)
            directory = child
            info = os.fstat(directory)
            check(info.st_uid == 0 and not info.st_mode & 0o022)
        fd = os.open(parts[-1], flags, dir_fd=directory)
        try:
            info = os.fstat(fd)
            check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == 0)
            check(not info.st_mode & (0o022 if path == MACHINE else 0o077))
            check(0 < info.st_size <= 2048)
            raw = os.read(fd, 2049)
            check(len(raw) == info.st_size)
            return raw
        finally:
            os.close(fd)
    finally:
        os.close(directory)


def document(raw):
    def unique(pairs):
        obj = dict(pairs)
        check(len(obj) == len(pairs))
        return obj

    check(0 < len(raw) <= 2048)
    value = json.loads(raw.decode("ascii"), object_pairs_hook=unique)
    check(type(value) is dict)
    return value


def approved(read, ticket, reference):
    pins = document(read(PINS))
    check(set(pins) == {"host", "policy", "public_key", "release", "expires"})
    check(all(opaque(pins[k]) for k in ("host", "policy", "public_key")))
    check(isinstance(pins["release"], str) and re.fullmatch("[0-9a-f]{40}", pins["release"]))
    machine = read(MACHINE).decode("ascii").removesuffix("\n")
    check(re.fullmatch("[0-9a-f]{32}", machine) and int(machine, 16) != 0)
    check(pins["host"] == digest(AUDIENCE, "operator-host", machine))
    # A separate release monitor must produce this short-lived state, never the web app.
    current = document(read(CURRENT))
    check(set(current) == {"release", "policy", "hold", "checked"})
    check(current["hold"] is False and current["release"] == pins["release"]
          and current["policy"] == pins["policy"])
    now = int(time.time())
    check(type(pins["expires"]) is int and now < pins["expires"])
    check(type(current["checked"]) is int and 0 <= now - current["checked"] < 30)
    validate_ticket(ticket, pins["policy"], reference)
    return pins


def attended(raw, reference, approve, read):
    ticket = document(raw)
    pins = approved(read, ticket, reference)
    check(approve(pins["release"], reference) is True)
    check(approved(read, ticket, reference) == pins)
    key = Ed25519PrivateKey.from_private_bytes(read(CREDENTIAL))
    signature = confirm(ticket, expected_policy=pins["policy"],
                        expected_key=bytes.fromhex(pins["public_key"]),
                        operator_challenge=reference, signing_key=key)
    check(approved(read, ticket, reference) == pins)
    return signature


def main():
    check(sys.platform == "linux" and os.getuid() == os.geteuid() == 0 and len(sys.argv) == 1)
    import resource
    import termios

    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    check(all(os.isatty(fd) for fd in (0, 1, 2)))
    check(os.ttyname(0) == os.ttyname(1) == os.ttyname(2))
    check(os.tcgetpgrp(0) == os.getpgrp())

    def ask(prompt):
        print(prompt, flush=True)
        line = sys.stdin.buffer.readline(2050)
        check(line.endswith(b"\n") and len(line) <= 2049)
        return line[:-1]

    def approve(release, reference):
        print("T-Career | ENROLL reporting only | No Gmail activation")
        print("Release:", release, "\nReference:", reference)
        decision = "ENROLL " + secrets.token_hex(3)
        termios.tcflush(0, termios.TCIFLUSH)
        return ask("Compare the entire reference. If it matches, type " + decision) == decision.encode()

    raw = ask("Enrollment ticket JSON only:")
    reference = ask("Full reference from the protected enrollment page:").decode("ascii")
    signature = attended(raw, reference, approve, protected_read)
    print("Private enrollment page only. Never share or log this response:", signature)


if __name__ == "__main__":
    try:
        main()
    except (Exception, KeyboardInterrupt):
        sys.exit("HOLD: owner confirmation unavailable.")
