"""Synthetic private handoff. Socket credentials and database identity are tested separately."""
import json
import time
from unittest.mock import MagicMock, patch

import pytest
from django.core.exceptions import PermissionDenied
from django.db import connection

import first_use_channel as channel
import owner_provision_monitor as monitor_host
import owner_seat_provision as provision
from apps.owner_reporting import first_use, runtime
from apps.owner_reporting.held_handoff import Review
from apps.owner_reporting.models import Decision, Registration, Seat
from apps.owner_reporting.test_credential_pair import install_test_schema
from apps.owner_reporting.test_first_use import lab, register, registration  # noqa: F401
from apps.owner_reporting.test_first_use_window import session  # noqa: F401


@pytest.mark.parametrize("fault", [
    "pin", "binding", "package", "release", "target", "purpose", "expired", "future",
    "withdrawn", "extra", "revoked", "renewal", "end",
])
def test_bound_nonrenewable_approval(fault):
    now = int(time.time())
    window = MagicMock()
    state = dict(target="a"*64, binding="b"*64, until=now+180,
                 checked=now, hold=False, purpose="first-use")
    window.snapshot.side_effect = state.copy
    pins = dict(release="c"*40, package="d"*64, pin="e"*64)
    approval = dict(pins, purpose=provision.PURPOSE, target=state["target"],
                    binding=state["binding"], approved=now-3, until=state["until"])
    original = approval.copy()
    if fault in ("pin", "binding", "package", "release", "target", "purpose"):
        approval[fault] = "f"*len(approval[fault])
    elif fault == "expired":
        approval["approved"] = now-30
    elif fault == "future":
        approval["approved"] = now+60
    elif fault == "extra":
        approval["enabled"] = True
    lease = monitor_host.ProvisionLease(window, approval.copy, **pins)
    if approval == original:
        assert lease.snapshot()["checked"] == now-3
        state["checked"] = now
        assert lease.snapshot()["checked"] == now-3
        if fault == "withdrawn":
            approval.clear()
        elif fault == "revoked":
            state["hold"] = True
        elif fault == "renewal":
            approval["approved"] += 1
        elif fault == "end":
            lease.close()
    with pytest.raises(ValueError):
        lease.snapshot()
    assert window.close.called
    approval.update(original)
    state["hold"] = False
    with pytest.raises(ValueError):
        lease.snapshot()


def simulated_proxy(worker, target, *, change_pair=False):
    """Run both message codecs over an in-memory packet boundary, not a live socket."""
    client, server = MagicMock(), MagicMock()
    client.__enter__.return_value = client
    server.__enter__.return_value = server
    client.send.side_effect = server.send.side_effect = len
    client.recv.return_value = server.recv.return_value = b""
    server.recvmsg.side_effect = lambda limit: (client.send.call_args.args[0], [], 0, None)

    def receive(limit):
        channel.serve_once(server, (101, 201), worker, Review)
        packet = server.send.call_args.args[0]
        if change_pair:
            modified = json.loads(packet)
            modified[-1].reverse()
            packet = json.dumps(modified).encode("ascii")
        return packet, [], 0, None

    client.recvmsg.side_effect = receive
    return channel.HeldProxy(client, (102, 202), target)


@pytest.fixture
def ready(db, session, registration, lab, monkeypatch, settings):
    window, worker, monitor, review, request = session
    target = registration[0]
    register(lab, request)
    assert worker.pending_pin() == review.pin
    Seat.objects.get(pk=1, policy=review.pin).delete()
    with connection.cursor() as cursor:
        install_test_schema(cursor)
    settings.CORE_PRIVILEGE_HOLD = True
    settings.OWNER_REPORTING_ENABLED = settings.OWNER_REGISTRATION_DELIVERY = False
    permit = dict(window.snapshot(), release=target.release, purpose=provision.PURPOSE, pin=review.pin)

    def read(path):
        if path in (first_use.AUTHORITY, monitor_host.WINDOW):
            return window.snapshot()
        assert path == provision.AUTHORITY == monitor_host.PERMIT
        return permit.copy()

    monkeypatch.setattr(runtime, "read_snapshot", read)
    with patch.object(channel, "verify_peer") as peer, patch.object(provision, "_check_role"):
        yield window, worker, target, review, monitor, permit, peer


def test_private_dormant_handoff(ready, mailoutbox):
    window, worker, target, review, _, _, peer = ready
    proxy = simulated_proxy(worker, target)
    held = window.prepare_dormant(proxy, review)
    assert peer.call_count == 2
    assert held["hold"] is True and held["enabled"] is False
    assert held["pin"] == review.pin == Seat.objects.get().policy
    assert not Seat.objects.get().activated and not Seat.objects.get().choices
    assert Decision.objects.get().revision == 0 and not Registration.objects.exists()
    assert not mailoutbox
    with pytest.raises(PermissionError):
        window.prepare_dormant(proxy, review)
    assert proxy.conn.close.called


@pytest.mark.parametrize("fault", ["direct", "changed_pair", "withdraw", "revoked", "disconnect", "mail"])
def test_fail_closed(ready, settings, monkeypatch, fault, mailoutbox):
    window, worker, target, review, monitor, permit, _ = ready
    proxy = worker if fault == "direct" else simulated_proxy(worker, target, change_pair=fault == "changed_pair")
    create = Decision.objects.create
    writes = []

    def interrupt(**fields):
        result = create(**fields)
        writes.append(result.revision)
        if fault == "withdraw":
            monitor["hold"] = True
        elif fault == "revoked":
            permit["hold"] = True
        elif fault == "disconnect":
            window.close()
        elif fault == "mail":
            settings.OWNER_REGISTRATION_DELIVERY = True
        return result

    monkeypatch.setattr(Decision.objects, "create", interrupt)
    with pytest.raises((PermissionError, PermissionDenied)):
        window.prepare_dormant(proxy, review)
    assert writes == ([] if fault in ("direct", "changed_pair") else [0])
    assert not Seat.objects.exists() and not Decision.objects.exists() and not mailoutbox
    with pytest.raises(PermissionError):
        window.snapshot()
