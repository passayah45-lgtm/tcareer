"""Governance writes lock account rows in UUID order before appointments and audit."""
from datetime import timedelta
from uuid import uuid4
from secrets import compare_digest
from django.conf import settings
from django.core import signing
from django.db import connection, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.http import Http404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError
from common.audit import AuditService
from common.controller_conflicts import review_conflict
from common.english import conflict
from common.invitation_tokens import issue,digest
from .models import User
from .staff_access import highest,identity,verified,appointments
from .staff_catalog import TITLES
from .staff_models import StaffIdentityDecision,StaffAppointment,StaffDepartment

EDITORS=("academic_author","academic_reviewer","academic_publisher")
LEADS=("academic_director","platform_administrator")


def serialize_staff():
    # Serialize infrequent staff transitions before ordered account and post locks.
    if connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(603, 3)")


def accounts(*ids):
    serialize_staff()
    rows={u.pk:u for u in User.objects.select_for_update().filter(pk__in=set(ids)).order_by("pk")}
    if len(rows)!=len(set(ids)):raise Http404
    return [rows[k] for k in ids]


def managers(actor):
    if not verified(actor):return StaffAppointment.objects.none()
    return appointments(actor).filter(role__in=LEADS,source="appointment")


def visible(actor):
    rows=StaffAppointment.objects.select_related("holder","department","issuer")
    if highest(actor):return rows
    covered=Q(pk__in=[])
    for dept,path in managers(actor).values_list("department_id","pathway"):
        covered|=Q(department_id=dept,**({"pathway":path} if path else {}))
    return rows.filter(covered)


def may_manage(actor,holder,department,role,path,*,withdrawal=False):
    if actor.pk==holder.pk or TITLES.get(role) is None or role=="platform_super_admin":return False
    if not withdrawal and review_conflict(actor.pk, holder.pk):return False
    if highest(actor):return True
    if role not in EDITORS:return False
    from .lifecycle import delegated_roles
    if holder.is_superuser or holder.role in {"admin","platform_admin","super_admin"}:
        return False
    return any((not m.pathway or m.pathway==path) and role in delegated_roles(m) for m in managers(actor).filter(department_id=department))


def audit(actor,target,action,**fields):
    source = "highest" if highest(actor) else "invitation holder" if action == "accept" else "delegated appointment"
    AuditService.required(actor=actor,target=target,action="staff."+action,metadata=fields,source=source)


def describe(row):
    from .lifecycle import state_of, delegated_roles
    state=state_of(row)
    if state=="invited" and row.requests.filter(state="pending").exists():
        state="pending approval"
    from common.permission_service import PermissionService
    effective=[]
    if state=="active" and not row.department.archived and row.holder.is_active:
        if row.role in EDITORS:
            granted=PermissionService.editorial_scopes(row.holder)
            if row.pathway in granted[{"academic_author":"author","academic_reviewer":"review","academic_publisher":"publish"}[row.role]]:
                effective=list(TITLES[row.role].capabilities)
        elif verified(row.holder):effective=list(TITLES[row.role].capabilities)
    return dict(id=row.pk,name=row.holder.full_name,department=row.department_id,role=row.role,effective_permissions=effective,
                scope=row.pathway or ("English" if row.department_id=="academic" else "Department"),
                state=state,source=row.source,token=row.version,starts_at=row.starts_at,ends_at=row.ends_at,
                responsibility=row.responsibility,lead_id=row.reports_to_id,
                reports_to=row.reports_to.holder.full_name if row.reports_to_id else None,
                permissions=list(TITLES[row.role].capabilities),delegation=delegated_roles(row),
                needs_review=row.source=="legacy" and not verified(row.holder),
                appointed_by=row.issuer.full_name if row.issuer else None,appointed_at=row.created_at,accepted_at=row.accepted_at)


@transaction.atomic
def attest(actor,uid,status,method,remarks):
    actor,holder=accounts(actor.pk,uid)
    if not highest(actor) or actor.pk==holder.pk:raise PermissionDenied()
    if status!="revoked" and review_conflict(actor.pk, holder.pk):raise PermissionDenied()
    old=identity(holder)
    qa=bool(getattr(settings,"CLASSROOM_LOCAL",False))
    if status=="verified" and not holder.is_email_verified:raise ValidationError("Verify the email address first.")
    if method=="qa_fixture" and not qa:raise PermissionDenied()
    row=StaffIdentityDecision.objects.create(holder=holder,verifier=actor,status=status,method=method,remarks=remarks,local_qa=qa)
    audit(actor,row,"identity_"+status,holder=str(uid),previous=old.status if old else None,result=status,method=method,local_qa=qa)
    if status!="verified":
        for app in StaffAppointment.objects.select_for_update().filter(holder=holder,state__in=["active","invited"]).order_by("pk"):
            prior=app.state
            from .lifecycle import invalidate
            app.state="revoked" if prior=="invited" else "suspended"
            app.invite_digest="";app.version=uuid4();app.save()
            invalidate(actor,app,"Identity decision")
            audit(actor,app,"suspend",department=app.department_id,scope=app.pathway,previous=prior,result=app.state,reason="Identity decision")
    return row


