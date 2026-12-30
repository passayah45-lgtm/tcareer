"""Offline relay startup and handoff, with disposable credentials only."""
from dataclasses import asdict
from hashlib import sha256
import json
import secrets
import time
from unittest.mock import patch

import pytest

from apps.owner_reporting import github_storage, runtime
from apps.owner_reporting.test_background import worker, opted, enrolled, lab  # noqa: F401
from apps.owner_reporting.test_gmail import receiver, credential  # noqa: F401
import owner_reporting_store as storage
from owner_mail_launcher import load_service, run

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def mounts(monkeypatch):
    blobs = {}
    reads = []

    def read(name, minimum, maximum, *, location):
        unit = location.removeprefix("/run/credentials/tcareer-owner-").removesuffix(".service")
        assert location == f"/run/credentials/tcareer-owner-{unit}.service"
        assert unit in ("inbox", "notices")
        suffix = name.removeprefix("tcareer-owner.")
        assert name == "tcareer-owner." + suffix
        reads.append((unit, suffix))
        data = blobs[unit, suffix]
        assert minimum <= len(data) <= maximum
        return data
    monkeypatch.setattr(github_storage, "_read", read)
    return blobs, reads


@pytest.fixture
def inbox(lab, mounts, monkeypatch):
    policy = lab.policy
    blobs, _ = mounts
    release = "a"*40
    with patch.object(storage, "seal_payload") as seal:
        storage.prepare_inbox_policy(None, policy=policy, expected_pin=policy.pin, release=release)
        _, name, raw, sensitive = seal.call_args.args
        assert name == storage.INBOX_POLICY and sensitive == policy.pin.encode()
        doc = runtime.document(raw)
        assert doc["enabled"] is False and doc["hold"] is True
        assert set(doc) == {"release", "gmail", "public_key", "until", "pin", "enabled", "hold"}
    blobs["inbox", "inbox-policy"] = raw
    blobs["inbox", "inbox"] = (bytes.fromhex(policy.pin) + sha256(policy.gmail.encode()).digest()
                                 + lab.mailbox.private_bytes_raw())
    blobs["inbox", "verification-smtp"] = credential(policy.pin).replace(b"notice", b"verification")
    now = int(time.time())
    state = dict(checked=now, until=now+120, release=release, policy=policy.pin, hold=False,
                 purpose="reporting", binding=secrets.token_hex(32))
    monkeypatch.setattr(runtime, "current", lambda: state.copy())
    return doc, state


@pytest.mark.parametrize("fault", ["disabled", "hold", "expired", "unexpected", "stale", "wrong_purpose"])
def test_inbox_denies_before_loading_keys(mounts, inbox, fault):
    blobs, reads = mounts
    doc, state = inbox
    doc.update(enabled=True, hold=False)
    if fault == "stale":
        state["checked"] -= 31
    elif fault == "wrong_purpose":
        state["purpose"] = "enrollment"
    else:
        doc.update({"disabled": dict(enabled=False), "hold": dict(hold=True),
                    "expired": dict(until=int(time.time())), "unexpected": dict(other=True)}[fault])
    blobs["inbox", "inbox-policy"] = json.dumps(doc).encode()
    with pytest.raises(ValueError):
        load_service("inbox")
    assert reads == [("inbox", "inbox-policy")]


def test_bound_inbox(mounts, inbox, receiver):
    blobs, reads = mounts
    doc, state = inbox
    doc.update(enabled=True, hold=False)
    blobs["inbox", "inbox-policy"] = json.dumps(doc).encode()
    relay = load_service("inbox")
    assert reads == [("inbox", "inbox-policy"), ("inbox", "inbox"), ("inbox", "verification-smtp")]
    reference = secrets.token_hex(32)
    assert relay.handle(["issue", doc["pin"], state["binding"], reference, int(time.time())])
    assert len(receiver) == 1 and receiver[0]["To"] == doc["gmail"]
    state["binding"] = secrets.token_hex(32)
    # Even a valid replacement session must not reuse this issuer.
    relay.binding = state["binding"]
    assert not relay.ready(doc["pin"])
    relay.binding = None
    with pytest.raises(ValueError):
        relay.handle(["confirm", doc["pin"], state["binding"], reference,
                      receiver[0].get_content().split("Code: ")[1].splitlines()[0]])


@pytest.mark.parametrize("fault", ["disabled", "stale", "hold", "binding"])
def test_notice_denies_before_loading_sender(mounts, worker, fault):
    blobs, reads = mounts
    if fault == "stale":
        worker.state["checked"] -= 31
    if fault == "hold":
        worker.state["hold"] = True
    if fault == "binding":
        worker.state["binding"] = secrets.token_hex(32)
    blobs["notices", "notices"] = json.dumps(dict(enabled=fault != "disabled", approval=asdict(worker.approval))).encode()
    with pytest.raises(ValueError):
        load_service("notices")
    assert reads == [("notices", "notices")]


def test_notice_and_revocation(mounts, worker, receiver):
    blobs, reads = mounts
    permit = worker.approval
    blobs["notices", "notices"] = json.dumps(dict(enabled=True, approval=asdict(permit))).encode()
    blobs["notices", "notice-smtp"] = credential(permit.binding)
    relay = load_service("notices")
    assert reads == [("notices", "notices"), ("notices", "notice-smtp")]
    frame = ["notice", permit.pin, permit.binding, 0]
    assert relay.handle(frame)
    worker.state["hold"] = True
    with pytest.raises(ValueError):
        relay.handle(frame)
    assert len(receiver) == 1 and receiver[0]["To"] == permit.gmail
    assert receiver[0].get_content().strip() == "A new registration was recorded on T-Career."


@pytest.mark.parametrize("unit", ["inbox", "notices"])
@pytest.mark.parametrize("queued", [True, False])
def test_stop_on_revocation_even_without_requests(mounts, inbox, worker, unit, queued):
    blobs, _ = mounts
    config, state = inbox
    config.update(enabled=True, hold=False)
    blobs["inbox", "inbox-policy"] = json.dumps(config).encode()
    blobs["notices", "notices"] = json.dumps(dict(enabled=True, approval=asdict(worker.approval))).encode()
    blobs["notices", "notice-smtp"] = credential(worker.approval.binding)
    service = load_service(unit)

    def revoke(readers, writers, errors, timeout):
        assert timeout == 1
        state["binding"] = secrets.token_hex(32)
        worker.state["hold"] = True
        return (readers if queued else []), [], []

    with patch("owner_mail_service.listen") as listen, patch("owner_mail_service.serve_one") as handoff, \
            patch("owner_mail_launcher.select.select", side_effect=revoke) as wait:
        with pytest.raises(ValueError):
            run(service, 1234)
        wait.assert_called_once()
        handoff.assert_not_called()
        listen.return_value.__exit__.assert_called_once()
