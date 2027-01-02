"""Synthetic first-use ceremonies in the rollback-only owner CI database."""
from unittest.mock import patch

import pytest
from django.core.exceptions import PermissionDenied
from django.db import connection

import owner_seat_provision as setup
from apps.owner_reporting import first_use, runtime, service
from apps.owner_reporting.models import Decision, Registration, Seat
from apps.owner_reporting.test_credential_pair import install_test_schema
from apps.owner_reporting.test_held_handoff import finished, lab, registration  # noqa: F401


def test_role_rejects_excess_grants_and_hidden_history(db):
    # No login created. The CI database owner assumes a temporary role inside
    # the rollback-only fixture; only the session-user check is substituted.
    with connection.cursor() as cursor:
        install_test_schema(cursor)
        cursor.execute("CREATE ROLE tc_owner_provision NOLOGIN NOINHERIT")
        cursor.execute("GRANT tc_owner_provision TO CURRENT_USER")
        cursor.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
        cursor.execute("GRANT USAGE ON SCHEMA owner_custody TO tc_owner_provision")
        for table in ("owner_reporting_seat", "owner_reporting_decision"):
            cursor.execute(f"GRANT SELECT, INSERT ON {table} TO tc_owner_provision")
            cursor.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            cursor.execute(f"CREATE POLICY history ON {table} FOR SELECT TO tc_owner_provision USING (true)")

        def check():
            cursor.execute("SET LOCAL ROLE tc_owner_provision")
            try:
                with patch.object(setup.credential_pair, "check_role") as role:
                    setup._check_role(cursor)
                    role.assert_called_once_with(cursor, "tc_owner_provision")
            finally:
                cursor.execute("RESET ROLE")

        check()
        cursor.execute("GRANT UPDATE (revision) ON owner_reporting_seat TO tc_owner_provision")
        with pytest.raises(PermissionDenied):
            check()
        cursor.execute("REVOKE UPDATE (revision) ON owner_reporting_seat FROM tc_owner_provision")
        check()
        cursor.execute("DROP POLICY history ON owner_reporting_decision")
        with pytest.raises(PermissionDenied):
            check()


@pytest.fixture
def candidate(db, finished, settings, monkeypatch):
    page, review, state = finished
    with connection.cursor() as cursor:
        install_test_schema(cursor)
    # The shared lab creates its own synthetic seat for login tests.
    Seat.objects.get(pk=1, policy=review.pin).delete()
    settings.CORE_PRIVILEGE_HOLD = True
    settings.OWNER_REPORTING_ENABLED = False
    settings.OWNER_REGISTRATION_DELIVERY = False
    permit = dict(state, release=page.registration.target.release, purpose=setup.PURPOSE, pin=review.pin)
    snapshots = {first_use.AUTHORITY: state, setup.AUTHORITY: permit}
    monkeypatch.setattr(runtime, "read_snapshot", lambda path: snapshots[path].copy())
    return page, review, permit


def test_wrong_database_rejected(candidate):
    page, review, _ = candidate
    with pytest.raises(PermissionDenied):
        setup.prepare_seat(page, review)
    assert not Seat.objects.exists() and not Decision.objects.exists()


def test_one_dormant_seat_only(candidate, mailoutbox):
    page, review, _ = candidate
    with patch.object(setup, "_check_role") as role:
        document = setup.prepare_seat(page, review)
        role.assert_called_once()
        with pytest.raises(PermissionError):
            setup.prepare_seat(page, review)
    assert document["enabled"] is False and document["hold"] is True
    seat = Seat.objects.get()
    assert seat.policy == review.pin and seat.activated is None and not seat.choices
    assert not seat.session and not seat.mailbox_until and not seat.expires and seat.revision == 0
    assert Decision.objects.get().operation == setup.PURPOSE
    with pytest.raises(PermissionDenied):
        service.begin("login", "0" * 64)
    assert not Registration.objects.exists() and not mailoutbox


@pytest.mark.parametrize("field,value", [
    ("purpose", "reporting"), ("target", "a" * 64), ("binding", "b" * 64),
    ("release", "5" * 40), ("hold", True), ("checked", 0), ("pin", "7" * 64),
    ("until", 1), ("enabled", True),
])
def test_reject_invalid_permit(candidate, field, value):
    page, review, permit = candidate
    permit[field] = value
    with patch.object(setup, "_check_role"), pytest.raises(PermissionDenied):
        setup.prepare_seat(page, review)
    assert not Seat.objects.exists() and not Decision.objects.exists()


@pytest.mark.parametrize("existing", ["seat", "history", "event"])
def test_no_reseed(candidate, existing):
    page, review, _ = candidate
    if existing == "seat":
        Seat.objects.create(pk=1, policy=review.pin, suspended=True)
    elif existing == "history":
        Decision.objects.create(policy=review.pin, revision=1, operation="logout", transaction="f" * 64)
    else:
        Registration.objects.create(policy=review.pin, role="student", day="2026-01-01", event="e" * 64)
    before = list(Seat.objects.values()), list(Decision.objects.values()), list(Registration.objects.values())
    with patch.object(setup, "_check_role"), pytest.raises(PermissionDenied):
        setup.prepare_seat(page, review)
    assert before == (list(Seat.objects.values()), list(Decision.objects.values()), list(Registration.objects.values()))


def test_withdrawal_rolls_back_both_records(candidate, monkeypatch):
    page, review, permit = candidate
    create = Decision.objects.create

    def withdraw(**kwargs):
        result = create(**kwargs)
        permit["hold"] = True
        return result

    monkeypatch.setattr(Decision.objects, "create", withdraw)
    with patch.object(setup, "_check_role"), pytest.raises(PermissionDenied):
        setup.prepare_seat(page, review)
    assert not Seat.objects.exists() and not Decision.objects.exists()
