"""Local configuration and queue inspection, not a mail probe or an access grant."""
import json
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError
from django.db.models import Count, Q
from django.utils import timezone
from django_celery_beat.models import PeriodicTask

from apps.notifications.founder import registration_route, registration_status
from apps.notifications.models import EmailDelivery
from apps.notifications.registration_destination import separate_destination
from common.controller_conflicts import controlled_accounts
from common.core_security import held

JOB = "founder-operational-alerts"
TASK = "tasks.email.check_founder_alerts"


def scheduler_recent(now):
    # Beat records a dispatch, not worker execution or inbox receipt.
    jobs = PeriodicTask.objects.filter(enabled=True, task=TASK)
    expected = Q(
        name=JOB, one_off=False, interval__every=300, interval__period="seconds",
        crontab__isnull=True, solar__isnull=True, clocked__isnull=True,
        start_time__isnull=True, expires__isnull=True, args="[]", kwargs="{}",
        last_run_at__range=(now - timedelta(minutes=15), now), total_run_count__gt=0,
    )
    counts = jobs.aggregate(active=Count("pk"), recent=Count("pk", filter=expected))
    return counts["active"] == counts["recent"] == 1


def inspect_alerts():
    now = timezone.now()
    on_hold = held()
    separate = separate_destination()
    if separate:
        configured = bool(settings.FOUNDER_REGISTRATION_GRANT_ID and settings.FOUNDER_REGISTRATION_VERIFY_KEY)
    else:
        configured = bool(settings.FOUNDER_ALERT_USER_ID and settings.FOUNDER_ALERT_EMAIL.strip())
    roster = controlled_accounts()
    actor, _, _ = registration_route(roster)
    status = registration_status(actor, now) if actor else None
    schedule = settings.CELERY_BEAT_SCHEDULE.get(JOB, {})
    smtp = bool(
        settings.EMAIL_BACKEND == "django.core.mail.backends.smtp.EmailBackend"
        and settings.EMAIL_HOST == "smtp.gmail.com" and settings.EMAIL_PORT == 587
        and settings.EMAIL_USE_TLS and not settings.EMAIL_USE_SSL
        and settings.EMAIL_HOST_USER.strip() and settings.EMAIL_HOST_PASSWORD.strip()
        and settings.FRONTEND_URL.rstrip("/") in {"https://tcareerjobs.com", "https://www.tcareerjobs.com"}
    )
    # Do not dump the registration status object: its choices include edit tokens.
    choices = {row["role"]: row["enabled"] for row in status["choices"]} if status else None
    queue = EmailDelivery.objects.filter(
        template_key="founder_alert", operator_event__startswith="registration:",
    ).aggregate(
        waiting=Count("pk", filter=Q(status__in=["pending", "retrying"])),
        stalled=Count("pk", filter=Q(status__in=["pending", "retrying"], updated_at__lt=now - timedelta(minutes=15))),
        failed=Count("pk", filter=Q(status="failed")),
    )
    checks = {
        "privilege_hold_clear": not on_hold,
        "recipient_configured": configured,
        "roster_matches": bool(roster),
        "registration_preferences_accessible": status is not None,
        "smtp_settings_present": smtp,
        "scheduler_configured": schedule.get("task") == TASK and schedule.get("schedule") == 300
        and settings.CELERY_BEAT_SCHEDULER == "django_celery_beat.schedulers:DatabaseScheduler"
        and "tasks.email" in settings.CELERY_IMPORTS and not settings.CELERY_TASK_ALWAYS_EAGER,
        "single_recent_beat_dispatch": scheduler_recent(now),
        "queue_clear_of_failures": not (queue["failed"] or queue["stalled"]),
    }
    return {"checks": checks, "opt_ins": choices, "registration_queue": queue,
            "destination_mode": "separate" if separate else "account",
            "delivery_verified": False, "scope": "inspection_only"}


class Command(BaseCommand):
    help = "Inspect founder registration alerts without sending email, changing preferences or granting access."

    def handle(self, *args, **options):
        try:
            report = inspect_alerts()
        except DatabaseError:
            raise CommandError("Founder alert inspection unavailable. Check the schema and runtime access.") from None
        self.stdout.write(json.dumps(report, sort_keys=True))
        if not all(report["checks"].values()):
            raise CommandError("Founder alert configuration requires review.")
