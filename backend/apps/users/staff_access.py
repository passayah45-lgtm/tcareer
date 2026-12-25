"""Appointment queries for PermissionService. No write-through to User.role, groups or is_staff."""
from django.contrib.auth.models import Permission
from django.conf import settings
from django.db.models import Case, Exists, OuterRef, Q, When
from .staff_catalog import TITLES
from .staff_models import StaffAppointment, StaffIdentityDecision


def highest(user):
    return bool(user.is_authenticated and user.is_active and user.is_staff and user.is_superuser and user.is_verified)


def protected_accounts():
    """Targets protected by Django account administration, not a new grant."""
    from .models import User
    return User.objects.filter(
        Q(is_superuser=True) | Q(is_staff=True) | Q(role__in=("admin", "platform_admin", "super_admin"))
        | Q(staff_appointments__state__in=("invited", "active", "suspended"))
    ).distinct()


def in_term():
    from django.utils import timezone
    now = timezone.now()
    return (Q(starts_at=None) | Q(starts_at__lte=now)) & (Q(ends_at=None) | Q(ends_at__gt=now))


def appointments(user):
    if not user.is_authenticated or not user.is_active:return StaffAppointment.objects.none()
    rows = StaffAppointment.objects.filter(in_term(),holder=user,state="active",department__archived=False)
    if user.role == "internal":
        # The neutral classification was introduced after the legacy cutover.
        return rows.filter(source="appointment", accepted_at__isnull=False)
    return rows


def pending_invitations(user):
    from django.utils import timezone
    from rest_framework.exceptions import APIException
    from .staff_models import StaffRequest
    from .lifecycle import NEW_POST, validate_offer
    from .governance import may_manage
    if not verified(user):
        return StaffAppointment.objects.none()
    now = timezone.now()
    approved = StaffRequest.objects.filter(kind__in=NEW_POST,state="approved").values("appointment_id")
    rows = StaffAppointment.objects.filter(Q(ends_at=None) | Q(ends_at__gt=now),
        Q(pk__in=approved) | Q(role__in=[k for k,t in TITLES.items() if t.status=="reserved"],requests=None),
        holder=user,state="invited",source="appointment",department__archived=False,invite_until__gt=now)
    # Project the same current issuer, approver and predecessor checks as review,
    # without issuing a challenge or changing a pending appointment.
    eligible = []
    for post in rows.select_related("issuer", "holder", "department"):
        if not post.issuer or not may_manage(post.issuer, user, post.department_id, post.role, post.pathway):
            continue
        try:
            validate_offer(post)
        except APIException as exc:
            if exc.status_code not in (403, 409):
                raise
            continue
        eligible.append(post.pk)
    return rows.filter(pk__in=eligible)


# UUIDs stabilize display only; they cannot tell us which decision happened last.
IDENTITY_ORDER = (
    "-created_at",
    Case(When(status="revoked", then=0), When(status="rejected", then=1), default=2),
    "-pk",
)


def identity_decisions(holder_id):
    """Use the same scoped decision for direct checks and correlated leader queries."""
    scoped = StaffIdentityDecision.objects.filter(local_qa=bool(getattr(settings, "CLASSROOM_LOCAL", False)))
    peers = scoped.filter(holder_id=OuterRef("holder_id"), created_at=OuterRef("created_at")).exclude(
        pk=OuterRef("pk")
    )
    # Keep ambiguous history visible, but never fall back to an earlier approval.
    return scoped.filter(holder_id=holder_id).annotate(
        unambiguous_approval=Q(status="verified") & ~Exists(peers)
    ).order_by(*IDENTITY_ORDER)


def identity(user):
    return identity_decisions(user.pk).first()


def verified(user):
    if not user.is_active or not user.is_email_verified:return False
    decision=identity(user)
    return bool(decision and decision.unambiguous_approval)


def editorial_scopes(user, *, legacy_only=False):
    from apps.profiles.academics import PERMISSIONS
    result={k:set() for k in PERMISSIONS}
    if not user.is_authenticated or not user.is_active:return result
    if user.is_superuser and user.is_staff and user.role != "internal":return {k:{""} for k in PERMISSIONS}
    rows=appointments(user).filter(department_id="academic",role__in=("academic_author","academic_reviewer","academic_publisher"))
    rows=list(rows.values_list("role","pathway","source"))
    grants=set()
    approved=not legacy_only and any(s=="appointment" for _,_,s in rows) and verified(user)
    if user.is_staff and any(source=="legacy" for _,_,source in rows):
        grants=set(Permission.objects.filter(Q(user=user)|Q(group__user=user),content_type__app_label="profiles",
            codename__in=[p.partition(".")[2] for p in PERMISSIONS.values()]).values_list("codename",flat=True))
    for role,path,source in rows:
        capability=TITLES[role].capabilities[0]
        if (source=="legacy" and capability.partition(".")[2] in grants) or (source=="appointment" and approved):
            result[next(k for k,v in PERMISSIONS.items() if v==capability)].add(path)
    return result
