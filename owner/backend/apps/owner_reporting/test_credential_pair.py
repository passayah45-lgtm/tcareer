"""Transactional PostgreSQL checks in the existing isolated owner CI database."""
import os
from pathlib import Path
from unittest.mock import Mock

import pytest
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, ProgrammingError, connection, transaction

from apps.owner_reporting import credential_pair, runtime
from apps.owner_reporting.models import Decision, Seat
from apps.owner_reporting.test_service import lab  # noqa: F401


def install_test_schema(cursor):
    cfg = connection.settings_dict
    assert connection.vendor == "postgresql" and cfg["NAME"] == "test_owner_candidate"
    assert os.environ.get("OWNER_ISOLATED_CI") == "1"
    assert (cfg["USER"] == "tc_drill" and cfg["HOST"] == "127.0.0.1"
            and str(cfg["PORT"]) == os.environ["TCAREER_DRILL_PORT"]) or (
        os.environ.get("GITHUB_ACTIONS") == "true" and cfg["USER"] == "tcareer_test_user"
        and cfg["HOST"] == "localhost" and str(cfg["PORT"]) == "5432")
    assert connection.in_atomic_block
    cursor.execute("CREATE ROLE tc_owner_enroll NOLOGIN")
    cursor.execute("CREATE ROLE tc_owner_runtime NOLOGIN")
    cursor.execute("CREATE ROLE tc_owner_notice_worker NOLOGIN")
    cursor.execute(Path(__file__).with_name("credential_pair.sql").read_text("ascii"))


@pytest.fixture
def schema(db):
    # No cluster logins or permanent schema changes. Flush is not a DDL rollback.
    with transaction.atomic(), connection.cursor() as cursor:
        install_test_schema(cursor)
        yield cursor
        transaction.set_rollback(True)


def test_missing_capture_rejects_activation(schema):
    Seat.objects.create(pk=1, policy="a"*64)
    with pytest.raises(IntegrityError), transaction.atomic():
        schema.execute("UPDATE owner_reporting_seat SET activated=now()")
        schema.execute("SET CONSTRAINTS activated_requires_pair IMMEDIATE")
    assert Seat.objects.get().activated is None


def test_pair_role_isolation(schema):
    for role, expected in (("tc_owner_enroll", ["INSERT"]), ("tc_owner_runtime", ["SELECT"]),
                           ("tc_owner_notice_worker", [])):
        allowed = []
        for op in ("INSERT", "SELECT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER"):
            schema.execute("SELECT has_table_privilege(%s,'owner_custody.enrolled_pair',%s)", [role, op])
            if schema.fetchone()[0]:
                allowed.append(op)
        assert allowed == expected
    with pytest.raises(PermissionDenied):
        credential_pair.check_role(schema, "tc_owner_runtime")


def test_pair_is_insert_only_and_seat_bound(schema, lab):
    pin = lab.policy.pin
    assert Seat.objects.get(pk=1).policy == pin
    Decision.objects.create(policy=pin, operation="enroll", revision=1, transaction="a"*64)
    schema.execute("GRANT SELECT, UPDATE ON owner_reporting_seat TO tc_owner_enroll, tc_owner_runtime")
    schema.execute("SET LOCAL ROLE tc_owner_enroll")
    query = "INSERT INTO owner_custody.enrolled_pair VALUES (1, %s, %s, %s, %s)"
    params = [pin, "a"*64, *lab.policy.credentials]
    schema.execute(query, params)
    with pytest.raises(IntegrityError), transaction.atomic():
        schema.execute(query, params)
    schema.execute("UPDATE owner_reporting_seat SET activated=now(), revision=1")
    schema.execute("SET CONSTRAINTS activated_requires_pair IMMEDIATE")
    with pytest.raises(ProgrammingError), transaction.atomic():
        schema.execute("SELECT * FROM owner_custody.enrolled_pair")
    schema.execute("SET LOCAL ROLE tc_owner_runtime")
    schema.execute("SELECT first_public, second_public FROM owner_custody.enrolled_pair")
    assert tuple(map(bytes, schema.fetchone())) == lab.policy.credentials
    for statement in ("UPDATE owner_reporting_seat SET activated=NULL",
                      "UPDATE owner_reporting_seat SET policy='changed'",
                      "DELETE FROM owner_custody.enrolled_pair"):
        with pytest.raises(ProgrammingError), transaction.atomic():
            schema.execute(statement)
    schema.execute("RESET ROLE")


def test_unpaired_snapshot_cannot_persist(schema, lab):
    authority = Mock()
    authority.identity.return_value = (lab.policy.pin, "enrollment", "a"*64, 99)
    assert runtime._grant.get() is None
    with credential_pair.capture_enrollment(authority, lab.policy.pin):
        with pytest.raises(PermissionDenied), transaction.atomic():
            Decision.objects.create(policy=lab.policy.pin, operation="enroll", revision=1, transaction="b"*64)
    assert not Decision.objects.exists()
