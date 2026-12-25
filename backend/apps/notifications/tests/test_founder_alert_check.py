import json
from datetime import timedelta
from importlib import import_module
from io import StringIO
from unittest.mock import patch

import pytest
from django.apps import apps
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import OperationalError, connection, transaction
from django.db.migrations.exceptions import IrreversibleError
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from django_celery_beat.models import IntervalSchedule, PeriodicTask

from apps.notifications.founder import change_registration, registration_status
from apps.notifications.models import EmailDelivery, FounderRegistrationChoice
from apps.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(settings):
    user = UserFactory(role="super_admin", is_staff=True, is_superuser=True, is_verified=True, is_email_verified=True)
    settings.CORE_PRIVILEGE_HOLD = False
    settings.FOUNDER_ALERT_USER_ID = str(user.pk)
    settings.FOUNDER_ALERT_EMAIL = user.email
    settings.FOUNDER_CONTROLLED_ACCOUNTS = json.dumps({
        "super_admin": str(user.pk), "instructor": str(UserFactory(role="instructor").pk),
        "platform_admin": str(UserFactory(role="platform_admin").pk),
    })
    settings.EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    settings.EMAIL_HOST, settings.EMAIL_PORT = "smtp.gmail.com", 587
    settings.EMAIL_USE_TLS, settings.EMAIL_USE_SSL = True, False
    settings.EMAIL_HOST_USER, settings.EMAIL_HOST_PASSWORD = "sender@example.test", "synthetic-only"
    settings.FRONTEND_URL = "https://tcareerjobs.com"
    settings.CELERY_TASK_ALWAYS_EAGER = False
    settings.CELERY_BEAT_SCHEDULER = "django_celery_beat.schedulers:DatabaseScheduler"
    settings.CELERY_IMPORTS = ("tasks.email",)
    settings.CELERY_BEAT_SCHEDULE = {
        "founder-operational-alerts": {"task": "tasks.email.check_founder_alerts", "schedule": 300.0},
    }
    PeriodicTask.objects.create(
        name="founder-operational-alerts", task="tasks.email.check_founder_alerts",
        interval=IntervalSchedule.objects.create(every=300, period="seconds"),
        last_run_at=timezone.now() - timedelta(minutes=4), total_run_count=1,
    )
    return user


def inspect(blocked=False):
    out = StringIO()
    with patch("django.core.mail.get_connection") as smtp, patch("apps.notifications.founder.dispatch") as dispatch:
        with CaptureQueriesContext(connection) as queries:
            if blocked:
                with pytest.raises(CommandError, match="requires review"):
                    call_command("check_founder_alerts", stdout=out)
            else:
                call_command("check_founder_alerts", stdout=out)
        assert all(q["sql"].lstrip().upper().startswith("SELECT") for q in queries)
        smtp.assert_not_called()
        dispatch.assert_not_called()
    return json.loads(out.getvalue())


def test_reports_opt_ins_without_tokens_or_addresses(owner, settings):
    initial = inspect()
    assert initial["opt_ins"] == {"student": False, "instructor": False, "recruiter": False}
    choice = registration_status(owner, timezone.now())["choices"][0]
    change_registration(owner, {**choice, "enabled": True})
    result = inspect()
    assert result["opt_ins"][choice["role"]] is True
    assert result["delivery_verified"] is False
    raw = json.dumps(result)
    for secret in [owner.email, str(owner.pk), "version", settings.EMAIL_HOST_USER, settings.EMAIL_HOST_PASSWORD]:
        assert secret not in raw


