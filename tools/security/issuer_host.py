"""Socket-activated Linux host for enrollment receipts, never an authentication endpoint.

Run as a dedicated non-root user. The service manager supplies one accepted stream
on stdin, sealed credentials and a private state directory. A separate verifier
broker returns independently signed, challenge-bound observations. No defaults,
network fallback, environment secrets, ledger initialization or trust-on-first-use.
"""
import hashlib
import json
import os
from pathlib import Path
import socket
import stat
import struct
import sys
import time

from cryptography.hazmat.primitives import serialization

from enrollment_issuer import FACTORS, Issuer, require


BROKER = "/run/tcareer-evidence/verify.sock"
LEDGER = Path("/var/lib/tcareer-enrollment/control.sqlite3")


def credential(path, uid):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                and info.st_uid in (0, uid) and not info.st_mode & 0o077
                and 0 < info.st_size <= 32768)
        data = stream.read(32769)
        require(len(data) == info.st_size)
        return data


def private_ledger(path, uid):
    require(path.is_absolute() and path.resolve(strict=True) == path)
    for target, directory in ((path.parent, True), (path, False)):
        info = target.stat()
        require(info.st_uid == uid and not info.st_mode & 0o077)
        if directory:
            require(stat.S_ISDIR(info.st_mode))
        else:
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
    return path


def load_issuer(directory, ledger, uid):
    require(uid > 0 and directory.is_absolute() and directory.resolve(strict=True) == directory)
    policy = json.loads(credential(directory / "scope.json", uid))
    require(set(policy) == {"owner", "issuer", "binding", "origin", "web_uid", "broker_uid",
                            "signer_sha256", "observer_keys", "running", "fallback"})
    peers = (policy["web_uid"], policy["broker_uid"], uid)
    require(all(type(v) is int and v > 0 for v in peers) and len(set(peers)) == 3)
    require(set(policy["observer_keys"]) == set(FACTORS))
    observers = {name: serialization.load_pem_public_key(value.encode("ascii"))
                 for name, value in policy["observer_keys"].items()}
    key = serialization.load_pem_private_key(credential(directory / "issuer.pem", uid), password=None)
    public = key.public_key().public_bytes(serialization.Encoding.DER,
                                           serialization.PublicFormat.SubjectPublicKeyInfo)
    require(hashlib.sha256(public).hexdigest() == policy["signer_sha256"])
    issuer = Issuer(owner=policy["owner"], binding=policy["binding"], origin=policy["origin"],
                    issuer=policy["issuer"], signing_key=key, observers=observers,
                    ledger=private_ledger(ledger, uid), running=policy["running"], fallback=policy["fallback"])
    return issuer, policy["web_uid"], policy["broker_uid"]


def observations(context, broker_uid):
    deadline = time.monotonic() + 1.5
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(1.5)
        client.connect(BROKER)
        _, uid, _ = struct.unpack("3i", client.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        require(uid == broker_uid and uid > 0)
        client.sendall(json.dumps(context, separators=(",", ":")).encode() + b"\n")
        reply = bytearray()
        while not reply.endswith(b"\n"):
            remaining = deadline - time.monotonic()
            require(remaining > 0 and len(reply) < 32768)
            client.settimeout(remaining)
            piece = client.recv(min(4096, 32768 - len(reply)))
            require(piece)
            reply.extend(piece)
        require(reply.count(b"\n") == 1)
        proofs = json.loads(reply)
        expected = {"vps"} if context.get("action") == "check_enforced_rollback" else set(FACTORS)
        require(isinstance(proofs, dict) and set(proofs) == expected
                and all(isinstance(v, str) for v in proofs.values()))
        return proofs


def main():
    try:
        os.umask(0o077)
        with socket.socket(fileno=os.dup(0)) as connection:
            require(connection.family == socket.AF_UNIX and connection.type == socket.SOCK_STREAM)
            issuer, web, broker = load_issuer(Path(os.environ["CREDENTIALS_DIRECTORY"]), LEDGER, os.geteuid())
            require(issuer.serve_connection(connection, web_uid=web,
                                            observe=lambda context: observations(context, broker)))
    except Exception:
        # The supervisor may record failure, never key data, assertions or request bodies.
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
