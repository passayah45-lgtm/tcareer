"""Owner enrollment receipt issuer. Run outside Django under a separate security principal.

The issuer has no Django access, sends no email and cannot authorize access.
Its pinned verifier keys, evidence and monotonic ledger must NOT come from the
web process, browser, application backups or the person requesting enrollment.
"""
import hashlib
import json
import re
import socket
import sqlite3
import struct
import time
from contextlib import closing

import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey


AUDIENCE = "tcareer:held-enrollment:v1"
FACTORS = ("dns", "github", "vps", "contact", "mfa")
ACTIONS = ("begin", "register", "prove", "totp", "confirm_codes", "recheck", "verify_recovery")
# Provision once under separately authorized custody. Never create or reset on startup.
SCHEMA = """CREATE TABLE custody (
    owner TEXT PRIMARY KEY, binding TEXT NOT NULL, next_version INTEGER NOT NULL,
    suspended INTEGER NOT NULL CHECK(suspended IN (0,1))
);
CREATE TABLE issued (
    owner TEXT NOT NULL, version INTEGER NOT NULL, challenge_hash TEXT NOT NULL UNIQUE,
    action TEXT NOT NULL, issued_at INTEGER NOT NULL, PRIMARY KEY(owner,version)
);"""


def require(ok):
    if not ok:
        raise ValueError("Receipt denied")


def check_release(evidence, *, running, fallback, enforced):
    """Check an already authenticated release observation. This never authorizes a switch."""
    require(isinstance(evidence, dict) and type(enforced) is bool
            and evidence.get("enforced") is enforced and running != fallback)
    for name, expected in (("running", running), ("fallback", fallback)):
        image = evidence.get(name)
        require(isinstance(image, dict) and isinstance(expected, str)
                and re.fullmatch(r"sha256:[0-9a-f]{64}", expected)
                and image.get("digest") == expected)
        # Require the same guarded behavior in the fallback, not just a healthy URL.
        require(all(image.get(check) is True for check in (
            "hold_preserved", "reset_denied", "stale_sessions_denied", "spent_codes_denied",
            "recovery_verified", "audit_verified", "worker_guard_verified")))
        if enforced:
            require(all(image.get(check) is True for check in (
                "second_factor_enforced", "password_only_denied", "backup_sign_in_verified")))
    require(evidence.get("switch_rehearsed") is True)


class Issuer:
    def __init__(self, *, owner, binding, origin, issuer, signing_key, observers, ledger,
                 running, fallback):
        require(owner and binding and issuer and origin in ("https://tcareerjobs.com", "https://www.tcareerjobs.com"))
        require(isinstance(signing_key, RSAPrivateKey) and signing_key.key_size >= 3072)
        require(set(observers) == set(FACTORS)
                and all(isinstance(k, Ed25519PublicKey) for k in observers.values())
                and len({k.public_bytes_raw() for k in observers.values()}) == len(FACTORS))
        require(ledger.is_absolute() and ledger.resolve() == ledger and ledger.is_file())
        self.scope = dict(sub=owner, binding=binding, origin=origin)
        self.running, self.fallback = running, fallback
        self.name, self.signer = issuer, signing_key
        self.observers = dict(observers)
        self.db = ledger.as_uri() + "?mode=rw"

    def validate_context(self, context):
        require(set(context) == {"sub", "sid", "binding", "origin", "nonce", "version", "action"})
        require(all(context[k] == v for k, v in self.scope.items()))
        require(type(context["version"]) is int and 0 <= context["version"] < 2**63-1
                and context["action"] in ACTIONS and isinstance(context["sid"], str)
                and 16 <= len(context["sid"]) <= 128 and isinstance(context["nonce"], str)
                and re.fullmatch(r"[A-Za-z0-9_-]{43}", context["nonce"]))

    def issue(self, context, observations):
        self.validate_context(context)
        require(set(observations) == set(FACTORS))
        now = int(time.time())
        earliest = now
        expires = now + 90
        for name, key in self.observers.items():
            # Each observer must vouch for this specific challenge and operation.
            claims = jwt.decode(observations[name], key, algorithms=["EdDSA"], issuer=name,
                                audience=AUDIENCE + ":evidence",
                                options={"strict_aud": True, "require": ["iat", "exp", "auth_time"]})
            require(claims.get("verified") is True and type(claims.get("version")) is int
                    and all(claims.get(k) == v for k, v in context.items()))
            auth, issued, end = (claims[k] for k in ("auth_time", "iat", "exp"))
            require(all(type(x) is int for x in (auth, issued, end))
                    and now-300 <= auth <= issued <= now < end <= issued+120)
            if name == "mfa":
                require(claims.get("user_verified") is True and claims.get("phishing_resistant") is True)
            if name == "contact":
                require(claims.get("recovery_bound") is True and claims.get("disputed") is False)
            if name == "vps":
                # Only the pinned observer can attest the live deployment and off-host watermark.
                # This service is staging-only. An active or unknown policy cannot re-enroll.
                mark = claims.get("external_next_version")
                require(type(mark) is int and mark == context["version"])
                check_release(claims.get("release"), running=self.running,
                              fallback=self.fallback, enforced=False)
            earliest, expires = min(earliest, auth), min(expires, end)
        owner, binding = self.scope["sub"], self.scope["binding"]
        fingerprint = hashlib.sha256(context["nonce"].encode()).hexdigest()
        with closing(sqlite3.connect(self.db, uri=True, timeout=1)) as db, db:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            # A restored counter without its spent challenges is not a valid checkpoint.
            count, first, last = db.execute(
                "SELECT count(*),min(version),max(version) FROM issued WHERE owner=?", (owner,)
            ).fetchone()
            require(count == context["version"] and (not count or (first == 0 and last == count - 1)))
            require(db.execute(
                "UPDATE custody SET next_version=next_version+1 "
                "WHERE owner=? AND binding=? AND next_version=? AND suspended=0",
                (owner, binding, context["version"])).rowcount == 1)
            db.execute("INSERT INTO issued VALUES (?,?,?,?,?)",
                       (owner, context["version"], fingerprint, context["action"], now))
            require(int(time.time()) < expires)
            ticket = jwt.encode(dict(context, iss=self.name, aud=AUDIENCE, auth_time=earliest,
                                     iat=now, exp=expires, amr=list(FACTORS)), self.signer, algorithm="RS256")
        # A lost reply freezes the version gap. Never reissue or follow a restored DB backwards.
        return ticket

    def serve_connection(self, connection, *, web_uid, observe):
        """One connection from a supervised, access-controlled Linux Unix socket."""
        with connection:
            try:
                require(connection.family == socket.AF_UNIX)
                _, uid, _ = struct.unpack("3i", connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
                require(uid == web_uid and web_uid > 0)
                connection.settimeout(2)
                with connection.makefile("rb") as stream:
                    data = stream.readline(4097)
                require(len(data) <= 4096 and data.endswith(b"\n"))
                context = json.loads(data)
                self.validate_context(context)
                ticket = self.issue(context, observe(context.copy()))
                connection.sendall(ticket.encode("ascii") + b"\n")
                return True
            except Exception:
                # A closed socket is a denial. Never log claim material or raw exception data.
                return False
