"""Disposable keys and in-memory transport only. No mail, network or app database."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from importlib import import_module
from pathlib import Path
import secrets
import sqlite3
import time
from types import SimpleNamespace
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from apps.notifications import registration_destination as reader


@pytest.fixture
def case(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[4] / "tools/security"))
    module = import_module("registration_proof")
    c = SimpleNamespace(
        ledger=(tmp_path / "proof.db").resolve(), owner=uuid4(), grant=uuid4(),
        email="synthetic123@gmail.com", session=secrets.token_hex(32),
        authority=Ed25519PrivateKey.generate(), signer=Ed25519PrivateKey.generate(),
        overrides={}, inbox=[], ack=True, denied=module.Denied,
    )
    with closing(sqlite3.connect(c.ledger)) as db:
        db.executescript(module.SCHEMA)

    def observe(stage, session, nonce):
        now = int(time.time())
        data = dict(
            iss=module.AUTHORITY, aud=module.ISSUER, sub=str(c.owner), grant_id=str(c.grant),
            iat=now, exp=now + 90, stage=stage, session=session, nonce=nonce, email=c.email,
            purpose=module.AUDIENCE, authorized_founder=True, fresh_mfa=True, hold_clear=True,
            registration_approved=True, original_mailbox_excluded=True, not_revoked=True, rate_allowed=True,
        )
        data.update(c.overrides)
        return jwt.encode(data, c.authority, algorithm="EdDSA")

    def send(address, code, *, grant_id, dispatch_by, expires_at):
        assert grant_id == str(c.grant)
        assert address == c.email and time.time() < dispatch_by < expires_at
        c.inbox.append(code)
        return c.ack

    c.proof = module.RegistrationProof(
        c.ledger, c.owner, c.email, c.grant, c.authority.public_key(), c.signer, observe, send,
    )
    return c


def test_only_registration_reader_accepts_pinned_grant(case, monkeypatch):
    c = case
    assert c.proof.begin(c.session) is None
    code, = c.inbox
    for secret in (c.email, c.session, code):
        assert secret.encode() not in c.ledger.read_bytes()
    token = c.proof.confirm(c.session, code)
    monkeypatch.setattr(reader, "settings", SimpleNamespace(
        FOUNDER_REGISTRATION_VERIFY_KEY=c.signer.public_key().public_bytes_raw().hex(),
        FOUNDER_REGISTRATION_GRANT_ID=str(c.grant),
    ))
    monkeypatch.setattr(reader, "read_receipt", lambda: token.encode())
    assert reader.verified_destination() == (c.owner, c.email, str(c.grant))
    reader.settings.FOUNDER_REGISTRATION_GRANT_ID = str(uuid4())
    assert reader.verified_destination() is None
    with pytest.raises(c.denied):
        c.proof.confirm(c.session, code)


@pytest.mark.parametrize("override", [
    {"hold_clear": False}, {"fresh_mfa": 1}, {"authorized_founder": False},
    {"original_mailbox_excluded": False}, {"nonce": "replay"}, {"session": "alien"},
    {"purpose": "login"}, {"email": "different@example.org"}, {"sub": str(uuid4())},
    {"grant_id": str(uuid4())}, {"stage": "other"}, {"rate_allowed": False},
    {"registration_approved": False}, {"not_revoked": False}, {"exp": 0},
])
def test_recheck_at_each_stage(case, override):
    c = case
    c.overrides = override
    with pytest.raises(c.denied):
        c.proof.begin(c.session)
    assert not c.inbox
    c.overrides = {}
    c.proof.begin(c.session)
    c.overrides = override
    with pytest.raises(c.denied):
        c.proof.confirm(c.session, c.inbox[0])


def test_receipt_signer_cannot_approve(case):
    case.authority = case.signer
    with pytest.raises(case.denied):
        case.proof.begin(case.session)
    assert not case.inbox


def test_uncertain_delivery_cannot_be_replayed(case):
    c = case
    c.ack = False
    with pytest.raises(c.denied):
        c.proof.begin(c.session)
    c.ack = True
    with pytest.raises(c.denied):
        c.proof.begin(c.session)
    assert len(c.inbox) == 1
    with pytest.raises(c.denied):
        c.proof.confirm(c.session, c.inbox[0])


@pytest.mark.parametrize("fault", ["not_revoked", "hold_clear", "registration_approved", "rate_allowed"])
def test_dispatch_rechecks_after_reservation(case, fault):
    observe = case.proof.observe
    stages = []
    reservations = []

    def withdraw(stage, session, nonce):
        stages.append(stage)
        if stage == "dispatch":
            with closing(sqlite3.connect(case.ledger)) as db:
                reservations.extend(db.execute("SELECT state FROM mailbox_proof").fetchall())
            case.overrides = {fault: False}
        return observe(stage, session, nonce)

    case.proof.observe = withdraw
    with pytest.raises(case.denied):
        case.proof.begin(case.session)
    assert stages == ["begin", "dispatch"]
    assert reservations == [("reserved",)]
    case.overrides = {}
    case.proof.observe = observe
    with pytest.raises(case.denied):
        case.proof.begin(case.session)
    assert not case.inbox


def test_late_acknowledgement_cannot_enable_confirmation(case, monkeypatch):
    send = case.proof.send

    with monkeypatch.context() as clock:
        def late_ack(*args, **kwargs):
            result = send(*args, **kwargs)
            clock.setattr(time, "time", lambda: kwargs["dispatch_by"])
            return result

        clock.setattr(case.proof, "send", late_ack)
        with pytest.raises(case.denied):
            case.proof.begin(case.session)
    with pytest.raises(case.denied):
        case.proof.confirm(case.session, case.inbox[0])
    with pytest.raises(case.denied):
        case.proof.begin(case.session)
    assert len(case.inbox) == 1


def test_concurrent_requests_dispatch_once(case):
    def begin(_):
        try:
            case.proof.begin(case.session)
            return True
        except case.denied:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(begin, range(2))) == 1
    assert len(case.inbox) == 1
    assert case.proof.confirm(case.session, case.inbox[0])


@pytest.mark.parametrize("reason", ["wrong", "session", "expired"])
def test_one_attempt(case, reason):
    c = case
    c.proof.begin(c.session)
    if reason == "expired":
        with closing(sqlite3.connect(c.ledger)) as db, db:
            db.execute("UPDATE mailbox_proof SET created=created-601")
    with pytest.raises(c.denied):
        c.proof.confirm(secrets.token_hex(32) if reason == "session" else c.session,
                        "x" * 32 if reason == "wrong" else c.inbox[0])
    with pytest.raises(c.denied):
        c.proof.confirm(c.session, c.inbox[0])


def test_concurrent_confirmations_issue_once(case):
    case.proof.begin(case.session)

    def confirm(_):
        try:
            return bool(case.proof.confirm(case.session, case.inbox[0]))
        except case.denied:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(confirm, range(2))) == 1
