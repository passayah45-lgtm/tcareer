"""Transactional operator mail. Never persist the configured destination in the outbox."""
import logging
import re
from datetime import timedelta, timezone as utc
from uuid import UUID, uuid4

from django.conf import settings
from django.core import mail
from django.db import transaction
from django.db.models import Count, Max, Q
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.audit.models import AuditLog
from apps.users.models import User
from common.audit import AuditService
from common.controller_conflicts import controlled_accounts
from common.core_security import held
from common.founder_operations import authorized, readiness
from .models import EmailDelivery, FounderRegistrationChoice, OwnerRegistrationEvent
from .registration_destination import separate_destination, verified_destination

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


def enqueue(actor, key, subject, message, route, *, choice=None):
    metadata = {"route": route}
    if choice and separate_destination():
        # Legacy workers require bound_email and must not send these to the login address.
        metadata["bound_registration"] = choice.scope
    else:
        metadata["bound_email"] = binding(actor)
    if choice:
        metadata.update(role=choice.role, revision=str(choice.revision))
    entry, created = EmailDelivery.objects.get_or_create(operator_event=key, defaults={
        "recipient": actor, "recipient_email": "", "template_key": "founder_alert",
        "subject": "T-Career | " + subject, "body": message,
        "metadata": metadata,
    })
    if created:
        transaction.on_commit(lambda: dispatch(entry.pk))


def binding(actor):
    return salted_hmac("founder-alert", actor.email.casefold(), algorithm="sha256").hexdigest()


def registration_route(internal):
    """Resolve authorization and destination together; never accept a client-supplied address."""
    if not internal or held():
        return None, None, None
    separate = separate_destination()
    if separate:
        proof = verified_destination()
        if not proof:
            return None, None, None
        owner, address, grant = proof
        if owner not in internal:
            return None, None, None
        actor = User.objects.filter(pk=owner, role="super_admin").first()
        if not actor or not authorized(actor):
            return None, None, None
        local, _, domain = actor.email.casefold().partition("@")
        if (domain in ("gmail.com", "googlemail.com")
                and local.partition("+")[0].replace(".", "") == address.partition("@")[0]):
            return None, None, None
    else:
        actor = recipient()
        address = settings.FOUNDER_ALERT_EMAIL.strip()
    if not actor or actor.role != "super_admin" or actor.pk not in internal:
        return None, None, None
    data = [str(actor.pk), binding(actor), *sorted(map(str, internal))]
    if separate:
        data.extend(["separate-v1", settings.FOUNDER_REGISTRATION_VERIFY_KEY, grant, address])
    scope = salted_hmac("founder-registration-v1", ":".join(data), algorithm="sha256").hexdigest()
    return actor, scope, address


def version(scope, role, choice):
    value = f"{scope}:{role}:{choice.revision if choice else 'new'}"
    return salted_hmac("founder-registration-edit", value, algorithm="sha256").hexdigest()


def registration_status(user, now):
    actor, scope, _ = registration_route(controlled_accounts())
    if not scope or actor.pk != user.pk:
        return None
    rows = {row.role: row for row in FounderRegistrationChoice.objects.filter(owner=actor)}
    choices = []
    for role in ROLES:
        choice = rows.get(role)
        choices.append(dict(role=role, enabled=bool(choice and choice.scope == scope and choice.enabled),
                            version=version(scope, role, choice)))
    history = EmailDelivery.objects.filter(
        recipient=actor, operator_event__startswith="registration:",
        created_at__range=(now - timedelta(days=7), now),
    ).aggregate(
        accepted=Count("pk", filter=Q(status="sent")),
        pending=Count("pk", filter=Q(status__in=["pending", "retrying"])),
        failed=Count("pk", filter=Q(status="failed")),
        cancelled=Count("pk", filter=Q(status="cancelled")),
        last_sent=Max("sent_at", filter=Q(status="sent")),
    )
    return dict(history=history, choices=choices)


@transaction.atomic
def change_registration(user, data):
    # Serialize first use as well as later edits. The UI cannot choose a recipient.
    locked = User.objects.select_for_update().filter(pk=user.pk).first()
    actor, scope, _ = registration_route(controlled_accounts())
    if not locked or not scope or actor.pk != locked.pk:
        raise PermissionDenied()
    if (type(data) is not dict or set(data) != {"role", "enabled", "version"}
            or not isinstance(data["role"], str) or data["role"] not in ROLES
            or type(data["enabled"]) is not bool or not isinstance(data["version"], str)):
        raise ValidationError("Invalid registration preference.")
    role = data["role"]
    choice = FounderRegistrationChoice.objects.select_for_update().filter(owner=actor, role=role).first()
    if not constant_time_compare(data["version"], version(scope, role, choice)):
        raise ValidationError("Registration settings changed. Refresh and try again.")
    previous = bool(choice and choice.scope == scope and choice.enabled)
    if previous == data["enabled"]:
        return
    if choice is None:
        choice = FounderRegistrationChoice(owner=actor, role=role)
    choice.scope, choice.enabled, choice.revision = scope, data["enabled"], uuid4()
    choice.save()
    AuditService.required(actor=actor, target=choice, action="founder.registration." + role,
                          previous=previous, result=choice.enabled, source="founder registration preferences")


