"""Read projections behind the existing global management and platform audit gates."""
from datetime import timedelta, timezone as tz
from uuid import UUID

from django.conf import settings
from django.core.files.storage import FileSystemStorage, default_storage
from django.db.models import Count, Max, Q
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.audit.models import AuditLog
from apps.courses.models import Course, CourseStatus
from apps.notifications.models import EmailDelivery
from apps.organizations.models import Organization, EnterpriseWorkerStatus
from apps.profiles.models import LanguageTeachingOffer, PracticeAttempt
from apps.users.models import User
from apps.users.staff_access import highest, protected_accounts
from common import founder_operations, health
from common.permission_service import PermissionService


def integer(params, key, default, ceiling):
    try:
        return min(ceiling, max(1, int(params.get(key,default))))
    except (TypeError,ValueError,OverflowError):
        raise ValidationError("Check the requested page or range.") from None


def options(user):
    platform = user.is_active and user.role != "internal" and PermissionService.is_platform_admin(user)
    return {
        "verification": platform and PermissionService.can_manage_verification(user),
        "health": platform and user.is_staff,
        "highest": platform and highest(user),
        "academic": platform and PermissionService.is_academic_admin(user),
    }


def published():
    return Course.objects.filter(status=CourseStatus.PUBLISHED, deleted_at=None)


def teachers():
    return LanguageTeachingOffer.objects.filter(state="published",opted_in=True,language__is_active=True,
                                                 instructor__user__is_active=True)


def overview(user, params):
    now=timezone.now()
    days=integer(params,"days",30,90)
    if days not in (7,30,90):
        raise ValidationError("Choose 7, 30 or 90 days.")
    start=now-timedelta(days=days)
    earlier=start-timedelta(days=days)
    people=User.objects.aggregate(
        registered=Count("pk"), learners=Count("pk",filter=Q(is_active=True,role="student")),
        instructors=Count("pk",filter=Q(role="instructor")), recruiters=Count("pk",filter=Q(role="recruiter")),
        inactive=Count("pk",filter=Q(is_active=False)),
        joined=Count("pk",filter=Q(created_at__gte=start,created_at__lte=now)),
        previous=Count("pk",filter=Q(created_at__gte=earlier,created_at__lt=start)))
    tenants=Organization.objects.aggregate(
        organizations=Count("pk"),pending=Count("pk",filter=Q(status="pending")),
        enforced=Count("pk",filter=Q(status="suspended",suspension_origin__in=["platform","platform_paused"])),
        voluntary=Count("pk",filter=Q(status="suspended",suspension_origin="voluntary")),
        unknown=Count("pk",filter=Q(status="suspended",suspension_origin="")))
    practice=PracticeAttempt.objects.filter(submitted_at__gte=earlier,submitted_at__lte=now).aggregate(
        submissions=Count("pk",filter=Q(submitted_at__gte=start)),
        prior=Count("pk",filter=Q(submitted_at__lt=start)))
    entries=AuditLog.objects.filter(created_at__gte=start,created_at__lte=now)
    return dict(**people,**tenants,**practice,days=days,as_of=now,founder=founder_operations.overview(user,now),
        courses=published().count(),teachers=teachers().values("instructor_id").distinct().count(),
        protected=protected_accounts().count() if highest(user) else None,
        failed=EmailDelivery.objects.filter(operator_event__isnull=True,status="failed").count(),
        exceptions=entries.filter(metadata__outcome__in=["failed","denied"]).count(),
        events=list(entries.order_by("-created_at","-pk").values("action","created_at","target_type")[:5]))


