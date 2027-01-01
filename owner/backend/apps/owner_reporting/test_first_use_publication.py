"""No real host evidence, account secrets or live permission grants."""
import json

import pytest

import first_use_publication as publication


@pytest.fixture
def evidence(monkeypatch):
    now = 2100000000
    monkeypatch.setattr(publication.time, "time", lambda: now)
    machine = "1" * 32
    host = publication.digest(publication.AUDIENCE, "operator-host", machine)
    decision = dict(release="2"*40, target="3"*64, binding="4"*64, until=now+300, valid_until=now+900)
    pins = dict(host=host, purpose="first-use", target=decision["target"], release=decision["release"],
                expires=decision["valid_until"])
    state = dict(host=host, purpose="first-use", release=decision["release"], target=decision["target"],
                 binding=decision["binding"], until=decision["until"], hold=False, checked=now-1)

    def read(path):
        if path == publication.MACHINE:
            return machine.encode()
        return json.dumps({publication.PINS: pins, publication.MONITOR: state}[path]).encode()

    monkeypatch.setattr(publication, "protected_read", read)
    lease = publication.FirstUseLease(**decision, observe=lambda: publication.host_observation(decision),
                                      connected=lambda: True)
    return lease, pins, state


def test_only_monitor_time_reaches_worker(evidence):
    lease, _, current = evidence
    assert lease.snapshot() == {k: v for k, v in current.items() if k not in ("host", "release")}
    lease.close()
    with pytest.raises(ValueError):
        lease.snapshot()


@pytest.mark.parametrize("field,value", [
    ("release", "0"*40), ("target", "0"*64), ("binding", "5"*64), ("host", "6"*64),
    ("purpose", "reporting"), ("hold", 0), ("hold", True), ("checked", 2099999970),
    ("checked", 2100000001), ("until", 2100000300.0), ("until", 2100000301), ("extra", 0),
])
def test_bad_monitor_permanently_closes(evidence, field, value):
    lease, _, current = evidence
    original = current.copy()
    current[field] = value
    with pytest.raises(ValueError):
        lease.snapshot()
    current.clear()
    current.update(original)
    with pytest.raises(ValueError):
        lease.snapshot()


@pytest.mark.parametrize("name", ["host", "target", "release", "purpose", "expires"])
def test_incomplete_installation(evidence, name):
    lease, pins, _ = evidence
    del pins[name]
    with pytest.raises(ValueError):
        lease.snapshot()


def test_pins_replaced_while_reading(evidence, monkeypatch):
    lease, pins, _ = evidence
    reader = publication.protected_read

    def replace(path):
        if path == publication.MONITOR:
            pins["target"] = "0"*64
        return reader(path)

    monkeypatch.setattr(publication, "protected_read", replace)
    with pytest.raises(ValueError):
        lease.snapshot()


def test_duplicate_monitor_keys(evidence, monkeypatch):
    lease, _, _ = evidence
    reader = publication.protected_read

    def duplicate(path):
        data = reader(path)
        return b'{"hold":true,' + data[1:] if path == publication.MONITOR else data

    monkeypatch.setattr(publication, "protected_read", duplicate)
    with pytest.raises(ValueError):
        lease.snapshot()
