import json
from datetime import datetime, timedelta, timezone as tz
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.core import mail
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.audit.models import AuditLog
from apps.notifications.founder import change_registration, deliver, monitor, registration, registration_status
from apps.notifications.models import EmailDelivery, EmailDeliveryService, FounderRegistrationChoice
from apps.organizations.models import Organization
from apps.profiles.test_teaching_calendar import calendar_offer_fixture  # noqa: F401
from apps.users.tests.factories import UserFactory
from apps.users.models import User
from common.founder_operations import readiness

pytestmark = pytest.mark.django_db


@pytest.fixture
def founder(settings):
    user = UserFactory(is_active=True, is_staff=True, is_superuser=True, is_verified=True,
                       is_email_verified=True, role="admin")
    settings.FOUNDER_ALERT_USER_ID = str(user.pk)
    settings.FOUNDER_ALERT_EMAIL = user.email
    return user


@pytest.fixture
def controlled_roster(founder, settings):
    founder.role = "super_admin"
    founder.save(update_fields=["role"])
    accounts = {"super_admin": str(founder.pk)}
    for role in ("platform_admin", "instructor", "student", "recruiter"):
        accounts[role] = str(UserFactory(role=role).pk)
    settings.FOUNDER_CONTROLLED_ACCOUNTS = json.dumps(accounts)
    return accounts


@pytest.fixture
def roster(founder, controlled_roster):
    # Existing delivery tests exercise all three opt-ins, through the same audited service.
    for choice in registration_status(founder, timezone.now())["choices"]:
        change_registration(founder, {**choice, "enabled": True})
    return controlled_roster


def alerts():
    return EmailDelivery.objects.filter(operator_event__isnull=False)


def test_schema_rollback_preserves_operator_event_history(founder, roster):
    from importlib import import_module
    from django.apps import apps
    from django.db import connection
    from django.db.migrations.exceptions import IrreversibleError

    guard = import_module("apps.notifications.migrations.0016_operator_event").protect_event_history
    editor = connection.schema_editor()
    guard(apps, editor)
    registration(UserFactory(role="student"), "email")
    item = alerts().get()
    for state in ("pending", "retrying", "sent", "failed", "cancelled"):
        alerts().filter(pk=item.pk).update(status=state)
        with pytest.raises(IrreversibleError):
            guard(apps, editor)
        assert alerts().get().operator_event == item.operator_event


def test_controlled_users_never_count_as_customer_registrations(founder, roster):
    for user in User.objects.all():
        registration(user, "email")
    assert not alerts().exists()
    customer = UserFactory(role="recruiter")
    UserFactory(role="recruiter")
    UserFactory(role="student")
    UserFactory(role="instructor")
    for owner, slug in ((customer, "customer"), (User.objects.get(pk=roster["recruiter"]), "test")):
        Organization.objects.create(name=slug, slug=slug, organization_type="company",
                                    owner=owner, created_by=owner)
    data = panel(founder, view="overview").data
    assert data["registered"] == 9 and data["organizations"] == 2
    assert data["founder"]["customers"] == dict(learners=1, instructors=1, recruiters=2, organizations=1,
                                                today=4, week=4, month=4, english_learners=0, completed=0)


