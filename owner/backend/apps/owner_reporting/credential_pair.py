"""Candidate adapter for a private reporting database. Not registered by the live app."""
from contextlib import contextmanager
from secrets import compare_digest

from django.db import connection, transaction
from django.db.models.signals import post_save

from apps.owner_reporting import runtime
from apps.owner_reporting.models import Decision
from apps.owner_reporting.proofs import active_policy, require


def check_role(cursor, expected):
    require(connection.vendor == "postgresql" and connection.in_atomic_block)
    cursor.execute("SELECT current_database(), current_user, session_user")
    require(cursor.fetchone() == ("tc_owner_reporting", expected, expected))


@contextmanager
def capture_enrollment(authority, expected_pin):
    """Only on the dedicated enrollment worker, for the lifetime of its request handler."""
    def save(sender, instance, created, using, raw, **kwargs):
        if instance.operation != "enroll":
            return
        require(using == "default" and not raw and created and instance.revision == 1)
        policy = active_policy()
        require(instance.policy == policy.pin and compare_digest(expected_pin, policy.pin))
        # A valid background snapshot is not proof of a paired HTTP request.
        grant = authority.identity(policy.pin)
        require(grant[1] == "enrollment" and runtime._grant.get() == grant)
        with connection.cursor() as cursor:
            check_role(cursor, "tc_owner_enroll")
            cursor.execute(
                "INSERT INTO owner_custody.enrolled_pair "
                "(seat_id, policy_pin, enrollment_tx, first_public, second_public) "
                "VALUES (1, %s, %s, %s, %s)",
                [policy.pin, instance.transaction, *policy.credentials])
            require(cursor.rowcount == 1 and authority.identity(policy.pin) == grant)

    post_save.connect(save, sender=Decision, weak=False)
    try:
        yield
    finally:
        post_save.disconnect(save, sender=Decision)


@transaction.atomic
def restore_policy(authority, expected_pin, trusted_fields, client):
    """The database supplies only credential bytes, never the expected policy or owner."""
    require("credentials" not in trusted_fields)
    grant = authority.identity(expected_pin)
    require(grant[1] in ("pair-reporting", "reporting"))
    with connection.cursor() as cursor:
        check_role(cursor, "tc_owner_runtime")
        cursor.execute("""
            SELECT p.first_public, p.second_public
              FROM owner_custody.enrolled_pair p
              JOIN public.owner_reporting_seat s ON s.id=p.seat_id AND s.policy=p.policy_pin
              JOIN public.owner_reporting_decision d
                ON d."transaction"=p.enrollment_tx AND d.policy=p.policy_pin
             WHERE p.seat_id=1 AND p.policy_pin=%s AND s.activated IS NOT NULL
               AND NOT s.suspended AND s.revision >= 1
               AND d.operation='enroll' AND d.revision=1
        """, [expected_pin])
        row = cursor.fetchone()
        require(row is not None)
    policy = runtime.policy_from(dict(trusted_fields, credentials=[bytes(item).hex() for item in row]), client)
    require(compare_digest(policy.pin, expected_pin) and authority.identity(expected_pin) == grant)
    return policy
