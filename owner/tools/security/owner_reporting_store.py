"""Attended preparation library only. No command, activation switch or mail transport."""
from dataclasses import asdict
import json
from hashlib import sha256
import re
import secrets

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from owner_github_store import check, seal_payload, RUNTIME, ISSUER, INBOX_POLICY, NOTICES, VERIFY_SMTP, NOTICE_SMTP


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


def prepare_inbox_policy(directory, *, policy, expected_pin, release):
    """Separate from web credentials. This preparation alone cannot enable mail."""
    from apps.owner_reporting.proofs import Policy
    check(type(policy) is Policy)
    policy.validate()
    check(policy.pin == expected_pin and re.fullmatch("[0-9a-f]{40}", release))
    raw = json.dumps(dict(enabled=False, hold=True, release=release, pin=policy.pin,
                          gmail=policy.gmail, public_key=policy.receipt_key.hex(),
                          until=policy.valid_until), separators=(",", ":")).encode("ascii")
    seal_payload(directory, INBOX_POLICY, raw, policy.pin.encode("ascii"))


def prepare_notices(directory, *, approval, expected_binding):
    from apps.owner_reporting.delivery import DeliveryApproval
    check(type(approval) is DeliveryApproval and approval.binding == expected_binding)
    approval.validate()
    raw = json.dumps(dict(approval=asdict(approval), enabled=False), separators=(",", ":")).encode("ascii")
    seal_payload(directory, NOTICES, raw, approval.decision.encode("ascii"))


def prepare_sender(directory, *, policy, expected_binding, sender, first, repeat, approval=None):
    """Prepare one service credential, never an approval, socket or mail handoff."""
    from apps.owner_reporting.delivery import DeliveryApproval
    from apps.owner_reporting.proofs import Policy
    from owner_gmail import GmailTransport

    check(type(policy) is Policy)
    policy.validate()
    if approval is None:
        name, purpose, binding = VERIFY_SMTP, "verification", policy.pin
    else:
        check(type(approval) is DeliveryApproval)
        approval.validate()
        check(approval.pin == policy.pin and approval.gmail == policy.gmail
              and approval.policy_until == policy.valid_until)
        name, purpose, binding = NOTICE_SMTP, "notice", approval.binding
    check(binding == expected_binding)
    check(type(first) is bytes and type(repeat) is bytes and secrets.compare_digest(first, repeat)
          and re.fullmatch(rb"[!-~]{16,128}", first))
    check(type(sender) is str and sender.isascii())
    payload = b"\n".join((purpose.encode(), binding.encode(), sender.encode(), first))
    # Use the receiver's parsing and sender/recipient separation checks before sealing.
    GmailTransport(destination=policy.gmail, binding=binding, purpose=purpose,
                   credential=payload, current=lambda: None)
    seal_payload(directory, name, payload, first)
