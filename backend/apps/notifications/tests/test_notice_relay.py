"""Private relay contracts, disposable ledgers and in-memory handoff only."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import importlib
from pathlib import Path
import secrets
import sqlite3
from types import SimpleNamespace
import time
from uuid import uuid4

import pytest


def ref():
    return secrets.token_hex(32)


@pytest.fixture
def case(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[4] / "tools/security"))
    api = importlib.import_module("notice_relay")
    c = SimpleNamespace(api=api, ledger=(tmp_path / "relay.db").resolve(), sent=[], checks=[],
                        email="synthetic123@gmail.com", grant=uuid4(), code=secrets.token_urlsafe(24),
                        deadline=int(time.time()) + 90, expiry=int(time.time()) + 600)
    with closing(sqlite3.connect(c.ledger)) as db:
        db.executescript(api.SCHEMA)
    c.primary, c.alternate, c.login, decision = ref(), ref(), ref(), ref()
    c.batch = tuple(SimpleNamespace(
        destination=dest, purpose="start", decision=decision, delivery_ref=ref(),
        deduplication_key=api.reference("tcareer:first-contact:g2:notice", decision, dest),
    ) for dest in (c.primary, c.alternate))

    def authorize(slot, binding, deadline):
        assert deadline == c.deadline and api.opaque(binding)
        c.checks.append((slot, binding))
        return True

    def transport(item, deadline):
        assert deadline == c.deadline and c.checks[-1][0] == item.slot
        c.sent.append(item)
        return True

    c.authorize, c.transport = authorize, transport
    c.contact = lambda: api.ContactRelay(c.ledger, c.authorize, c.transport, primary=c.primary,
                                         alternate=c.alternate, login_mailbox=c.login)
    c.registration = lambda: api.RegistrationRelay(c.ledger, c.authorize, c.transport,
                                                   email=c.email, grant=c.grant)
    c.args = dict(address=c.email, code=c.code, grant_id=str(c.grant),
                  dispatch_by=c.deadline, expires_at=c.expiry)
    return c


def states(c):
    with closing(sqlite3.connect(c.ledger)) as db:
        return sorted(row[0] for row in db.execute("SELECT state FROM notice_attempt"))


@pytest.mark.parametrize("purpose", ["start", "commit"])
def test_exact_pair_once(case, purpose):
    c = case
    for notice in c.batch:
        notice.purpose = purpose
    assert c.contact().handoff(c.batch, c.deadline)
    assert states(c) == ["accepted", "accepted"]
    assert [i.secret for i in c.sent] == [n.delivery_ref for n in c.batch]
    assert len(c.checks) == 2
    for item in c.sent:
        for value in (item.secret, item.destination, item.decision):
            assert value.encode() not in c.ledger.read_bytes()
            assert value not in repr(item)
    with pytest.raises(c.api.Stop):
        c.contact().handoff(c.batch, c.deadline)
    assert len(c.sent) == 2


@pytest.mark.parametrize("fault", ["login", "same", "decision", "purpose", "reference", "slot", "missing"])
def test_bad_pair_never_sends(case, fault):
    c = case
    first, second = c.batch
    if fault == "missing":
        c.batch = (first,)
    else:
        key, value = dict(login=("destination", c.login), same=("destination", c.primary),
                          decision=("decision", ref()), purpose=("purpose", "registration"),
                          reference=("delivery_ref", first.delivery_ref), slot=("deduplication_key", ref()))[fault]
        setattr(second, key, value)
    with pytest.raises(c.api.Stop):
        c.contact().handoff(c.batch, c.deadline)
    assert not states(c) and not c.sent


def test_revoke_between_handoffs_spends_both(case):
    c = case
    original = c.authorize
    c.authorize = lambda *args: original(*args) and not c.sent
    with pytest.raises(c.api.Stop):
        c.contact().handoff(c.batch, c.deadline)
    assert states(c) == ["accepted", "reserved"]
    c.authorize = original
    with pytest.raises(c.api.Stop):
        c.contact().handoff(c.batch, c.deadline)
    assert len(c.sent) == 1


@pytest.mark.parametrize("field,value", [
    ("address", "other123@gmail.com"), ("grant_id", str(uuid4())), ("code", "a"*31 + "\n"),
    ("expires_at", 0), ("dispatch_by", True), ("dispatch_by", 0),
])
def test_invalid_registration(case, field, value):
    c = case
    with pytest.raises(c.api.Stop):
        c.registration().send(**dict(c.args, **{field: value}))
    assert not states(c) and not c.sent


def test_concurrent_send_one_challenge_per_grant(case):
    c = case

    def try_send(_):
        try:
            return c.registration().send(**c.args)
        except c.api.Stop:
            return False

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(try_send, range(4))) == 1
    assert len(c.sent) == 1 and states(c) == ["accepted"]
    item, = c.sent
    assert item.secret == c.code and item.expires == c.expiry and item.destination == c.email
    assert str(c.grant) not in vars(item).values()
    for value in (c.email, c.code, str(c.grant)):
        assert value.encode() not in c.ledger.read_bytes()
    with pytest.raises(c.api.Stop):
        c.registration().send(**dict(c.args, code=secrets.token_urlsafe(24)))


@pytest.mark.parametrize("fault", ["timeout", "not_true", "late", "revoked", "clock_reversal"])
def test_ambiguous_result_or_invalid_authorization_never_replayed(case, fault, monkeypatch):
    c = case
    send, authorize = c.transport, c.authorize

    def uncertain(item, deadline):
        send(item, deadline)
        if fault == "timeout":
            raise TimeoutError(c.code)
        if fault == "late":
            monkeypatch.setattr(time, "time", lambda: c.deadline)
        return 1 if fault == "not_true" else True

    def check(*args):
        if fault == "clock_reversal":
            monkeypatch.setattr(time, "time", lambda: c.deadline - 200)
        return authorize(*args) and fault != "revoked"

    c.transport, c.authorize = uncertain, check
    original = time.time
    with pytest.raises(c.api.Stop) as failure:
        c.registration().send(**c.args)
    assert failure.value.__context__ is None
    assert states(c) == ["reserved"]
    monkeypatch.setattr(time, "time", original)
    c.transport, c.authorize = send, authorize
    with pytest.raises(c.api.Stop):
        c.registration().send(**c.args)
    assert len(c.sent) == (0 if fault in ("revoked", "clock_reversal") else 1)


def test_missing_ledger_not_created(case):
    c = case
    relay = c.registration()
    c.ledger.rename(c.ledger.with_suffix(".offline"))
    with pytest.raises(c.api.Stop):
        relay.send(**c.args)
    assert not c.ledger.exists() and not c.sent


def test_damaged_schema_cannot_silently_allow_duplicate_sends(case):
    c = case
    with closing(sqlite3.connect(c.ledger)) as db, db:
        db.execute("ALTER TABLE notice_attempt RENAME TO prior_attempt")
        db.execute("CREATE TABLE notice_attempt(slot TEXT NOT NULL, state TEXT NOT NULL)")
    with pytest.raises(c.api.Stop):
        c.registration().send(**c.args)
    assert not c.checks and not c.sent


def test_stalled_wall_clock_does_not_extend_approval(case, monkeypatch):
    c = case
    ticks = [0]
    monkeypatch.setattr(time, "monotonic", lambda: ticks[0])
    monkeypatch.setattr(time, "time", lambda: c.deadline - 90)

    def slow_check(*args):
        ticks[0] += 90
        return True

    c.authorize = slow_check
    with pytest.raises(c.api.Stop):
        c.registration().send(**c.args)
    assert not c.sent and states(c) == ["reserved"]
