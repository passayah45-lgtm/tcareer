"""No network, inbox credentials or browser session required by a notice worker."""
from dataclasses import replace
from datetime import timedelta
import secrets
import os
import time
from unittest.mock import Mock, patch

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone
import pytest
import owner_reporting_store as storage

from apps.owner_reporting import background, delivery, private_mail, runtime, service
from apps.owner_reporting.models import Registration, Seat
from apps.owner_reporting.test_service import lab, enrolled, opted, record  # noqa: F401

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def worker(opted, settings, monkeypatch):
    since = time.time_ns() // 1000
    approval = delivery.DeliveryApproval.for_policy(
        opted.policy, release="4"*40, decision=secrets.token_hex(32),
        since=since, until=since+1_800_000_000)
    state = dict(release=approval.release, policy=approval.pin, checked=int(time.time()),
                 hold=False, purpose=delivery.PURPOSE, binding=approval.binding)

    def read(location):
        assert location == delivery.DIRECTORY
        return state.copy()
    monkeypatch.setattr(runtime, "read_snapshot", read)
    sender = Mock(return_value=True)
    monkeypatch.setattr(private_mail, "exchange", sender)
    service.logout(opted.handle)
    options = background.options(approval, relay_uid=1234)
    assert options["INSTALLED_APPS"] == ["apps.owner_reporting"]
    assert not options["OWNER_REPORTING_ENABLED"] and "OWNER_INBOX_VERIFIER" not in options
    for name in ("OWNER_REPORTING_ENABLED", "OWNER_NOTICE_APPROVAL", "OWNER_REGISTRATION_HANDOFF"):
        setattr(settings, name, options[name])
    opted.sender, opted.approval, opted.state = sender, approval, state
    return opted


def test_worker_lock_excludes_browser_state(worker, django_assert_num_queries):
    with transaction.atomic(), django_assert_num_queries(1):
        seat = service._seat(worker.approval)
        assert seat.get_deferred_fields() == {"revision", "pending", "session", "expires"}
        assert seat.activated and service._consent(seat, "student")


def test_background_only_after_logout(worker):
    with pytest.raises(PermissionDenied):
        service.begin("login", secrets.token_hex(32))
    with pytest.raises(PermissionDenied):
        service.dashboard(worker.handle)
    record("instructor")
    record("recruiter")
    record(controlled=True)
    record()
    record()
    assert background.run_batch(limit=1) == 1
    assert background.run_batch() == 1
    assert background.run_batch() == 0
    assert worker.sender.call_count == 2
    for call in worker.sender.call_args_list:
        assert call.args == (private_mail.NOTICES, 1234,
                             ["notice", worker.policy.pin, worker.approval.binding, 0])
    assert not Seat.objects.get().session


@pytest.mark.parametrize("fault", ["hold", "stale", "future", "browser", "missing", "unexpected",
                                    "policy", "release", "binding", "enabled", "off", "core"])
def test_denied_decision(worker, settings, fault):
    event = record()
    if fault == "hold":
        worker.state["hold"] = True
    elif fault in ("stale", "future"):
        worker.state["checked"] += -31 if fault == "stale" else 60
    elif fault == "browser":
        worker.state["purpose"] = "reporting"
    elif fault == "missing":
        worker.state.clear()
    elif fault == "unexpected":
        worker.state["admin"] = True
    elif fault == "enabled":
        settings.OWNER_REPORTING_ENABLED = True
    elif fault == "off":
        settings.OWNER_REGISTRATION_DELIVERY = False
    elif fault == "core":
        settings.CORE_PRIVILEGE_HOLD = True
    else:
        worker.state[fault] = "0" * len(worker.state[fault])
    with pytest.raises(PermissionDenied):
        background.run_batch()
    with pytest.raises(PermissionDenied):
        service.dispatch_notice(event)
    worker.sender.assert_not_called()
    assert not Registration.objects.get(pk=event).reserved


@pytest.mark.parametrize("change", ["opt_out", "reopt", "expired", "late", "legacy", "decision", "suspended"])
def test_no_backfill_or_revived_grants(worker, change, settings):
    event = record()
    seat = Seat.objects.get()
    if change == "opt_out":
        Seat.objects.update(choices={})
    elif change == "reopt":
        seat.choices["student"]["grant"] = secrets.token_hex(32)
        seat.save()
    elif change == "expired":
        Seat.objects.update(mailbox_until=timezone.now())
    elif change == "late":
        Registration.objects.update(notice_deadline=timezone.now())
    elif change == "legacy":
        Registration.objects.update(notice_deadline=None)
    elif change == "decision":
        new = replace(worker.approval, decision=secrets.token_hex(32))
        worker.state["binding"] = new.binding
        settings.OWNER_NOTICE_APPROVAL = new
        settings.OWNER_REGISTRATION_HANDOFF = private_mail.NoticeClient(new, 1234)
    else:
        Seat.objects.update(suspended=True)
    if change != "suspended":
        assert background.run_batch() == 0
    with pytest.raises(PermissionDenied):
        service.dispatch_notice(event)
    worker.sender.assert_not_called()