@pytest.mark.parametrize("corrupt", ["", "null", "{}", "[]", "duplicate", "drift", "late_binding"])
def test_registration_rechecks_exclusions_before_sending(founder, roster, settings, corrupt):
    customer = UserFactory(role="student")
    registration(customer, "Google")
    pending = alerts().get()
    if corrupt == "drift":
        User.objects.filter(pk=roster["instructor"]).update(role="student")
    elif corrupt == "duplicate":
        settings.FOUNDER_CONTROLLED_ACCOUNTS = json.dumps(dict(roster, student=roster["recruiter"]))
    elif corrupt == "late_binding":
        settings.FOUNDER_CONTROLLED_ACCOUNTS = json.dumps(dict(roster, student=str(customer.pk)))
    else:
        settings.FOUNDER_CONTROLLED_ACCOUNTS = corrupt
    deliver(pending.pk)
    assert alerts().get().status == "cancelled" and not mail.outbox
    if corrupt != "late_binding":
        assert panel(founder, view="overview").data["founder"]["customers"] is None


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("channel", ["email", "Google"])
@pytest.mark.parametrize("role", ["student", "instructor", "recruiter"])
def test_only_real_creations(role, channel, founder, google_token, roster):
    client = APIClient()
    if channel == "Google":
        url = reverse("users:google-auth")
        payload = {"id_token": google_token(), "role": role}
    else:
        url = "/api/v1/auth/register/"
        payload = dict(email="fresh@example.test", full_name="Example Account", role=role,
                       password="Private-test-Only708!", password_confirm="Private-test-Only708!")
    assert client.post(url, payload, format="json").status_code == 201
    assert client.post(url, payload, format="json").status_code == (200 if channel == "Google" else 400)
    item = alerts().get()
    assert item.recipient == founder and item.status == "sent"
    deliver(item.pk)
    notices = [m for m in mail.outbox if m.to == [founder.email]]
    assert len(notices) == 1 and channel in notices[0].body
    assert "http" not in notices[0].body and "account=" not in notices[0].body
    assert payload.get("email", "google@example.com") not in notices[0].body
    assert item.operator_event.split(":")[1] not in notices[0].body


@pytest.mark.django_db(transaction=True)
def test_google_role_choice_only_counts_completed_registration(founder, google_token, roster):
    client = APIClient()
    url = reverse("users:google-auth")
    identity = {"id_token": google_token()}

    def totals():
        customers = panel(founder, view="overview").data["founder"]["customers"]
        return customers["learners"], customers["instructors"], customers["recruiters"]

    assert totals() == (0, 0, 0)
    assert client.post(url, identity, format="json").json()["data"] == {"role_required": True}
    assert client.post(url, {**identity, "role": "super_admin"}, format="json").status_code == 400
    assert totals() == (0, 0, 0)
    assert not alerts().exists()
    assert not any(founder.email in message.to for message in mail.outbox)

    assert client.post(url, {**identity, "role": "instructor"}, format="json").status_code == 201
    assert client.post(url, {**identity, "role": "student"}, format="json").status_code == 200
    assert totals() == (0, 1, 0)
    teacher = User.objects.get(email="google@example.com")
    event = alerts().get()
    assert event.operator_event == f"registration:{teacher.pk}" and event.status == "sent"
    notices = [message for message in mail.outbox if founder.email in message.to]
    assert len(notices) == 1 and "instructor" in notices[0].subject


def test_link_not_registration(founder, google_token, roster):
    UserFactory(email="google@example.com", is_email_verified=True, role="student")
    assert APIClient().post(reverse("users:google-auth"), {"id_token": google_token()},
                            format="json").status_code == 200
    assert not alerts().exists()


@pytest.mark.django_db(transaction=True)
def test_worker_recovers_committed_registration_and_honours_withdrawal(
    founder, controlled_roster, google_token, settings,
):
    from time import monotonic, sleep
    from celery.contrib.testing.worker import start_worker
    from tasks.celery import app
    from tasks.email import check_founder_alerts, deliver_founder_alert

    assert settings.EMAIL_BACKEND == "django.core.mail.backends.locmem.EmailBackend"
    assert app.conf.broker_url == "memory://" and app.conf.result_backend == "cache+memory://"
    for choice in preferences(founder)["choices"]:
        if choice["role"] in {"student", "instructor"}:
            assert edit(founder, choice, enabled=True).status_code == 200

    # Both registrations commit while the producer cannot reach the broker.
    with patch.object(deliver_founder_alert, "delay", side_effect=ConnectionError) as unavailable:
        identity = {"id_token": google_token(), "role": "instructor"}
        response = APIClient().post(reverse("users:google-auth"), identity, format="json")
        assert response.status_code == 201
        registration(UserFactory(role="student"), "email")
        assert unavailable.call_count == 2
    assert alerts().filter(status="pending").count() == 2
    assert not any(founder.email in m.to for m in mail.outbox)
    student = next(c for c in preferences(founder)["choices"] if c["role"] == "student")
    assert edit(founder, student, enabled=False).status_code == 200

    # Run the production sweep and delivery tasks, isolating unrelated incident notices.
    settings.CELERY_TASK_ALWAYS_EAGER = False
    assert not app.conf.task_always_eager
    with patch("apps.notifications.founder.monitor"), start_worker(app, pool="solo", perform_ping_check=False):
        check_founder_alerts.delay()
        deadline = monotonic() + 10
        while monotonic() < deadline and alerts().filter(status__in=["pending", "retrying"]).exists():
            sleep(.1)

    assert alerts().get(status="cancelled").metadata["role"] == "student"
    sent = alerts().get(status="sent")
    assert sent.metadata["role"] == "instructor"
    history = preferences(founder)["history"]
    assert history["accepted"] == history["cancelled"] == 1
    assert history["failed"] == history["pending"] == 0
    notices = [m for m in mail.outbox if founder.email in m.to]
    assert len(notices) == 1 and notices[0].to == [founder.email]
    notice = notices[0].subject + notices[0].body
    assert "instructor" in notice and "Google" in notice
    assert "google@example.com" not in notice and sent.operator_event.split(":")[1] not in notice


