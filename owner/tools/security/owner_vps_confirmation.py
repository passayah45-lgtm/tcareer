"""Attended enrollment confirmation. Operator side only, never imported by the web app."""
from hashlib import sha256
import json
import re
import time

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


AUDIENCE = "tcareer:installation-reporting:v1"


def digest(*parts):
    data = json.dumps(parts, separators=(",", ":"), sort_keys=True, allow_nan=False)
    return sha256(data.encode()).hexdigest()


def check(ok):
    if not ok:
        raise ValueError("Deployment confirmation refused")


def opaque(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) is not None


def validate_ticket(ticket, expected_policy, operator_challenge):
    check(opaque(expected_policy) and opaque(operator_challenge))
    check(type(ticket) is dict and set(ticket) == {
        "operation", "binding", "policy", "revision", "started", "nonce_hash", "verifier_hash"})
    check(ticket["operation"] == "enroll" and ticket["policy"] == expected_policy)
    check(type(ticket["revision"]) is int and ticket["revision"] == 0)
    check(type(ticket["started"]) is int and 0 <= int(time.time()) - ticket["started"] < 120)
    check(all(opaque(ticket[k]) for k in ("binding", "nonce_hash", "verifier_hash")))
    challenge = digest(AUDIENCE, ticket)
    check(challenge == operator_challenge)
    return challenge


def confirm(ticket, *, expected_policy, expected_key, operator_challenge, signing_key):
    """Check the attended reference and operator-side pins again at signing time."""
    challenge = validate_ticket(ticket, expected_policy, operator_challenge)
    check(isinstance(signing_key, Ed25519PrivateKey) and
          signing_key.public_key().public_bytes_raw() == expected_key)
    return signing_key.sign(bytes.fromhex(digest(AUDIENCE, "deployment", challenge))).hex()
