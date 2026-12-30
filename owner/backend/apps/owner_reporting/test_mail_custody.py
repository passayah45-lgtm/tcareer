"""Synthetic sender preparation. No host credential store or external mail."""
from dataclasses import replace
import secrets
import time
from unittest.mock import patch

import pytest

from apps.owner_reporting.delivery import DeliveryApproval
from apps.owner_reporting.test_service import lab  # noqa: F401
import owner_github_store as storage
from owner_gmail import GmailTransport, read_smtp
import owner_reporting_store as prepare

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def sender(lab):
    policy = lab.policy
    start = time.time_ns() // 1000
    approval = DeliveryApproval.for_policy(policy, release="5"*40, decision=secrets.token_hex(32),
                                           since=start, until=start+300_000_000)
    secret = secrets.token_hex(8).encode()
    return dict(directory=None, policy=policy, expected_binding=approval.binding, approval=approval,
                sender="syntheticsender@gmail.com", first=secret, repeat=secret)


@pytest.mark.parametrize("notice", [False, True])
def test_sender_binding_and_reader(sender, notice):
    if not notice:
        sender.update(approval=None, expected_binding=sender["policy"].pin)
    name = storage.NOTICE_SMTP if notice else storage.VERIFY_SMTP
    purpose = "notice" if notice else "verification"
    unit = "notices" if notice else "inbox"
    with patch.object(prepare, "seal_payload") as seal, patch("owner_gmail.smtplib.SMTP") as smtp:
        prepare.prepare_sender(**sender)
        smtp.assert_not_called()
        seal.assert_called_once()
        _, actual, payload, secret = seal.call_args.args
        assert actual == name and secret == sender["first"]
    with patch("apps.owner_reporting.github_storage._read", return_value=payload) as read:
        raw = read_smtp(purpose)
        read.assert_called_once_with(name, 65, 512, location=f"/run/credentials/tcareer-owner-{unit}.service")
    options = dict(destination=sender["policy"].gmail, binding=sender["expected_binding"],
                   credential=raw, current=lambda: None)
    assert GmailTransport(purpose=purpose, **options).sender == sender["sender"]
    with pytest.raises(ValueError):
        GmailTransport(purpose="verification" if notice else "notice", **options)
    # The ciphertext check must cover the entire secret even for a 16-byte mail credential.
    with patch.object(storage, "transform", return_value=b"bad:" + secret) as transform:
        with pytest.raises(ValueError):
            storage.seal_payload(None, name, raw, secret)
        transform.assert_called_once_with("encrypt", raw, name=name)
        for wrong in (storage.NAME, storage.RUNTIME, storage.ISSUER, storage.NOTICES,
                      storage.VERIFY_SMTP if notice else storage.NOTICE_SMTP):
            with pytest.raises(ValueError):
                storage.seal_payload(None, wrong, raw, secret)
        assert transform.call_count == 1


@pytest.mark.parametrize("case", ["confirmation", "alias", "newline", "short", "expired", "destination",
                                  "policy", "binding", "lifetime", "credential_kind"])
def test_failed_preparation_never_writes(sender, case):
    grant = sender["approval"]
    if case == "confirmation":
        sender["repeat"] = b"!"*16
    elif case == "alias":
        sender["sender"] = "synthetic.fixture@gmail.com"
    elif case == "newline":
        sender["sender"] += "\nextra"
    elif case == "short":
        sender.update(first=b"x"*15, repeat=b"x"*15)
    elif case == "binding":
        sender["expected_binding"] = sender["policy"].pin
    elif case == "credential_kind":
        sender["approval"] = None
    else:
        changes = {"expired": dict(until=grant.since), "destination": dict(gmail="otherfixture@gmail.com"),
                   "policy": dict(pin="b"*64), "lifetime": dict(policy_until=grant.policy_until+1)}
        bad = replace(grant, **changes[case])
        sender.update(approval=bad, expected_binding=bad.binding)
    with patch.object(prepare, "seal_payload") as seal, patch("owner_gmail.smtplib.SMTP") as smtp:
        with pytest.raises(ValueError):
            prepare.prepare_sender(**sender)
        seal.assert_not_called()
        smtp.assert_not_called()