def test_outbox_rollback_revoke_and_reread(founder, roster):
    actor = UserFactory(role="student")
    with transaction.atomic():
        registration(actor, "email")
        transaction.set_rollback(True)
    assert not alerts().exists()
    registration(actor, "email")
    registration(actor, "email")
    item = alerts().get()
    founder.is_superuser = False
    founder.save()
    deliver(item.pk)
    assert alerts().get().status == "cancelled" and not mail.outbox


@pytest.mark.parametrize("missing_storage", [False, True])
def test_worker_interruption_requires_manual_review(founder, roster, settings, missing_storage):
    from tasks.email import check_founder_alerts

    settings.PHOTO_BACKUP_HEARTBEAT = ""
    registration(UserFactory(role="student"), "email")
    item = alerts().get()
    alerts().filter(pk=item.pk).update(status="retrying", updated_at=timezone.now() - timedelta(minutes=16))
    # A fresh checkout may have no media directory. Its separate capacity
    # notice must not be mistaken for a retry of an ambiguous registration.
    storage = {"free": None if missing_storage else 32 * 1024**3, "backup": "unknown"}
    with patch("apps.notifications.founder.readiness", return_value=storage), \
            patch("tasks.email.deliver_founder_alert.delay") as retry:
        check_founder_alerts.run()
        check_founder_alerts.run()
        if missing_storage:
            warning = alerts().get(operator_event__startswith="incident:capacity:")
            assert warning.pk != item.pk
            retry.assert_called_once_with(str(warning.pk))
        else:
            retry.assert_not_called()
    assert alerts().filter(operator_event__startswith="registration:").count() == 1
    item.refresh_from_db()
    assert item.status == "failed" and item.failed_at
    assert panel(founder, view="overview").data["founder"]["alert_failures"] == 1
    assert not mail.outbox


@pytest.mark.parametrize("stage", ["connect", "connect_error", "sent"])
def test_expired_claim_never_reopens_or_overrides_manual_review(founder, roster, stage):
    from tasks.email import check_founder_alerts

    registration(UserFactory(role="instructor"), "Google")
    item = alerts().get()

    def retire():
        alerts().filter(pk=item.pk).update(updated_at=timezone.now() - timedelta(minutes=16))
        check_founder_alerts.run()
        if stage == "connect_error":
            raise ConnectionError
        return 1

    with patch("apps.notifications.founder.monitor"), patch("django.core.mail.get_connection") as connect, \
            patch("django.core.mail.EmailMessage.send") as send, patch("tasks.email.deliver_founder_alert.delay") as retry:
        if stage == "sent":
            send.side_effect = retire
        else:
            connect.return_value.__enter__.side_effect = retire
        deliver(item.pk)
        deliver(item.pk)
        check_founder_alerts.run()
        retry.assert_not_called()
        assert send.call_count == (1 if stage == "sent" else 0)
    item.refresh_from_db()
    assert item.status == "failed" and item.failed_at and not item.sent_at
    assert item.last_error == "Check uncertain handoff before manual action."
    assert preferences(founder)["history"]["failed"] == 1


