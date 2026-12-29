"""Explicit integration check only: run with the reviewed joint backend on PYTHONPATH."""
from contextlib import closing
from pathlib import Path
import sqlite3
import time

import pytest

import notice_relay as relay

pytest_plugins = (
    "apps.users.tests.test_first_binding",
    "apps.notifications.tests.test_registration_proof",
)


@pytest.fixture
def ledger(tmp_path):
    path = Path(tmp_path, "relay.db").resolve()
    with closing(sqlite3.connect(path)) as db:
        db.executescript(relay.SCHEMA)
    return path


def test_contact_relay_two_rounds(lab, ledger):
    received = []

    def transport(intent, deadline):
        assert time.time() < deadline and intent.destination in (lab.pins.primary, lab.pins.alternate)
        received.append(lab.g.Notice(intent.destination, intent.purpose, intent.decision, intent.secret))
        if len(received) == 2:
            lab.batches.append(tuple(received))
            received.clear()
        return True

    handler = relay.ContactRelay(
        ledger, lambda slot, binding, deadline: lab.g.opaque(binding), transport,
        primary=lab.pins.primary, alternate=lab.pins.alternate, login_mailbox=lab.pins.login_mailbox,
    )
    lab.service.handoff = handler.handoff
    lab.wait()
    assert lab.run("commit") == "pending"
    assert lab.run("reconcile") == "bound"
    assert len(lab.batches) == 2
    assert len({n.delivery_ref for pair in lab.batches for n in pair}) == 4
    with pytest.raises(relay.Stop):
        handler.handoff(lab.batches[-1], lab.now + 30)
    assert len(lab.batches) == 2 and not received


def test_shared_dependency_never_reaches_relay(lab, ledger):
    calls = []
    lab.service.handoff = relay.ContactRelay(
        ledger, lambda *args: calls.append("checked"), lambda *args: calls.append("sent"),
        primary=lab.pins.primary, alternate=lab.pins.alternate, login_mailbox=lab.pins.login_mailbox,
    ).handoff
    lab.roots["alternate"] = lab.roots["primary"]
    assert lab.run("start") == "frozen"
    with closing(sqlite3.connect(ledger)) as db:
        assert db.execute("SELECT count(*) FROM notice_attempt").fetchone() == (0,)
    assert not calls


@pytest.mark.parametrize("outcome", ["accepted", "revoked", "timeout"])
def test_registration_reader_with_relay(case, ledger, monkeypatch, outcome):
    from apps.notifications.tests.test_registration_proof import test_only_registration_reader_accepts_pinned_grant

    def mock_transport(intent, deadline):
        assert intent.destination == case.email and intent.purpose == "registration"
        assert time.time() < deadline < intent.expires
        case.inbox.append(intent.secret)
        if outcome == "timeout":
            raise TimeoutError()
        return True

    handler = relay.RegistrationRelay(
        ledger, lambda *args: outcome != "revoked", mock_transport, email=case.email, grant=case.grant,
    )
    case.proof.send = handler.send
    if outcome == "accepted":
        test_only_registration_reader_accepts_pinned_grant(case, monkeypatch)
    else:
        with pytest.raises(case.denied):
            case.proof.begin(case.session)
        with pytest.raises(case.denied):
            case.proof.begin(case.session)
        assert len(case.inbox) == (1 if outcome == "timeout" else 0)
        if case.inbox:
            with pytest.raises(case.denied):
                case.proof.confirm(case.session, case.inbox[0])