def records(user,params):
    kind=params.get("group","users")
    q=params.get("q","").strip()[:100]
    page=integer(params,"page",1,100000)
    now=timezone.now()
    if kind in ("trials","completed","incidents","alert_failures"):
        return founder_operations.records(user,kind,q,page,now)
    if kind in ("enforced","voluntary","unknown","pending","organizations"):
        rows=Organization.objects.all()
        if kind=="pending":
            rows=rows.filter(status="pending")
        elif kind!="organizations":
            rows=rows.filter(status="suspended",suspension_origin__in=dict(
                enforced=["platform","platform_paused"],voluntary=["voluntary"],unknown=[""])[kind])
        fields=("name","organization_type","status")
        rows=rows.filter(name__icontains=q)
    elif kind=="courses":
        rows=published().filter(title__icontains=q)
        fields=("title","level","status")
    else:
        rows=User.objects.all()
        if params.get("account"):
            if not founder_operations.authorized(user):
                raise PermissionDenied()
            try:
                rows=rows.filter(pk=UUID(params["account"]))
            except ValueError:
                raise ValidationError("Invalid account reference.") from None
        if kind=="protected":
            if not highest(user):
                raise PermissionDenied()
            rows=protected_accounts()
        elif kind=="teachers":
            rows=rows.filter(pk__in=teachers().values("instructor__user_id"))
        elif kind in ("instructors","learners","recruiters"):
            rows=rows.filter(role=dict(instructors="instructor",learners="student",recruiters="recruiter")[kind])
            if kind=="learners":
                rows=rows.filter(is_active=True)
        elif kind=="inactive":
            rows=rows.filter(is_active=False)
        elif kind!="users":
            filters=founder_operations.people(now)
            if kind not in filters:
                raise ValidationError("Unknown record group.")
            if not founder_operations.authorized(user):
                raise PermissionDenied()
            rows=rows.filter(filters[kind])
        rows=rows.filter(Q(full_name__icontains=q)|Q(email__iexact=q))
        fields=("full_name","role","is_active")
    offset=(page-1)*12
    results=rows.order_by("-created_at","pk").values_list("pk",*fields,"created_at")[offset:offset+12]
    return dict(total=rows.count(),as_of=timezone.now(),results=[
        dict(id=pk,name=name or "Unnamed account",kind=role,created=at,
             status=("active" if status else "inactive") if isinstance(status,bool) else status)
        for pk,name,role,status,at in results])


def health_snapshot(user):
    if not user.is_staff:
        raise PermissionDenied()
    def check(fn):
        try:
            return fn()["status"] == "ok"
        except Exception:
            return None
    # Never poll a remote broker or expose the release payload, file names or backend identifiers.
    return dict(as_of=timezone.now(),local=getattr(settings,"DEPLOY_ENVIRONMENT","")=="test",
        database=check(health._check_database),
        storage=check(health._check_storage) if isinstance(default_storage,FileSystemStorage) else None,
        scheduled=None, workers=EnterpriseWorkerStatus.objects.aggregate(last=Max("last_heartbeat_at"))["last"],
        delivery=EmailDelivery.objects.aggregate(
            pending=Count("pk",filter=Q(status__in=["pending","queued","retrying"])),
            failed=Count("pk",filter=Q(status="failed")),sent=Count("pk",filter=Q(status="sent"))))


def panel(user,params):
    if not user.is_active or user.role=="internal" or not PermissionService.is_platform_admin(user):
        raise PermissionDenied()
    mode=params.get("view")
    if mode=="overview":
        return overview(user,params)
    if mode=="records":
        return records(user,params)
    if mode=="health":
        return health_snapshot(user)
    raise ValidationError("Unknown section.")


def audit_filters(rows,params):
    for key,field in (("actor","actor_id"),("organization","organization_id"),
                      ("correlation","metadata__correlation")):
        if params.get(key):
            try:
                uid=str(UUID(params[key].strip()))
            except ValueError:
                raise ValidationError("Check the identifier.") from None
            rows=rows.filter(**{field:uid})
    if params.get("department"):
        rows=rows.filter(metadata__department=params["department"][:50])
    if params.get("outcome"):
        rows=rows.filter(metadata__outcome=params["outcome"][:20])
    if params.get("category"):
        rows=rows.filter(action__startswith=params["category"][:40])
    from datetime import datetime
    for key,field in (("start","created_at__gte"),("end","created_at__lt")):
        if params.get(key):
            try:
                boundary=datetime.strptime(params[key],"%Y-%m-%d").replace(tzinfo=tz.utc)
                rows=rows.filter(**{field:boundary+timedelta(days=int(key=="end"))})
            except (ValueError,OverflowError):
                raise ValidationError("Check the date range.") from None
    return rows


def audit_details(metadata):
    # Administrative state only. Do not reflect free text, exception bodies or submitted payloads.
    if not isinstance(metadata,dict) or metadata.get("security_version")!=2:
        return {}
    allowed={"active","inactive","suspended","platform","platform_paused","voluntary","pending",
             "invited","expired","approved","revoked","executed","withdrawn","rejected","archived",
             "deleted","completed","denied","success","failed","removed","verified","submitted",
             "processing","queued","retrying","cancelled","sent","under_review","enabled","scheduled"}
    def state(value):
        if isinstance(value,(bool,int)) or isinstance(value,str) and value in allowed:
            return value
        if isinstance(value,dict):
            return {key:v for key,v in value.items() if key in {
                "status","origin","is_active","is_verified","is_staff","is_superuser","archived","legal_hold"
            } and (isinstance(v,bool) or isinstance(v,str) and v in allowed)}
        return None
    result={key:state(metadata.get(key)) for key in ("previous","result","outcome")}
    try:
        result["correlation"]=str(UUID(str(metadata.get("correlation"))))
    except ValueError:
        pass
    return result