def test_connection_failures_stop_at_three_without_handoff(founder, roster):
    registration(UserFactory(role="student"), "email")
    item = alerts().get()
    with patch("django.core.mail.get_connection", side_effect=ConnectionError) as connect:
        for _ in range(4):
            deliver(item.pk)
    item.refresh_from_db()
    assert connect.call_count == item.retry_count == 3
    assert item.status == "failed" and item.failed_at and not mail.outbox


def test_no_retry_after_uncertain_handoff(founder, roster):
    registration(UserFactory(role="student"), "email")
    item = alerts().get()
    with patch("django.core.mail.EmailMessage.send", side_effect=TimeoutError) as send:
        deliver(item.pk)
        deliver(item.pk)
        EmailDeliveryService.retry_failed()
        assert send.call_count == 1
    assert alerts().get().status == "failed"


def panel(user, **params):
    client = APIClient()
    client.force_authenticate(user=user)
    return client.get(reverse("platform-management-dashboard"), params, secure=True)


def edit(user, choice, **changes):
    client = APIClient()
    client.force_authenticate(user=user)
    return client.put(reverse("founder-registration-alerts"), {**choice, **changes}, format="json", secure=True)


def preferences(user):
    return panel(user, view="overview").data["founder"]["registration_alerts"]


def test_sole_owner_can_select_registrations_without_another_account_deciding(founder, controlled_roster):
    initial = preferences(founder)
    assert not any(row["enabled"] for row in initial["choices"])
    registration(UserFactory(role="student"), "email")
    assert not alerts().exists()
    student = initial["choices"][0]
    assert edit(founder, student, enabled=True).status_code == 200
    assert edit(founder, student, enabled=True).status_code == 400
    assert AuditLog.objects.filter(actor=founder, action="founder.registration.student").count() == 1
    for role in ("student", "instructor", "recruiter"):
        registration(UserFactory(role=role), "Google")
    item = alerts().get()
    assert preferences(founder)["history"]["pending"] == 1
    deliver(item.pk)
    status = preferences(founder)
    assert status["history"]["accepted"] == 1 and status["history"]["last_sent"]
    assert [row["enabled"] for row in status["choices"]] == [True, False, False]
    assert founder.email not in str(status) and len(mail.outbox) == 1


def test_pause_and_resume_does_not_replay_old_events(founder, roster):
    registration(UserFactory(role="student"), "email")
    registration(UserFactory(role="instructor"), "Google")
    assert edit(founder, preferences(founder)["choices"][0], enabled=False).status_code == 200
    assert edit(founder, preferences(founder)["choices"][0], enabled=True).status_code == 200
    for item in alerts():
        deliver(item.pk)
    assert alerts().get(status="cancelled").metadata["role"] == "student"
    assert alerts().get(status="sent").metadata["role"] == "instructor"
    assert len(mail.outbox) == 1


def test_registration_authority_is_not_delegated_or_redirectable(founder, controlled_roster, settings):
    choice = preferences(founder)["choices"][0]
    assert edit(None, choice, enabled=True).status_code in (401, 403)
    for user in [User.objects.get(pk=pk) for pk in controlled_roster.values() if pk != str(founder.pk)] + [
        UserFactory(role="super_admin", is_staff=True, is_superuser=True, is_verified=True, is_email_verified=True)
    ]:
        assert edit(user, choice, enabled=True).status_code == 403
    for payload in (dict(email="other@example.test"), dict(role="security"), dict(role="instructor"),
                    dict(enabled="false"), dict(role=[]), dict(owner=str(founder.pk))):
        assert edit(founder, choice, **payload).status_code == 400
    settings.CORE_PRIVILEGE_HOLD = True
    assert edit(founder, choice, enabled=True).status_code == 403
    settings.CORE_PRIVILEGE_HOLD = False
    User.objects.filter(pk=founder.pk).update(is_superuser=False)
    assert edit(founder, choice, enabled=True).status_code == 403
    assert not FounderRegistrationChoice.objects.exists()


