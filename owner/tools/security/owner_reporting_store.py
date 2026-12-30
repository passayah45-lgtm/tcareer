"""Attended preparation library only. No command, activation switch or mail transport."""
from dataclasses import asdict
import json
from hashlib import sha256
import re
import secrets

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from owner_github_store import check, seal_payload, RUNTIME, ISSUER, NOTICES


def prepare_runtime(directory, *, policy, expected_pin, release):
    policy.validate()
    check(policy.pin == expected_pin and re.fullmatch("[0-9a-f]{40}", release))
    check(re.fullmatch("[A-Za-z0-9_-]{20}", policy.client_id))
    public = dict(asdict(policy), credentials=[item.hex() for item in policy.credentials],
                  deployment_key=policy.deployment_key.hex(), receipt_key=policy.receipt_key.hex())
    secret = secrets.token_hex(32)
    # Prepared artifacts must fail runtime startup until a separate release decision.
    raw = json.dumps(dict(policy=public, release=release, secret_key=secret,
                          enabled=False, hold=True), separators=(",", ":")).encode("ascii")
    seal_payload(directory, RUNTIME, raw, secret.encode("ascii"))


def prepare_issuer(directory, *, policy, expected_pin, key):
    policy.validate()
    check(policy.pin == expected_pin and isinstance(key, Ed25519PrivateKey))
    check(key.public_key().public_bytes_raw() == policy.receipt_key)
    secret = key.private_bytes_raw()
    address = sha256(policy.gmail.encode("ascii")).digest()
    seal_payload(directory, ISSUER, bytes.fromhex(expected_pin) + address + secret, secret)


def prepare_notices(directory, *, approval, expected_binding):
    from apps.owner_reporting.delivery import DeliveryApproval
    check(type(approval) is DeliveryApproval and approval.binding == expected_binding)
    approval.validate()
    raw = json.dumps(dict(approval=asdict(approval), enabled=False), separators=(",", ":")).encode("ascii")
    seal_payload(directory, NOTICES, raw, approval.decision.encode("ascii"))
