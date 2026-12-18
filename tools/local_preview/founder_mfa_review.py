"""In-memory factor exercise for security review. No Django routes, real users or sign-in grants."""
from dataclasses import dataclass, field
import hashlib
import hmac
import io
import secrets
from threading import Lock

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.twofactor.totp import TOTP
import qrcode


def generator(secret):
    return TOTP(secret, 6, hashes.SHA1(), 30)


def digest(salt, code):
    return hashlib.scrypt(code.encode("ascii"), salt=salt, n=2**15, r=8, p=1,
                          maxmem=64*1024*1024, dklen=32)


def recovery_codes():
    backups, codes = {}, []
    for i in range(8):
        value = secrets.token_hex(16)
        salt = secrets.token_bytes(16)
        backups[str(i)] = (salt, digest(salt, value))
        codes.append(str(i) + "-" + value)
    return backups, codes


def consume_code(backups, code):
    """Consume one valid proof, never the entire set. Caller owns the lock."""
    if not isinstance(code, str) or len(code) != 34 or not code.isascii():
        return False
    index, _, value = code.partition("-")
    if index not in backups or len(value) != 32:
        return False
    salt, stored = backups[index]
    if not hmac.compare_digest(stored, digest(salt, value)):
        return False
    del backups[index]
    return True


@dataclass(repr=False)
class Candidate:
    identity: str
    issued: int
    sealed: bytes
    state: str = "pending"
    used_step: int = -1
    failures: int = 0
    blocked_until: int = 0
    recovery_until: int = 0
    backups: dict = field(default_factory=dict)
    events: list = field(default_factory=list)
    alerts: list = field(default_factory=list)
    lock: Lock = field(default_factory=Lock)

    @classmethod
    def enroll(cls, identity, wrapping_key, now):
        secret = secrets.token_bytes(20)
        nonce = secrets.token_bytes(12)
        bound = ("tc-mfa-v1:" + identity).encode()
        sealed = nonce + AESGCM(wrapping_key).encrypt(nonce, secret, bound)
        candidate = cls(identity, now, sealed)
        candidate.events.append((now, "enrollment_started"))
        qr = io.BytesIO()
        qrcode.make(generator(secret).get_provisioning_uri(identity, "T-Career")).save(qr, format="PNG")
        return candidate, qr.getvalue()

    def fail(self, now):
        self.events.append((now, "challenge_denied"))
        self.failures += 1
        if self.failures == 5:
            self.failures = 0
            self.blocked_until = now + 300
            self.alerts.append((now, "challenge_locked"))
        return False

    def check(self, key, code, now):
        with self.lock:
            if now < self.blocked_until or self.state not in ("pending", "active"):
                return False
            if self.state == "pending" and not 0 <= now - self.issued < 300:
                return self.fail(now)
            if len(code) != 6 or not code.isascii() or not code.isdigit():
                return self.fail(now)
            secret = AESGCM(key).decrypt(self.sealed[:12], self.sealed[12:],
                                         ("tc-mfa-v1:" + self.identity).encode())
            if now//30 <= self.used_step or not hmac.compare_digest(generator(secret).generate(now), code.encode()):
                return self.fail(now)
            if self.state == "pending":
                # A failed KDF must not leave a partially protected active device.
                backups, codes = recovery_codes()
                self.backups = backups
                self.used_step = now//30
                self.failures = 0
                self.state = "active"
                self.events.append((now, "enrolled"))
                self.alerts.append((now, "enrolled"))
                return codes
            self.failures = 0
            self.used_step = now//30
            self.events.append((now, "factor_verified"))
            return True

    def recover(self, code, now):
        # A code initiates a restricted replacement request. It is NOT a session.
        with self.lock:
            if now < self.blocked_until or self.state not in ("active", "recovery_pending"):
                return False
            if self.state == "recovery_pending" and now < self.recovery_until:
                return False
            if not consume_code(self.backups, code):
                return self.fail(now)
            # Expiry permits another recovery attempt, not a return to sign-in.
            self.recovery_until = now + 300
            self.state = "recovery_pending"
            self.events.append((now, "recovery_pending"))
            self.alerts.append((now, "recovery_pending"))
            return "recovery_pending"

    def revoke(self, now):
        with self.lock:
            self.state = "revoked"
            self.sealed = b""
            self.backups.clear()
            self.events.append((now, "revoked"))
            self.alerts.append((now, "revoked"))