def test_no_preference_change_without_audit(founder, controlled_roster):
    choice = preferences(founder)["choices"][0]
    with patch("common.audit.AuditService.record", return_value=None):
        assert edit(founder, choice, enabled=True).status_code == 503
    assert not FounderRegistrationChoice.objects.exists()


@pytest.mark.parametrize("mismatch", ["instructor", "platform_admin", "missing_id", "missing_address",
                                      "address_drift", "email_unverified"])
def test_misbound_founder_stops_decisions_and_registration_handoff(founder, roster, settings, mismatch):
    from common.controller_conflicts import excluded_reviewers

    applicant = UserFactory(role="student")
    assert excluded_reviewers(applicant.pk) == {applicant.pk}
    choice = preferences(founder)["choices"][0]
    registration(applicant, "Google")
    pending = alerts().get()
    if mismatch in ("instructor", "platform_admin"):
        settings.FOUNDER_ALERT_USER_ID = roster[mismatch]
        settings.FOUNDER_ALERT_EMAIL = User.objects.get(pk=roster[mismatch]).email
    elif mismatch == "missing_id":
        settings.FOUNDER_ALERT_USER_ID = ""
    elif mismatch == "missing_address":
        settings.FOUNDER_ALERT_EMAIL = ""
    elif mismatch == "address_drift":
        settings.FOUNDER_ALERT_EMAIL = applicant.email
    else:
        User.objects.filter(pk=founder.pk).update(is_email_verified=False)
    assert excluded_reviewers(applicant.pk) is None
    assert edit(founder, choice, enabled=False).status_code == 403
    registration(UserFactory(role="instructor"), "email")
    with patch("django.core.mail.get_connection") as connection:
        deliver(pending.pk)
        connection.assert_not_called()
    assert alerts().get().status == "cancelled"


def test_change_during_connection_cancels_handoff(founder, roster):
    registration(UserFactory(role="student"), "email")
    choice = preferences(founder)["choices"][0]
    with patch("django.core.mail.get_connection") as connect, patch("django.core.mail.EmailMessage.send") as send:
        connect.return_value.__enter__.side_effect = lambda: change_registration(founder, {**choice, "enabled": False})
        deliver(alerts().get().pk)
        send.assert_not_called()
    assert alerts().get().status == "cancelled"


def test_metrics_match_records_including_utc_boundaries(founder):
    # Wednesday: midnight today, Monday and month start are all distinct.
    now = datetime(2026, 12, 16, 12, tzinfo=tz.utc)
    agency = UserFactory(role="recruiter", is_active=True)
    Organization.objects.create(name="Example", slug="example", organization_type="company",
                                owner=agency, created_by=agency)
    dates = [
        (founder, now - timedelta(days=16)),
        (agency, now.replace(day=1, hour=0)),
        (UserFactory(role="student", is_active=False), now.replace(day=14, hour=0)),
        (UserFactory(role="student", is_active=True), now.replace(hour=0)),
        (UserFactory(role="instructor", is_active=True), now),
        (UserFactory(role="recruiter", is_active=True), now + timedelta(seconds=1)),
    ]
    for account, instant in dates:
        User.objects.filter(pk=account.pk).update(created_at=instant)
    with patch("common.control_center.timezone.now", return_value=now):
        data = panel(founder, view="overview").data
        totals = {**data, **data["founder"]}
        assert totals["registered"] == 6
        for key, count in dict(learners=1, students=2, instructors=1, recruiters=2,
                               organizations=1, active=5, inactive=1, today=2, week=3, month=4).items():
            assert totals[key] == count, key
            assert panel(founder, view="records", group=key).data["total"] == count, key


def test_failure_without_timestamp_and_low_capacity_alert_once(founder, settings, tmp_path):
    source = settings.PHOTO_BACKUP_HEARTBEAT = tmp_path / "heartbeat"
    source.write_text('{"status":"failed"}')
    now = timezone.now()
    assert readiness(now)["backup"] == "failed"
    with patch("common.founder_operations.shutil.disk_usage", return_value=SimpleNamespace(
            free=1024, total=30 * 1024**3)):
        monitor()
        monitor()
    for kind in ("backup", "capacity"):
        assert alerts().filter(operator_event__startswith=f"incident:{kind}:").count() == 1
    source.write_text('{"status":"verified","snapshot":"' + now.isoformat() + '"}' + " " * 1100)
    assert readiness(now)["backup"] == "unknown"


