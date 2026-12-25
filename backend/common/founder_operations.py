"""Read-only, highest-trust projections. Never infer payment from attendance."""
import json
import shutil
from datetime import timedelta, timezone
from pathlib import Path
from uuid import UUID

from django.conf import settings
from django.db.models import OuterRef, Q, Subquery
from django.db.models.functions import Coalesce
from django.http import Http404
from django.utils.dateparse import parse_datetime
from django.utils.timezone import localdate
from rest_framework.exceptions import PermissionDenied

from apps.audit.models import AuditLog
from apps.notifications.models import EmailDelivery
from apps.organizations.models import Organization
from apps.profiles.booking_models import scheduled
from apps.profiles.classroom_models import AttendanceConfirmation, LessonFinding
from apps.profiles.english_offers import published
from apps.profiles.models import InstructorProfile, LearnerLanguageProfile
from apps.users.models import User
from apps.users.staff_access import highest
from apps.verification.models import VerificationRequest
from common.permission_service import PermissionService


def authorized(user):
    return (highest(user) and user.role != "internal" and user.is_email_verified
            and PermissionService.is_platform_admin(user))


def controlled_accounts():
    """Exclusions only, never a source of grants. Test identities may live on another installation."""
    raw = settings.FOUNDER_CONTROLLED_ACCOUNTS
    if not isinstance(raw, str) or not raw.lstrip().startswith("{") or len(raw) > 512:
        return None
    try:
        pairs = json.loads(raw, object_pairs_hook=list)
        roles = dict(pairs)
        required = {"super_admin", "platform_admin", "instructor"}
        if set(roles) not in (required, required | {"student", "recruiter"}) or len(pairs) != len(roles):
            return None
        ids = {UUID(value): role for role, value in roles.items() if isinstance(value, str)}
    except (TypeError, ValueError):
        return None
    if len(ids) != len(roles) or dict(User.objects.filter(pk__in=ids).values_list("pk", "role")) != ids:
        return None
    return frozenset(ids)


def customer_counts(now):
    """Fixed aggregates only. Keep the unfiltered administrative ledger and its drill-downs intact."""
    from django.db.models import Count
    internal = controlled_accounts()
    if not internal:
        return None
    filters = people(now)
    customers = User.objects.exclude(pk__in=internal).filter(role__in=("student", "instructor", "recruiter"))
    values = customers.aggregate(
        learners=Count("pk", filter=Q(role="student", is_active=True)),
        instructors=Count("pk", filter=Q(role="instructor", is_active=True)),
        recruiters=Count("pk", filter=Q(role="recruiter", is_active=True)),
        **{key: Count("pk", filter=filters[key]) for key in ("today", "week", "month", "english_learners")},
    )
    values["organizations"] = Organization.objects.exclude(owner_id__in=internal).count()
    values["completed"] = lessons(now, True).exclude(learner_id__in=internal).count()
    return values


def people(now):
    day = now.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    try:
        offers = published("en").values("instructor__user_id")
    except Http404:
        offers = User.objects.none().values("pk")
    return {
        "students": Q(role="student"),
        "active": Q(is_active=True),
        "unverified": Q(is_active=True, is_email_verified=False),
        "today": Q(created_at__range=(day, now)),
        "week": Q(created_at__range=(day - timedelta(days=day.weekday()), now)),
        "month": Q(created_at__range=(day.replace(day=1), now)),
        "english_learners": Q(is_active=True, role="student", pk__in=(
            LearnerLanguageProfile.objects.filter(language_id="en").values("user_id"))),
        "english_teachers": Q(pk__in=offers),
    }


def lessons(now, completed=False):
    rows = scheduled().filter(offer__language_id="en")
    if not completed:
        return rows
    # The same corrected outcome and current schedule as the attendance screen.
    review = AttendanceConfirmation.objects.filter(
        booking_id=OuterRef("pk"), correction__isnull=True, local_qa=False)
    finding = LessonFinding.objects.filter(
        booking_id=OuterRef("pk"), scheduled_start=OuterRef("begins"))
    return rows.filter(status__in=("confirmed", "completed"), finishes__lte=now).annotate(
        decision=Coalesce(Subquery(review.values("outcome")[:1]),
                          Subquery(finding.values("outcome")[:1])),
    ).filter(decision="attended")