@transaction.atomic
def invite(actor,uid,dept,role,path,delegation,*,kind="appoint",reason="Staff appointment",
           starts_at=None,ends_at=None,predecessor=None,responsibility="",reports_to=None):
    from .lifecycle import register, state_of, invalidate
    from apps.notifications.models import NotificationService, NotificationType
    actor,holder=accounts(actor.pk,uid)
    department=get_object_or_404(StaffDepartment.objects.select_for_update(),pk=dept,archived=False)
    if not may_manage(actor,holder,dept,role,path):raise PermissionDenied()
    title=TITLES[role]
    if ends_at and ends_at<=max(starts_at or timezone.now(),timezone.now()):
        raise ValidationError("Choose a future end after the start.")
    if role not in LEADS and kind=="acting":
        raise ValidationError("Choose an operational leadership role.")
    if kind in ("transfer","promote","demote","succession") and not predecessor:
        raise ValidationError("Choose the original appointment.")
    if title.department!=dept and role!="platform_administrator":raise ValidationError("Choose a role in this department.")
    if path and dept!="academic":raise ValidationError("Choose a department scope.")
    if delegation and (not highest(actor) or role not in LEADS or dept!="academic" or not set(delegation)<=set(EDITORS)):raise PermissionDenied()
    if not verified(holder):raise ValidationError("Verify this account before assigning a role.")
    existing=StaffAppointment.objects.select_for_update().filter(holder=holder,department=department,role=role,pathway=path).exclude(state__in=["expired","revoked"]).first()
    if existing:
        if state_of(existing)!="expired":conflict("appointment_exists","Review the existing appointment.")
        prior=existing.state
        existing.state="expired";existing.invite_digest="";existing.version=uuid4();existing.save()
        invalidate(actor,existing,"Appointment expired")
        audit(actor,existing,"expire",department=dept,scope=path,previous=prior,result="expired")
    row=StaffAppointment.objects.create(holder=holder,department=department,role=role,pathway=path,issuer=actor,
        starts_at=starts_at,ends_at=ends_at,responsibility=responsibility,reports_to=reports_to,
        invite_until=timezone.now()+timedelta(days=7))
    if title.status=="operational" or predecessor or reports_to or starts_at or ends_at or kind!="appoint":
        register(actor,row,kind,reason,delegation,predecessor)
        return row
    audit(actor,row,"invite",department=dept,role=role,scope=path,delegation=row.delegate_roles,result="invited")
    NotificationService.notify(holder,NotificationType.STAFF_APPOINTMENT_INVITATION,"Staff appointment invitation",
        "Review your assigned role and scope before accepting.","/staff/invitations",
        {"appointment_id": str(row.pk), "version": str(row.version)}, event_key=f"staff-invite:{row.pk}")
    return row


@transaction.atomic
def invitation(actor,pk,token=None):
    from .lifecycle import validate_offer, finish_offer
    row=get_object_or_404(StaffAppointment,holder=actor,pk=pk,source="appointment")
    if not row.issuer_id:
        raise PermissionDenied()
    actor,issuer=accounts(actor.pk,row.issuer_id)
    row=get_object_or_404(StaffAppointment.objects.select_for_update(),holder=actor,pk=pk,state="invited",department__archived=False)
    if row.ends_at and row.ends_at <= timezone.now():
        raise PermissionDenied()
    if not verified(actor) or row.invite_until<=timezone.now() or not may_manage(issuer,actor,row.department_id,row.role,row.pathway):
        raise PermissionDenied()
    proposal=validate_offer(row)
    if token is None:
        raw,row.invite_digest=issue()
        row.save(update_fields=["invite_digest","updated_at"])
        return row,signing.TimestampSigner(salt="users.staff.review").sign(raw)
    try:
        raw=signing.TimestampSigner(salt="users.staff.review").unsign(token,max_age=300)
    except signing.BadSignature:
        raise PermissionDenied() from None
    if not row.invite_digest or not compare_digest(row.invite_digest,digest(raw)):raise PermissionDenied()
    row.state="active";row.accepted_at=timezone.now();row.version=uuid4();row.invite_digest="";row.save()
    if proposal:finish_offer(row,proposal)
    audit(actor,row,"accept",department=row.department_id,scope=row.pathway,role=row.role,previous="invited",result="active")
    return row,None


@transaction.atomic
def withdraw(actor,pk,version,state,reason):
    first=get_object_or_404(visible(actor),pk=pk)
    actor,holder=accounts(actor.pk,first.holder_id)
    row=get_object_or_404(StaffAppointment.objects.select_for_update(),pk=pk)
    if not may_manage(actor,holder,row.department_id,row.role,row.pathway,
                      withdrawal=state in ("suspended","revoked")):raise PermissionDenied()
    if row.version!=version or row.state in ("expired","revoked") or row.state==state:conflict("staff_changed","Reload the appointment.")
    if state=="suspended" and row.state=="invited":raise ValidationError("Withdraw this invitation instead.")
    prior=row.state;row.state=state;row.version=uuid4();row.invite_digest="";row.save()
    from .lifecycle import invalidate
    invalidate(actor,row,reason)
    audit(actor,row,"suspend" if state=="suspended" else "revoke",department=row.department_id,scope=row.pathway,
          role=row.role,previous=prior,result=state,reason=reason)
    return row