def test_dashboard_and_guards(founder, settings):
    pupil = UserFactory(role="student", is_email_verified=False)
    user = UserFactory(role="platform_admin", is_staff=True)
    assert panel(pupil, view="overview").status_code == 403
    assert panel(user, view="overview").data["founder"] is None
    assert panel(user, view="records", group="trials").status_code == 403
    assert panel(user, view="records", account=str(pupil.pk)).status_code == 403
    assert panel(founder, view="records", account=str(pupil.pk)).data["total"] == 1
    d = panel(founder, view="overview").data["founder"]
    assert d["students"] == 1 and d["today"] == 3 and d["unverified"] >= 1
    for key in ("today", "week", "month", "students", "active", "english_teachers",
                "english_learners", "unverified", "trials", "completed", "incidents"):
        assert panel(founder, view="records", group=key).data["total"] == d[key]
    settings.CORE_PRIVILEGE_HOLD = True
    assert panel(founder, view="overview").status_code == 403
    registration(pupil, "email")
    assert not alerts().exists()


def test_held_super_admin_cannot_read_records_or_receive_queued_alert(founder, settings, roster):
    founder.role = "super_admin"
    founder.last_login = timezone.now()
    founder.save(update_fields=["role", "last_login"])
    registration(UserFactory(role="instructor"), "Google")
    pending = alerts().get(status="pending")

    settings.CORE_PRIVILEGE_HOLD = True
    assert panel(founder, view="overview").status_code == 403
    for group in ("users", "english_learners", "trials", "alert_failures"):
        assert panel(founder, view="records", group=group).status_code == 403
    for role in ("student", "instructor", "recruiter"):
        for method in ("Google", "email"):
            registration(UserFactory(role=role), method)
    with patch("django.core.mail.get_connection") as connect:
        deliver(pending.pk)
        deliver(pending.pk)
        connect.assert_not_called()
    assert alerts().get().status == "cancelled" and not mail.outbox


def test_hold_during_connection_prevents_alert_handoff(founder, settings, roster):
    registration(UserFactory(role="student"), "email")
    pending = alerts().get(status="pending")
    with patch("django.core.mail.get_connection") as connect, patch("django.core.mail.EmailMessage.send") as send:
        connect.return_value.__enter__.side_effect = lambda: setattr(settings, "CORE_PRIVILEGE_HOLD", True)
        deliver(pending.pk)
        connect.return_value.__enter__.assert_called_once()
        send.assert_not_called()
    assert alerts().get().status == "cancelled" and not mail.outbox