def readiness(now):
    # A trusted exporter supplies only a heartbeat, never an archive, path or key.
    backup, at = "unknown", None
    source = getattr(settings, "PHOTO_BACKUP_HEARTBEAT", "")
    if source:
        try:
            with Path(source).open("rb") as fh:
                payload = fh.read(1025)
            if len(payload) > 1024:
                raise ValueError("Oversized heartbeat")
            data = json.loads(payload)
            if data["status"] == "failed":
                backup = "failed"
            elif data["status"] == "verified":
                instant = parse_datetime(data["snapshot"])
                if instant and instant.tzinfo and instant <= now:
                    at = instant
                    backup = "verified" if now - instant < timedelta(hours=6) else "stale"
        except (OSError, ValueError, KeyError, TypeError, OverflowError):
            pass
    free = total = None
    try:
        capacity = shutil.disk_usage(settings.MEDIA_ROOT)
        free, total = capacity.free, capacity.total
    except (OSError, TypeError):
        pass
    return dict(backup=backup, snapshot=at, free=free, total=total)


def signals(now):
    return AuditLog.objects.filter(created_at__range=(now - timedelta(hours=24), now)).filter(
        Q(action__in=["failed_login", "rate_limit_exceeded"]) | Q(metadata__severity__in=["critical", "high"]))


def overview(user, now):
    if not authorized(user):
        return None
    from apps.notifications.founder import registration_status
    from django.db.models import Count
    numbers = User.objects.aggregate(**{
        key: Count("pk", filter=condition) for key, condition in people(now).items()
    })
    pending = VerificationRequest.objects.filter(status__in=["submitted", "under_review"])
    if PermissionService.can_manage_verification(user):
        numbers["pending_accounts"] = pending.count()
        numbers["pending_instructors"] = pending.filter(subject_type="instructor").count()
    verified = InstructorProfile.objects.filter(
        user__is_active=True, user__role="instructor", verification_status="verified",
    ).filter(Q(verified_until=None) | Q(verified_until__gte=localdate(now)))
    try:
        offers = published("en").count()
    except Http404:
        offers = None
    bookings = lessons(now).aggregate(
        trials=Count("pk"), free_trials=Count("pk", filter=Q(price=0)),
        paid_trials=Count("pk", filter=Q(price__gt=0)),
        upcoming=Count("pk", filter=Q(status="confirmed", begins__gt=now)),
    )
    return dict(**numbers, **bookings, customers=customer_counts(now),
                registration_alerts=registration_status(user, now),
                verified_instructors=verified.count(), published_offers=offers,
                completed=lessons(now, True).count(),
                alert_failures=EmailDelivery.objects.filter(operator_event__isnull=False, recipient=user,
                                                           status="failed").count(),
                incidents=signals(now).count(), **readiness(now))


def records(user, kind, q, page, now):
    if not authorized(user):
        raise PermissionDenied()
    offset = (page - 1) * 12
    if kind == "alert_failures":
        rows = EmailDelivery.objects.filter(operator_event__isnull=False, recipient=user,
                                            status="failed", subject__icontains=q).order_by("-created_at", "-pk")
        items = [dict(id=row.pk, name=row.subject, kind="Delivery review", created=row.created_at,
                      status="failed") for row in rows[offset:offset + 12]]
    elif kind in ("trials", "completed"):
        rows = lessons(now, kind == "completed").filter(teacher_name__icontains=q).order_by("-begins", "-pk")
        items = [dict(id=row.pk, name=row.teacher_name, kind="English trial", created=row.begins,
                      status="attended" if kind == "completed" else row.status)
                 for row in rows[offset:offset + 12]]
    elif kind == "incidents":
        rows = signals(now).filter(action__icontains=q).order_by("-created_at", "-pk")
        items = [dict(id=row.pk, name=row.action, kind="Security signal", created=row.created_at,
                      status="recorded") for row in rows.only("pk", "action", "created_at")[offset:offset + 12]]
    else:
        return None
    return dict(total=rows.count(), as_of=now, results=items)