def test_cutoff_and_old_source_time(worker):
    now = timezone.now()
    # Put opt-in and activation before the delivery decision to isolate its cutoff.
    seat = Seat.objects.get()
    seat.activated = now - timedelta(hours=2)
    seat.choices["student"]["since"] = (now - timedelta(hours=1)).isoformat()
    seat.save()
    record(at=now - timedelta(seconds=2))
    record(at=now - timedelta(minutes=16))
    assert Registration.objects.count() == 2
    assert not Registration.objects.exclude(consent="").exists()
    assert background.run_batch() == 0


def test_ambiguous_handoff_never_replayed(worker):
    event = record()
    worker.sender.side_effect = TimeoutError("private")
    with pytest.raises(RuntimeError, match="HOLD notice handoff uncertain"):
        background.run_batch()
    assert Registration.objects.get(pk=event).reserved
    assert background.run_batch() == 0
    worker.sender.assert_called_once()


def test_revocation_after_reservation(worker):
    event = record()
    original = service.reserve_notice
    def stop(digest):
        result = original(digest)
        worker.state["hold"] = True
        return result
    with patch.object(service, "reserve_notice", stop), pytest.raises(PermissionDenied):
        background.run_batch()
    assert Registration.objects.get(pk=event).reserved
    worker.sender.assert_not_called()


def test_invalid_duration_and_bad_policy(worker):
    grant = worker.approval
    for invalid in (replace(grant, until=grant.since), replace(grant, policy_until=1),
                    replace(grant, gmail="unauthorized@example.invalid"),
                    replace(grant, until=grant.since+604801000000, policy_until=int(time.time())+700000)):
        with pytest.raises(ValueError):
            invalid.current()
    with pytest.raises(ValueError):
        grant.validate_snapshot(dict(worker.state, purpose="pair-reporting"))
    with patch.object(runtime, "current", return_value=worker.state), pytest.raises(ValueError):
        runtime.Authority(grant.release).identity(grant.pin)


def test_release_package_disabled(worker):
    approval = worker.approval
    with patch.object(storage, "seal_payload") as seal:
        with pytest.raises(ValueError):
            storage.prepare_notices(None, approval=approval, expected_binding="0"*64)
        seal.assert_not_called()
        storage.prepare_notices(None, approval=approval, expected_binding=approval.binding)
        _, name, raw, _ = seal.call_args.args
        assert name == storage.NOTICES
        config = runtime.document(raw)
        assert config["enabled"] is False and set(config) == {"enabled", "approval"}
        assert delivery.DeliveryApproval(**config["approval"]) == approval
        with patch.object(background.github_storage, "_read", return_value=raw), pytest.raises(ValueError):
            background.read_approval()


def test_disposable_migration_roundtrip():
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor
    from django.core.management import call_command

    db = connection.settings_dict
    assert (connection.vendor == "sqlite" and "memory" in str(db["NAME"])) or (
        connection.vendor == "postgresql" and db["NAME"] == "test_owner_candidate" and (
            (db["USER"] == "tc_drill" and db["HOST"] == "127.0.0.1") or
            (os.environ.get("GITHUB_ACTIONS") == "true" and db["USER"] == "tcareer_test_user"
             and db["HOST"] == "localhost")))
    before = [("owner_reporting", "0001_initial")]
    after = [("owner_reporting", "0002_notice_deadline")]
    event = secrets.token_hex(32)
    try:
        original = MigrationExecutor(connection).migrate(before)
        old = original.apps.get_model("owner_reporting", "Registration")
        old.objects.create(event=event, day=timezone.now().date(), role="student",
                           policy="a"*64, consent="b"*64)
        MigrationExecutor(connection).migrate(after)
        assert Registration.objects.get(pk=event).notice_deadline is None
        reverted = MigrationExecutor(connection).migrate(before)
        assert reverted.apps.get_model("owner_reporting", "Registration").objects.get(pk=event).consent == "b"*64
    finally:
        MigrationExecutor(connection).migrate(after)
    call_command("makemigrations", "owner_reporting", check=True, dry_run=True, verbosity=0)