def test_incident_dedup_and_heartbeat(founder, tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    settings.PHOTO_BACKUP_HEARTBEAT = tmp_path / "status.json"
    now = timezone.now()
    settings.PHOTO_BACKUP_HEARTBEAT.write_text('{"status":"verified","snapshot":"' + now.isoformat() + '"}')
    assert readiness(now)["backup"] == "verified"
    assert readiness(now + timedelta(hours=6))["backup"] == "stale"
    assert readiness(now - timedelta(hours=1))["backup"] == "unknown"
    settings.PHOTO_BACKUP_HEARTBEAT.write_text("error")
    AuditLog.objects.create(action="test", target_type="test", metadata={"severity":"critical"})
    monitor()
    monitor()
    assert alerts().filter(operator_event__startswith="incident:security:").count() == 1
    assert alerts().filter(operator_event__startswith="incident:backup:").count() == 1


def test_marketplace_counts_follow_current_verification_and_schedule(founder, offer):
    from apps.profiles.booking_models import TrialBooking
    start = timezone.now() + timedelta(days=1)
    before = panel(founder, view="overview").data["founder"]
    assert before["verified_instructors"] >= 1
    assert before["published_offers"] >= 1
    row = TrialBooking.objects.create(
        instructor=offer.instructor, learner=UserFactory(role="student"), offer=offer, teacher_name="Test",
        start=start, end=start+timedelta(minutes=30), minutes=30, price=0, currency="USD",
        teacher_timezone="UTC", learner_timezone="UTC", offer_revision=offer.revision)
    after = panel(founder, view="overview").data["founder"]
    assert after["free_trials"] == before["free_trials"] + 1
    assert after["paid_trials"] == before["paid_trials"] == 0
    assert after["upcoming"] == before["upcoming"] + 1
    TrialBooking.objects.filter(pk=row.pk).update(status="cancelled")
    offer.instructor.verified_until = timezone.localdate() - timedelta(days=1)
    offer.instructor.save(update_fields=["verified_until"])
    final = panel(founder, view="overview").data["founder"]
    assert final["free_trials"] == after["free_trials"]
    assert final["upcoming"] == before["upcoming"]
    assert final["verified_instructors"] == before["verified_instructors"] - 1
    assert final["published_offers"] == before["published_offers"] - 1


def test_finished_trial_needs_evidence_and_correction_wins(founder, offer):
    from apps.profiles.booking_models import TrialBooking
    from apps.profiles.classroom_models import AttendanceConfirmation, LessonFinding
    start = timezone.now() - timedelta(hours=3)
    row = TrialBooking.objects.create(
        instructor=offer.instructor, learner=UserFactory(role="student"), offer=offer, teacher_name="Test",
        start=start, end=start+timedelta(minutes=30), minutes=30, price=0, currency="USD",
        teacher_timezone="UTC", learner_timezone="UTC", offer_revision=offer.revision)
    assert panel(founder, view="overview").data["founder"]["completed"] == 0
    LessonFinding.objects.create(booking=row, scheduled_start=start, policy_percent=75, outcome="attended")
    assert panel(founder, view="records", group="completed").data["total"] == 1
    original = AttendanceConfirmation.objects.create(
        booking=row, teacher=offer.instructor.user, client_id=uuid4(), outcome="attended", local_qa=False)
    AttendanceConfirmation.objects.create(
        booking=row, teacher=offer.instructor.user, client_id=uuid4(), previous=original,
        is_correction=True, outcome="not_held", local_qa=False)
    assert panel(founder, view="overview").data["founder"]["completed"] == 0
    assert panel(founder, view="records", group="completed").data["total"] == 0


def test_failed_connection_can_retry_without_resending(founder, roster):
    registration(UserFactory(role="instructor"), "email")
    item = alerts().get()
    with patch("django.core.mail.get_connection", side_effect=ConnectionError):
        deliver(item.pk)
    assert alerts().get().status == "pending"
    deliver(item.pk)
    deliver(item.pk)
    assert len(mail.outbox) == 1 and alerts().get().status == "sent"


def test_disabled_or_changed_mailbox(founder, settings, roster):
    student = UserFactory(role="student", is_email_verified=True)
    settings.FOUNDER_ALERT_EMAIL = student.email
    registration(student, "email")
    assert not alerts().exists()
    settings.FOUNDER_ALERT_EMAIL = founder.email
    registration(student, "email")
    settings.FOUNDER_ALERT_EMAIL = student.email
    deliver(alerts().get().pk)
    assert not mail.outbox and alerts().get().status == "cancelled"


@pytest.mark.django_db(transaction=True)
def test_failed_login_audit_and_throttle(settings, monkeypatch):
    from common.throttles import AuthRateThrottle
    from django.core.cache import cache
    monkeypatch.setitem(AuthRateThrottle.THROTTLE_RATES, "auth", "2/minute")
    cache.clear()
    client = APIClient()
    url = reverse("users:login")
    email = "denied@example.test"
    try:
        def attempt():
            return client.post(url, {"email":email, "password":"wrong"}, format="json",
                               REMOTE_ADDR="192.0.2.71").status_code
        assert attempt() == 401
        assert attempt() == 401
        assert attempt() == 429
        events = AuditLog.objects.filter(action="failed_login")
        assert events.count() == 2
        assert AuditLog.objects.filter(action="rate_limit_exceeded").count() == 1
        assert not events.filter(target_id=email).exists()
    finally:
        cache.clear()
