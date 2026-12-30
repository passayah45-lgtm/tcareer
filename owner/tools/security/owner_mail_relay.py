"""Separate, single-seat issuer core. No HTTP handlers, SMTP defaults or application imports."""
from collections import deque
from hashlib import sha256
import json
import re
import secrets
from threading import Lock
import time

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

AUDIENCE = "tcareer:installation-reporting:v1"
SUBJECTS = {"New student registration", "New instructor registration", "New organisation registration"}


def check(ok):
    if not ok:
        raise ValueError("Relay unavailable")


class InboxVerifier:
    """One outstanding proof, at most three issues per fifteen minutes per process."""

    @classmethod
    def from_credential(cls, raw, *, pin, destination, public_key, ready, deliver):
        # Only the isolated issuer receives this service credential.
        check(type(raw) is bytes and len(raw) == 96 and raw[:32].hex() == pin)
        check(raw[32:64] == sha256(destination.encode("ascii")).digest())
        return cls(pin=pin, destination=destination, key=Ed25519PrivateKey.from_private_bytes(raw[64:]),
                   public_key=public_key, ready=ready, deliver=deliver)

    def __init__(self, *, pin, destination, key, public_key, ready, deliver):
        check(re.fullmatch("[0-9a-f]{64}", pin) and re.fullmatch(r"[a-z0-9]{6,30}@gmail\.com", destination))
        check(isinstance(key, Ed25519PrivateKey) and key.public_key().public_bytes_raw() == public_key)
        self.pin, self.destination, self.key = pin, destination, key
        self.ready, self.deliver = ready, deliver
        self.pending = None
        self.sent = deque()
        self.lock = Lock()

    def issue(self, pin, reference, started):
        with self.lock:
            now = time.monotonic()
            remaining = started + 120 - time.time()
            check(self.pin == pin and self.ready(pin) is True and re.fullmatch("[0-9a-f]{64}", reference))
            check(type(started) is int and 0 < remaining <= 120)
            while self.sent and self.sent[0][0] <= now - 900:
                self.sent.popleft()
            check(len(self.sent) < 3 and all(ref != reference and now - at >= 60 for at, ref in self.sent))
            self.sent.append((now, reference))
            self.pending = None
            code = secrets.token_hex(8)
            body = ("Confirm T-Career registration alerts only. This cannot sign you in.\n"
                    f"Reference: {reference}\nCode: {code}\n"
                    "Expires within two minutes. Ignore this if you did not request it.")
            check(self.deliver(self.destination, "Confirm registration inbox", body) is True)
            check(self.ready(pin) is True and time.monotonic() < now + remaining)
            self.pending = (reference, sha256(code.encode()).digest(), now + remaining)
            return True

    def confirm(self, pin, reference, code):
        with self.lock:
            check(pin == self.pin and self.pending and self.pending[0] == reference)
            _, expected, deadline = self.pending
            self.pending = None
            check(time.monotonic() < deadline and self.ready(pin) is True)
            check(isinstance(code, str) and re.fullmatch("[a-f0-9]{16}", code)
                  and secrets.compare_digest(expected, sha256(code.encode()).digest()))
            message = json.dumps([AUDIENCE, "registration-only", reference], separators=(",", ":"))
            return self.key.sign(sha256(message.encode()).digest())


class RegistrationDelivery:
    """No signing authority. Accept only approved notice subjects for the pinned destination."""

    def __init__(self, *, pin, destination, ready, deliver):
        check(re.fullmatch("[0-9a-f]{64}", pin) and re.fullmatch(r"[a-z0-9]{6,30}@gmail\.com", destination))
        self.pin, self.destination = pin, destination
        self.ready, self.deliver = ready, deliver

    def __call__(self, recipient, subject):
        check(recipient == self.destination and subject in SUBJECTS and self.ready(self.pin) is True)
        return self.deliver(self.destination, subject, "A new registration was recorded on T-Career.") is True
