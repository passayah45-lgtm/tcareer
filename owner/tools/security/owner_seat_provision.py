"""Supervisor only: prepare a dormant reporting seat, never a login or mail grant."""
import time

from django.conf import settings
from django.db import connection, transaction
from django.views.decorators.debug import sensitive_variables

from apps.owner_reporting import credential_pair, first_use, proofs, runtime
from apps.owner_reporting.held_handoff import Review, collect_held
from apps.owner_reporting.models import Decision, Registration, Seat
from apps.owner_reporting.proofs import require

AUTHORITY = "/run/tcareer-owner-provision"
PURPOSE = "prepare-reporting-seat-v1"


def _check_role(cursor):
    credential_pair.check_role(cursor, "tc_owner_provision")
    # A matching login name alone does not establish role separation. Require
    # constrained inserts and unobstructed visibility of any previous state.
    cursor.execute("""
        SELECT NOT (rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls)
           AND NOT EXISTS (SELECT 1 FROM pg_auth_members WHERE member = r.oid)
           AND NOT has_schema_privilege('public', 'CREATE')
           AND NOT has_schema_privilege('owner_custody', 'CREATE')
        FROM pg_roles r WHERE rolname = current_user
    """)
    require(cursor.fetchone() == (True,))
    for table, initial in (("public.owner_reporting_seat", True),
                           ("public.owner_reporting_decision", True),
                           ("public.owner_reporting_registration", False),
                           ("owner_custody.enrolled_pair", False)):
        cursor.execute("""
            SELECT row_security_active(%s::regclass),
                   has_any_column_privilege(%s, 'INSERT'),
                   has_any_column_privilege(%s, 'UPDATE,REFERENCES'),
                   has_table_privilege(%s, 'DELETE,TRUNCATE,TRIGGER')
        """, [table] * 4)
        require(cursor.fetchone() == (initial, initial, False, False))
        if initial:
            cursor.execute("""
                SELECT bool_or(polpermissive AND pg_get_expr(polqual, polrelid) = 'true'
                               AND (0 = ANY(polroles) OR current_user::regrole = ANY(polroles))),
                       bool_and(polpermissive)
                FROM pg_policy WHERE polrelid = %s::regclass AND polcmd IN ('*','r')
            """, [table])
            require(cursor.fetchone() == (True, True))
    cursor.execute("""
        SELECT has_column_privilege('owner_custody.enrolled_pair', 'first_public', 'SELECT'),
               has_column_privilege('owner_custody.enrolled_pair', 'second_public', 'SELECT')
    """)
    require(cursor.fetchone() == (False, False))


def _check(target, review, previous, source):
    require(settings.CORE_PRIVILEGE_HOLD is True and settings.OWNER_REPORTING_ENABLED is False
            and settings.OWNER_REGISTRATION_DELIVERY is False)
    first = runtime.read_snapshot(source)
    permit = runtime.read_snapshot(AUTHORITY)
    now = int(time.time())
    for state, purpose, extra, last in (
        (first, "first-use", {}, previous[0]),
        (permit, PURPOSE, {"release": target.release, "pin": review.pin}, previous[1]),
    ):
        require(type(state) is dict and type(state.get("checked")) is int
                and type(state.get("until")) is int and state.get("hold") is False)
        checked = state["checked"]
        require(state == dict(purpose=purpose, target=review.target, binding=review.binding,
                              until=review.until, checked=checked, hold=False, **extra))
        require(last <= checked <= now < checked + 30 and now < review.until
                and review.until <= min(target.valid_until, checked + 600))
    return first["checked"], permit["checked"]


@sensitive_variables()
def prepare_seat(page, review):
    """Consume the held handoff once. No caller-supplied grant or enabled settings."""
    target = page.registration.target
    held = collect_held(page, review)
    return _write_dormant(target, held, review, window=None)


@sensitive_variables()
def _write_dormant(target, held, review, *, window):
    def monitor():
        if window is not None:
            state = window.snapshot()
            require(state["binding"] == review.binding and state["target"] == review.target
                    and state["until"] == review.until and state["hold"] is False)

    require(type(target) is first_use.Target and type(review) is Review
            and target.reference == review.target and held["release"] == target.release
            and held["hold"] is True and held["enabled"] is False and held["pin"] == review.pin)
    monitor()
    source = first_use.AUTHORITY if window is None else "/run/tcareer-owner-provision-window"
    checked = _check(target, review, (0, 0), source)
    commitment = proofs.fingerprint(proofs.AUDIENCE, PURPOSE, target.release, review.target,
                                    review.binding, review.until, review.pin)
    with transaction.atomic(durable=True), connection.cursor() as cursor:
        cursor.execute("SET LOCAL search_path TO pg_catalog, public, pg_temp")
        cursor.execute("SET LOCAL lock_timeout TO '2s'")
        cursor.execute("SET LOCAL statement_timeout TO '5s'")
        _check_role(cursor)
        # Serialize first installation. Neither replay nor a missing seat after a
        # partial restore is permission to replace prior decisions.
        cursor.execute("SELECT pg_try_advisory_xact_lock(1789328401, 1)")
        require(cursor.fetchone() == (True,))
        require(not Seat.objects.exists() and not Decision.objects.exists()
                and not Registration.objects.exists())
        cursor.execute("SELECT EXISTS (SELECT 1 FROM owner_custody.enrolled_pair)")
        require(cursor.fetchone() == (False,))
        Seat.objects.create(pk=1, policy=review.pin)
        Decision.objects.create(policy=review.pin, revision=0, operation=PURPOSE, transaction=commitment)
        seat = Seat.objects.get(pk=1)
        require(seat.policy == review.pin and seat.revision == 0 and not seat.suspended
                and seat.activated is None and seat.pending == "" and seat.session == ""
                and seat.expires is None and seat.mailbox_until is None and seat.choices == {})
        _check(target, review, checked, source)
        monitor()
    return held