@pytest.mark.parametrize("withdraw", [False, True])
def test_rollback_preserves_opt_in_and_withdrawal_during_hold(owner, settings, withdraw):
    # Exercise the first reverse operation, never the destructive schema operation.
    migration = import_module("apps.notifications.migrations.0017_founder_registration_choice").Migration
    guard = migration.operations[-1].reverse_code
    with transaction.atomic():
        guard(apps, connection.schema_editor())

    def student_choice():
        choices = registration_status(owner, timezone.now())["choices"]
        return next(row for row in choices if row["role"] == "student")

    change_registration(owner, {**student_choice(), "enabled": True})
    if withdraw:
        change_registration(owner, {**student_choice(), "enabled": False})
    choices = FounderRegistrationChoice.objects.filter(owner=owner, role="student")
    saved = choices.values("enabled", "revision", "scope").get()
    assert saved["enabled"] == (not withdraw)
    settings.CORE_PRIVILEGE_HOLD = True
    assert inspect(blocked=True)["opt_ins"] is None
    with pytest.raises(IrreversibleError, match="Retain registration choices"), transaction.atomic():
        guard(apps, connection.schema_editor())
    assert choices.values("enabled", "revision", "scope").get() == saved
    settings.CORE_PRIVILEGE_HOLD = False
    assert inspect()["opt_ins"]["student"] == saved["enabled"]
    assert not EmailDelivery.objects.filter(template_key="founder_alert").exists()


@pytest.mark.parametrize("setting,value,check", [
    ("CORE_PRIVILEGE_HOLD", True, "privilege_hold_clear"),
    ("FOUNDER_ALERT_EMAIL", "other@example.test", "roster_matches"),
    ("FOUNDER_CONTROLLED_ACCOUNTS", "{}", "roster_matches"),
    ("EMAIL_USE_TLS", False, "smtp_settings_present"),
    ("EMAIL_BACKEND", "django.core.mail.backends.locmem.EmailBackend", "smtp_settings_present"),
    ("CELERY_BEAT_SCHEDULE", {}, "scheduler_configured"),
    ("CELERY_BEAT_SCHEDULER", "other", "scheduler_configured"),
    ("CELERY_IMPORTS", (), "scheduler_configured"),
    ("CELERY_TASK_ALWAYS_EAGER", True, "scheduler_configured"),
])
def test_missing_controls_block_inspection(owner, settings, setting, value, check):
    setattr(settings, setting, value)
    result = inspect(blocked=True)
    assert result["checks"][check] is False
    if not result["checks"]["roster_matches"] or setting == "CORE_PRIVILEGE_HOLD":
        assert result["opt_ins"] is None


@pytest.mark.parametrize("problem", ["missing", "disabled", "duplicate", "late", "future", "never", "wrong_interval"])
def test_settings_alone_do_not_prove_scheduling(owner, problem):
    jobs = PeriodicTask.objects.filter(name="founder-operational-alerts")
    if problem == "missing":
        jobs.delete()
    elif problem == "disabled":
        jobs.update(enabled=False)
    elif problem == "duplicate":
        job = jobs.get()
        PeriodicTask.objects.create(name="unexpected", task=job.task, interval=job.interval)
    elif problem in ("late", "future"):
        jobs.update(last_run_at=timezone.now() + timedelta(minutes=-16 if problem == "late" else 1))
    elif problem == "never":
        jobs.update(total_run_count=0)
    else:
        jobs.update(interval=IntervalSchedule.objects.create(every=300, period="minutes"))
    result = inspect(blocked=True)
    assert result["checks"]["scheduler_configured"]
    assert not result["checks"]["single_recent_beat_dispatch"]
    assert not result["delivery_verified"]


def test_uncertain_and_stalled_deliveries_are_not_retried(owner):
    for state in ["retrying", "failed"]:
        row = EmailDelivery.objects.create(recipient=owner, operator_event="registration:" + state,
                                           template_key="founder_alert", status=state, body="private-body")
        EmailDelivery.objects.filter(pk=row.pk).update(updated_at=timezone.now() - timedelta(minutes=16))
    result = inspect(blocked=True)
    assert result["registration_queue"] == {"waiting": 1, "stalled": 1, "failed": 1}
    assert "private-body" not in json.dumps(result)


def test_database_error_does_not_echo_private_details(owner):
    with patch("apps.notifications.management.commands.check_founder_alerts.controlled_accounts",
               side_effect=OperationalError(owner.email)):
        with pytest.raises(CommandError, match="inspection unavailable") as exc:
            call_command("check_founder_alerts")
    assert owner.email not in str(exc.value)