def registration(account, method):
    if account.role not in ROLES or method not in ("email", "Google"):
        return
    internal = controlled_accounts()
    pin = getattr(settings, "OWNER_REGISTRATION_SOURCE_PIN", "")
    if pin != "":
        # Exclusive opt-in. Never fall back to a staff address on invalid configuration.
        if (not isinstance(pin, str) or not re.fullmatch("[0-9a-f]{64}", pin)
                or held() or not internal or account.pk in internal
                or account.is_staff or account.is_superuser or not account.is_active
                or separate_destination() or not transaction.get_connection().in_atomic_block):
            return
        event = salted_hmac("owner-registration-event-v1", str(account.pk), algorithm="sha256").hexdigest()
        OwnerRegistrationEvent.objects.get_or_create(event=event, defaults={
            "policy": pin, "role": account.role, "occurred": account.created_at,
        })
        return
    actor, scope, _ = registration_route(internal)
    if not scope or account.pk in internal:
        return
    choice = FounderRegistrationChoice.objects.filter(
        owner=actor, scope=scope, role=account.role, enabled=True).first()
    if choice:
        enqueue(actor, "registration:" + str(account.pk), "New " + ROLES[account.role] + " account",
                f"Registration via {method} at {account.created_at.astimezone(utc.utc):%Y-%m-%d %H:%M UTC}.",
                "", choice=choice)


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


def delivery_address(entry):
    registration_event = entry.operator_event.startswith("registration:")
    if registration_event:
        internal = controlled_accounts()
        actor, scope, address = registration_route(internal)
    else:
        actor = recipient()
        address = settings.FOUNDER_ALERT_EMAIL.strip()
    if not actor or actor.pk != entry.recipient_id:
        return None
    if registration_event and separate_destination():
        if "bound_email" in entry.metadata or entry.metadata.get("bound_registration") != scope:
            return None
    elif "bound_registration" in entry.metadata or binding(actor) != entry.metadata.get("bound_email"):
        return None
    if registration_event:
        role = entry.metadata.get("role")
        if not scope or not isinstance(role, str) or role not in ROLES:
            return None
        try:
            subject = UUID(entry.operator_event.partition(":")[2])
            revision = UUID(str(entry.metadata.get("revision")))
        except ValueError:
            return None
        if (subject in internal or not User.objects.filter(pk=subject, role=role).exists()
                or not FounderRegistrationChoice.objects.filter(
                    owner=actor, scope=scope, role=role, revision=revision, enabled=True).exists()):
            return None
    return address


def deliver(pk):
    # Claim before opening SMTP. A crash after handoff is never replayed by a retry worker.
    with transaction.atomic():
        entry = EmailDelivery.objects.select_for_update().filter(
            pk=pk, operator_event__isnull=False, template_key="founder_alert", status="pending").first()
        if not entry:
            return
        if not delivery_address(entry):
            entry.status = "cancelled"
            entry.save(update_fields=["status", "updated_at"])
            return
        entry.status = "retrying"
        entry.save(update_fields=["status", "updated_at"])
    # The scheduler can retire a stalled claim while SMTP is connecting.
    # Never reopen a retired delivery or overwrite its manual-review status.
    claim = EmailDelivery.objects.filter(pk=pk, status="retrying", updated_at=entry.updated_at)
    local = settings.EMAIL_BACKEND == "django.core.mail.backends.locmem.EmailBackend"
    origin = settings.FRONTEND_URL.rstrip("/")
    if not local and not (settings.EMAIL_BACKEND == "django.core.mail.backends.smtp.EmailBackend"
                          and settings.EMAIL_HOST == "smtp.gmail.com" and settings.EMAIL_PORT == 587
                          and settings.EMAIL_USE_TLS and settings.EMAIL_HOST_USER
                          and settings.EMAIL_HOST_PASSWORD and origin in
                          {"https://www.tcareerjobs.com", "https://tcareerjobs.com"}):
        claim.update(status="failed", failed_at=timezone.now(), updated_at=timezone.now(),
                     last_error="Check protected sender configuration.")
        return
    attempted = False
    try:
        with mail.get_connection(timeout=15) as connection:
            address = delivery_address(entry)
            if not address:
                claim.update(status="cancelled", updated_at=timezone.now())
                return
            route = "" if entry.operator_event.startswith("registration:") else entry.metadata["route"]
            body = entry.body + ("\n\n" + origin + route if route else "")
            message = mail.EmailMessage(entry.subject, body,
                                        settings.DEFAULT_FROM_EMAIL, [address],
                                        connection=connection)
            if not claim.exists():
                return
            attempted = True
            if message.send() != 1:
                raise RuntimeError("No receipt")
    except Exception:
        now = timezone.now()
        if attempted:
            claim.update(status="failed", failed_at=now, updated_at=now,
                         last_error="Handoff uncertain. Check receipt before any manual action.")
        elif entry.retry_count + 1 >= 3:
            claim.update(status="failed", failed_at=now, updated_at=now, retry_count=entry.retry_count + 1,
                         last_error="SMTP connection unavailable.")
        else:
            claim.update(status="pending", updated_at=now, retry_count=entry.retry_count + 1)
        return
    now = timezone.now()
    claim.update(status="sent", sent_at=now, failed_at=None, last_error="", provider_message_id="", updated_at=now)
