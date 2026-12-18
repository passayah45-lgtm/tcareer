"""Transactional operator mail. Never persist the configured destination in the outbox."""
import logging
from datetime import timedelta, timezone as utc
from uuid import UUID

from django.conf import settings
from django.core import mail
from django.db import transaction
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.users.models import User
from common.founder_operations import authorized, controlled_accounts, readiness
from .models import EmailDelivery

logger = logging.getLogger(__name__)
ROLES = {"student": "student", "instructor": "instructor", "recruiter": "organisation"}
ALERTS = {
    "backup": "Check the encrypted photo backup and the last successful download.",
    "capacity": "Check media capacity before accepting more uploads.",
    "security": "Review recent sign-in failures and serious security events in the audit log.",
}


def recipient():
    address = settings.FOUNDER_ALERT_EMAIL.strip()
    if not address or not settings.FOUNDER_ALERT_USER_ID:
        return None
    try:
        pk = UUID(settings.FOUNDER_ALERT_USER_ID)
    except (TypeError, ValueError):
        return None
    actor = User.objects.filter(pk=pk, email__iexact=address).first()
    if actor and authorized(actor):
        return actor
    return None


def dispatch(pk):
    from tasks.email import deliver_founder_alert
    try:
        deliver_founder_alert.delay(str(pk))
    except Exception:
        # Beat recovers pending rows; broker messages must never contain a mailbox.
        logger.warning("founder_alert_queue_unavailable")


def enqueue(actor, key, subject, message, route):
    entry, created = EmailDelivery.objects.get_or_create(operator_event=key, defaults={
        "recipient": actor, "recipient_email": "", "template_key": "founder_alert",
        "subject": "T-Career | " + subject, "body": message,
        "metadata": {"route": route, "bound_email": binding(actor)},
    })
    if created:
        transaction.on_commit(lambda: dispatch(entry.pk))


def binding(actor):
    from django.utils.crypto import salted_hmac
    return salted_hmac("founder-alert", actor.email.casefold(), algorithm="sha256").hexdigest()


def registration(account, method):
    if account.role not in ROLES or method not in ("email", "Google"):
        return
    actor = recipient()
    internal = controlled_accounts() if actor else None
    if internal and actor.pk in internal and account.pk not in internal:
        enqueue(actor, "registration:" + str(account.pk), "New " + ROLES[account.role] + " account",
                f"Registration via {method} at {account.created_at.astimezone(utc.utc):%Y-%m-%d %H:%M UTC}.", "")


def monitor():
    actor = recipient()
    if not actor:
        return
    now = timezone.now()
    ops = readiness(now)
    recent = AuditLog.objects.filter(created_at__gte=now - timedelta(minutes=15))
    unhealthy = {
        "backup": bool(settings.PHOTO_BACKUP_HEARTBEAT and ops["backup"] != "verified"),
        "capacity": ops["free"] is None or ops["free"] < 18 * 1024 ** 3,
        "security": recent.filter(metadata__severity__in=["high", "critical"]).exists()
                    or recent.filter(action="failed_login").count() >= 20,
    }
    for kind, active in unhealthy.items():
        if not active:
            continue
        prefix = "incident:" + kind + ":"
        if EmailDelivery.objects.filter(operator_event__startswith=prefix,
                                        created_at__gt=now - timedelta(hours=24)).exists():
            continue
        enqueue(actor, prefix + now.date().isoformat(), "Review " + kind,
                ALERTS[kind], "/platform/dashboard" + ("?view=security" if kind == "security" else ""))


def allowed(entry):
    actor = recipient()
    if not actor or actor.pk != entry.recipient_id or binding(actor) != entry.metadata.get("bound_email"):
        return False
    if entry.operator_event.startswith("registration:"):
        internal = controlled_accounts()
        try:
            subject = UUID(entry.operator_event.partition(":")[2])
        except ValueError:
            return False
        return bool(internal and actor.pk in internal and subject not in internal
                    and User.objects.filter(pk=subject, role__in=ROLES).exists())
    return True


def deliver(pk):
    # Claim before opening SMTP. A crash after handoff is never replayed by a retry worker.
    with transaction.atomic():
        entry = EmailDelivery.objects.select_for_update().filter(
            pk=pk, operator_event__isnull=False, template_key="founder_alert", status="pending").first()
        if not entry:
            return
        if not allowed(entry):
            entry.status = "cancelled"
            entry.save(update_fields=["status", "updated_at"])
            return
        entry.status = "retrying"
        entry.save(update_fields=["status", "updated_at"])
    local = settings.EMAIL_BACKEND == "django.core.mail.backends.locmem.EmailBackend"
    origin = settings.FRONTEND_URL.rstrip("/")
    if not local and not (settings.EMAIL_BACKEND == "django.core.mail.backends.smtp.EmailBackend"
                          and settings.EMAIL_HOST == "smtp.gmail.com" and settings.EMAIL_PORT == 587
                          and settings.EMAIL_USE_TLS and settings.EMAIL_HOST_USER
                          and settings.EMAIL_HOST_PASSWORD and origin in
                          {"https://www.tcareerjobs.com", "https://tcareerjobs.com"}):
        entry.mark_failed("Check protected sender configuration.")
        return
    attempted = False
    try:
        with mail.get_connection(timeout=15) as connection:
            if not allowed(entry):
                entry.status = "cancelled"
                entry.save(update_fields=["status", "updated_at"])
                return
            route = "" if entry.operator_event.startswith("registration:") else entry.metadata["route"]
            body = entry.body + ("\n\n" + origin + route if route else "")
            message = mail.EmailMessage(entry.subject, body,
                                        settings.DEFAULT_FROM_EMAIL, [settings.FOUNDER_ALERT_EMAIL.strip()],
                                        connection=connection)
            attempted = True
            if message.send() != 1:
                raise RuntimeError("No receipt")
    except Exception:
        if attempted:
            entry.mark_failed("Handoff uncertain. Check receipt before any manual action.")
        else:
            entry.retry_count += 1
            if entry.retry_count >= 3:
                entry.save(update_fields=["retry_count"])
                entry.mark_failed("SMTP connection unavailable.")
            else:
                entry.status = "pending"
                entry.save(update_fields=["status", "retry_count", "updated_at"])
        return
    entry.mark_sent()
