from django.conf import settings
from django.contrib.postgres.aggregates import ArrayAgg
from django.db import transaction
from django.db.models import Count,Max,Q
from django.db.models import CharField
from django.db.models.functions import Cast
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers as s
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.renderers import JSONRenderer
from common.audit import AuditService
from common.english import EnglishView,StrictInput,page,validated
from common.permission_service import PermissionService
from apps.audit.models import AuditLog
from apps.profiles.academics import PATHS,items
from . import governance as g
from . import lifecycle as life
from .staff_access import in_term
from .staff_models import StaffRequest
from .models import User
from .staff_access import highest,identity,pending_invitations
from .staff_models import StaffAppointment,StaffDepartment,StaffIdentityDecision
from .staff_catalog import CAPABILITIES,TITLES


class Invite(StrictInput):
    kind=s.ChoiceField(choices=life.NEW_POST,default="appoint")
    reason=s.CharField(max_length=240,default="Staff appointment")
    starts_at=s.DateTimeField(required=False)
    ends_at=s.DateTimeField(required=False)
    predecessor=s.UUIDField(required=False)
    responsibility=s.CharField(max_length=200,required=False,allow_blank=True)
    reports_to=s.UUIDField(required=False)
    account=s.UUIDField()
    department=s.SlugField(max_length=50)
    role=s.ChoiceField(choices=TITLES)
    pathway=s.ChoiceField(choices=["",*PATHS],default="")
    delegation=s.ListField(child=s.ChoiceField(choices=g.EDITORS),default=list,max_length=3)


class Lifecycle(StrictInput):
    post=s.UUIDField()
    token=s.UUIDField()
    reason=s.CharField(max_length=240)
    kind=s.ChoiceField(choices=(*life.CHANGES,*life.EXITS,"reporting"))
    roles=s.ListField(child=s.ChoiceField(choices=g.EDITORS),max_length=3,default=list)
    starts_at=s.DateTimeField(required=False)
    ends_at=s.DateTimeField(required=False)
    review_due=s.DateTimeField(required=False)
    lead=s.UUIDField(required=False)
    responsibility=s.CharField(max_length=200,required=False,allow_blank=True)


class Decision(StrictInput):
    pk=s.UUIDField()
    action=s.ChoiceField(choices=("approve","reject","withdraw","revoke","remove"))
    reason=s.CharField(max_length=240)


class Withdrawal(StrictInput):
    token=s.UUIDField()
    state=s.ChoiceField(choices=("suspended","revoked"))
    reason=s.CharField(max_length=240)


class Attestation(StrictInput):
    account=s.UUIDField()
    status=s.ChoiceField(choices=("verified","rejected","revoked"))
    method=s.ChoiceField(choices=("in_person","approved_procedure","qa_fixture"))
    remarks=s.CharField(max_length=300,required=False,allow_blank=True,default="")


class Department(StrictInput):
    code=s.SlugField(max_length=50)
    name=s.CharField(max_length=100)
    archived=s.BooleanField(default=False)


class Inspection(StrictInput):
    account = s.UUIDField()
    organization = s.UUIDField(required=False)


class StaffView(EnglishView):
    permission_classes=[IsAuthenticated]

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        # Do not send a JSON envelope on HTTP 204. A proxy may interpret the
        # bytes as a second response and retry an already committed operation.
        if response.status_code == 204 and isinstance(response, Response):
            response.accepted_renderer = JSONRenderer()
        return response

    def handle_exception(self,exc):
        if isinstance(exc,PermissionDenied) and self.request.user.is_authenticated:
            AuditService.record(actor=self.request.user,action="staff.denied",target_type="StaffGovernance",
                                metadata={"operation":self.__class__.__name__})
        return super().handle_exception(exc)


class Management(StaffView):
    def allowed(self):
        u=self.request.user
        if not highest(u) and not g.managers(u).exists():raise PermissionDenied()
        return u,g.visible(u)

    def get(self,request,section="overview"):
        if section=="workspace":
            from .department_workspace import read
            return read(request)
        u,rows=self.allowed()
        if section == "explain":
            if not highest(u):
                raise PermissionDenied()
            from .access_inspection import explain
            query = validated(Inspection, request.query_params.dict())
            return Response(explain(u, **query), headers={"Cache-Control": "private, no-store"})
        lead=g.managers(u)
        if section in ("requests","overview","leadership"):
            cases=life.visible_requests(rows,u,executive=highest(u))
            pending=cases.filter(Q(deadline=None)|Q(deadline__gt=timezone.now()),state="pending")
            attention=life.for_decision(pending,u)
        if section=="requests":
            query=request.query_params
            if query.get("queue")=="pending":
                cases=pending
            if query.get("queue")=="attention":
                cases=attention
            if query.get("queue")=="pending_reviews":
                cases=pending.filter(kind="review")
            if query.get("queue")=="expiring":
                cases=cases.filter(kind="delegate",state="executed",ends_at__gt=timezone.now())
            if request.query_params.get("queue")=="delegations":
                cases=cases.filter(kind="delegate")
            if request.query_params.get("queue")=="reviews":
                cases=cases.filter(kind="review")
            if query.get("department"):
                cases=cases.filter(appointment__department_id=query["department"])
            if query.get("kind"):
                cases=cases.filter(kind=query["kind"])
            term=query.get("q","").strip()[:100]
            if term:
                cases=cases.filter(Q(appointment__holder__full_name__icontains=term)|
                    Q(requester__full_name__icontains=term)|Q(appointment__role__icontains=term))
            order={"oldest":"created_at","due":"deadline","name":"appointment__holder__full_name"}.get(query.get("sort"),"-created_at")
            return page(request,cases.order_by(order,"pk"),lambda item:life.describe(item,u))
        if section=="leadership":
            active=rows.filter(in_term(),state="active",department__archived=False,holder__is_active=True)
            def counts(qs,key):
                return dict(qs.order_by().values(key).annotate(n=Count("pk")).values_list(key,"n"))
            return Response({"leaders":[dict(id=r.pk,department=r.department_id,role=r.role,
                name=r.holder.full_name,pathway=r.pathway,ends_at=r.ends_at,acting=r.acting)
                for r in life.current_leaders(active)],
                "assignments":counts(active,"department_id"),
                "pending":counts(pending.filter(kind__in=life.NEW_POST),"appointment__department_id"),
                "reviews":counts(pending.filter(kind="review"),"appointment__department_id")})
        depts=StaffDepartment.objects.order_by("name")
        if not highest(u):depts=depts.filter(pk__in=lead.values("department_id"))
        q=request.query_params.get("q","").strip()[:100]
        if section=="overview":
            return Response(dict(staff=rows.values("holder").distinct().count(),appointments=rows.count(),
                as_of=timezone.now(),pending=pending.count(),attention=attention.count(),
                reviews=pending.filter(kind="review").count(),
                delegations=cases.filter(kind="delegate",state="executed",ends_at__gt=timezone.now()).count(),
                legacy=rows.filter(source="legacy",state="active").count(),
                active=rows.filter(in_term(),state="active",department__archived=False,holder__is_active=True).values("holder").distinct().count(),
                expiring=rows.filter(state="active",ends_at__gt=timezone.now()).count(),
                invited=rows.filter(state="invited",invite_until__gt=timezone.now()).exclude(requests__state="pending").count(),
                suspended=rows.filter(state="suspended").count(),revoked=rows.filter(state="revoked").count(),
                departments=depts.count(),root=highest(u)))
        if section=="catalog":
            targets=list(depts.values("code","name","archived"))
            return Response(dict(departments=targets,permissions=CAPABILITIES,
                roles=[dict(code=k,department=v.department,name=v.label,status=v.status,permissions=v.capabilities)
                       for k,v in TITLES.items() if highest(u) or any(x["code"]==v.department for x in targets)],
                delegation=[dict(department_id=r.department_id,role=r.role,pathway=r.pathway,
                                 delegate_roles=life.delegated_roles(r)) for r in lead],root=highest(u),pathways=PATHS))
        if section=="accounts":
            if len(q)<3:return Response({"accounts":[]})
            # Delegates can locate an eligible account by exact email, not enumerate people.
            candidates=User.objects.filter(is_active=True,email__iexact=q) if not highest(u) else User.objects.filter(is_active=True).filter(Q(email__iexact=q)|Q(full_name__icontains=q))
            return Response({"accounts":[dict(id=a.pk,name=a.full_name,email=a.email,verified=g.verified(a))
                             for a in candidates.order_by("full_name","pk")[:20]]})
        if section=="audit":
            records=AuditLog.objects.filter(action__startswith="staff.")
            if not highest(u):records=records.filter(target_type="StaffAppointment",target_id__in=rows.annotate(audit_id=Cast("pk",CharField())).values("audit_id"))
            if q:records=records.filter(action__icontains=q)
            return page(request,records.select_related("actor").order_by("-created_at","pk"),lambda x:dict(
                action=x.action,at=x.created_at,actor=x.actor.full_name if x.actor else "System",department=x.metadata.get("department"),state=x.metadata.get("result")))
        if section=="identities":
            if not highest(u):raise PermissionDenied()
            qs=StaffIdentityDecision.objects.select_related("holder","verifier").order_by("-created_at","pk")
            if q:qs=qs.filter(holder__full_name__icontains=q)
            return page(request,qs,lambda d:dict(name=d.holder.full_name,verifier=d.verifier.full_name,
                status=d.status,method=d.method,at=d.created_at,remarks=d.remarks,local_qa=d.local_qa))
        if section=="academic":
            if not highest(u):
                leads=lead.filter(role="academic_director",department_id="academic")
                paths=set(leads.values_list("pathway",flat=True))
                if not paths:raise PermissionDenied()
            else:paths={""}
            qs=items()
            if "" not in paths:qs=qs.filter(draft__pathway__in=list(paths))
            return Response(dict(staff=rows.filter(department_id="academic",state="active").values("holder_id").distinct().count(),
                coverage=list(qs.filter(kind="curriculum",live__isnull=False).values("live__content__level").annotate(count=Count("id")).order_by("live__content__level")),
                states=dict(qs.values_list("state").annotate(n=Count("pk"))),published=qs.filter(live__isnull=False).count()))
        if section not in ("directory","appointments","invitations","restricted","access","expiring"):raise PermissionDenied()
        if section=="access" and request.query_params.get("profile"):
            anchor=s.UUIDField().run_validation(request.query_params["profile"])
            # Both the profile anchor and every assignment returned must be in the manager's scope.
            rows=rows.filter(holder_id__in=rows.filter(pk=anchor).values("holder_id"))
        if q:rows=rows.filter(holder__full_name__icontains=q)
        if request.query_params.get("source")=="legacy":rows=rows.filter(source="legacy",state="active")
        if request.query_params.get("source")=="current":
            rows=rows.filter(in_term(),state="active",department__archived=False,holder__is_active=True)
        if request.query_params.get("department"):rows=rows.filter(department_id=request.query_params["department"])
        if request.query_params.get("role"):rows=rows.filter(role=request.query_params["role"])
        if section=="invitations":rows=rows.filter(state="invited",invite_until__gt=timezone.now()).exclude(requests__state="pending")
        if section=="restricted":rows=rows.filter(Q(state__in=["suspended","revoked","expired"])|Q(state="invited",invite_until__lte=timezone.now()))
        order="holder__full_name" if request.query_params.get("sort")=="name" else "-created_at"
        if section=="expiring":
            rows=rows.filter(state="active",ends_at__gt=timezone.now())
            return page(request,rows.order_by("ends_at" if order=="-created_at" else order,"pk"),g.describe)
        if section=="directory":
            # Group only the caller's filtered appointments. Rejoining users through
            # an IN subquery amplified bad estimates on newly populated databases.
            people = rows.order_by().values("holder_id", "holder__full_name").annotate(
                last_visible=Max("created_at"),
                anchors=ArrayAgg("pk"),
                roles=ArrayAgg("role", distinct=True),
                departments=ArrayAgg("department__name", distinct=True),
            ).order_by("holder__full_name" if order == "holder__full_name" else "-last_visible", "holder_id")

            def profile(person):
                return dict(name=person["holder__full_name"], profile=min(person["anchors"]),
                            roles=sorted(person["roles"]), departments=sorted(person["departments"]))

            return page(request,people,profile)
        return page(request,rows.order_by(order,"pk"),lambda r:{**g.describe(r),
            "account":r.holder_id if highest(u) else None,"pathway":r.pathway,
            "can_manage":g.may_manage(u,r.holder,r.department_id,r.role,r.pathway)})

    @transaction.atomic
    def post(self,request,section):
        u,_=self.allowed()
        if section=="requests":
            life.decide(u,**validated(Decision,request.data))
            return Response(status=204)
        if section=="lifecycle":
            life.change(u,validated(Lifecycle,request.data))
            return Response(status=204)
        if section=="appointments":
            d=validated(Invite,request.data)
            g.serialize_staff()
            for key in ("predecessor","reports_to"):
                if key in d:
                    if not highest(u):raise PermissionDenied()
                    d[key]=get_object_or_404(StaffAppointment.objects.select_for_update(),pk=d[key])
            row=g.invite(u,d.pop("account"),d.pop("department"),d.pop("role"),d.pop("pathway"),d.pop("delegation"),**d)
            proposal=row.requests.first()
            return Response({**g.describe(row),"approval":proposal.pk if proposal else None},status=201)
        if not highest(u):raise PermissionDenied()
        if section=="identities":
            d=validated(Attestation,request.data);g.attest(u,d["account"],d["status"],d["method"],d["remarks"])
            return Response(status=204)
        if section=="departments":
            d=validated(Department,request.data)
            with transaction.atomic():
                u,=g.accounts(u.pk)
                if not highest(u):raise PermissionDenied()
                row,created=StaffDepartment.objects.get_or_create(code=d["code"],defaults={"name":d["name"]})
                row=StaffDepartment.objects.select_for_update().get(pk=row.pk)
                previous = None if created else {"name": row.name, "archived": row.archived}
                if previous == {"name": d["name"], "archived": d["archived"]}:
                    return Response(status=204)
                if d["archived"] and StaffAppointment.objects.filter(department=row,state__in=["invited","active","suspended"]).exists():
                    raise s.ValidationError("Review outstanding appointments before archiving.")
                row.name=d["name"];row.archived=d["archived"];row.save()
                g.audit(u,row,"department_updated",department=row.code,previous=previous,
                        result="archived" if row.archived else "enabled")
            return Response(status=204)
        raise PermissionDenied()


class Change(StaffView):
    def post(self,request,pk):
        d=validated(Withdrawal,request.data)
        return Response(g.describe(g.withdraw(request.user,pk,d["token"],d["state"],d["reason"])))


class Invitations(StaffView):
    def get(self,request,pk=None,action=None):
        if pk is not None:
            return self.http_method_not_allowed(request)
        return page(request,pending_invitations(request.user).select_related("holder","issuer","department").order_by("-created_at","pk"),g.describe)

    def post(self,request,pk=None,action=None):
        if pk is None:
            return self.http_method_not_allowed(request)
        validated(StrictInput,request.data)
        cookie="tc_staff_invite";path=f"/api/v1/staff/invitations/{pk}/accept/"
        if action not in ("review","accept"):raise PermissionDenied()
        row,raw=g.invitation(request.user,pk,None if action=="review" else request.COOKIES.get(cookie,""))
        r=Response(g.describe(row))
        if raw:r.set_cookie(cookie,raw,httponly=True,secure=not getattr(settings,"CLASSROOM_LOCAL",False),samesite="Strict",path=path,max_age=300)
        else:r.delete_cookie(cookie,path=path,samesite="Strict")
        return r


def workspace_directory(user, workspaces, recruiting, reporting, *, jobs=(), managers=()):
    """Project existing grants for clients. Never use this projection to authorize writes."""
    from common.control_center import options
    from .department_workspace import choices
    from apps.profiles.language_access import can_configure, mandates
    from apps.certificates.standards import enabled, grants as certification_grants
    from apps.profiles.models import LanguageTeachingOffer

    from apps.ai_platform.services import AIEvaluationOpsService

    links = workspaces.copy()
    if jobs and not recruiting:
        links["Recruiting"] = "/recruiter/jobs"
    home = None
    languages = {}
    internal = user.role == "internal"
    if "Teaching" in links:
        links["Course instructor"] = links.pop("Teaching")
        teaching = "/instructor/language-teaching"
        offers = LanguageTeachingOffer.objects.filter(instructor__user=user, language__is_active=True)
        if offers.filter(language_id="en").exists():
            home = teaching + "/dashboard"
        else:
            offer = offers.filter(language__learninglanguage__state__in=("preparation", "published"),
                                  language__learninglanguage__framework__isnull=False).order_by("language_id").first()
            if offer:
                home = f"/language-learning/languages/{offer.language_id}/offer"
        links["Language teaching"] = home or teaching
    if "Academic publishing" in links:
        grants = mandates(user).filter(programme__language__is_active=True,
                                       programme__framework__isnull=False,
                                       programme__state__in=("preparation", "published", "unavailable"))
        for grant in grants.select_related("programme", "appointment"):
            row = grant.programme
            entry = languages.setdefault(row.language_id, {"name": row.display_name, "review": False})
            if (not internal and grant.review_offers and grant.appointment.role == "academic_reviewer"
                    and not grant.appointment.pathway and row.state != "unavailable"):
                entry["review"] = True
    admin = not internal and PermissionService.is_platform_admin(user)
    reviews = {
        "offers": "Academic review" in links,
        "author": admin or (not internal and user.has_perm("assessments.add_placementform")),
        "review": admin or (not internal and user.has_perm("assessments.review_english_placement")),
        "activate": not internal and user.user_permissions.filter(
            content_type__app_label="assessments", codename="review_english_placement").exists(),
    }
    if reviews["author"] or reviews["review"]:
        links["Academic review"] = "/platform/english-reviews"
    if not internal and AIEvaluationOpsService.is_ai_reviewer(user):
        links["AI evaluation"] = "/ai/reviewer"
    primary = {"student": "Learning", "instructor": "Course instructor",
               "recruiter": "Recruiting"}.get(user.role)
    if PermissionService.is_platform_admin(user):
        primary = "Platform administration"
    order = (primary, "LMS Review", "Academic publishing", "Staff and access", "Organization", "Recruiting")
    home = home or next((links[k] for k in order if k in links), next(iter(links.values()), "/settings/notifications"))
    return Response({"workspaces": workspaces, "dashboard_organizations": {
        "Recruiting": recruiting, "Organization": reporting,
    }, "navigation": {
        "administration": options(user) if admin else {},
        "departments": choices(user) if "Staff and access" in links or "Academic publishing" in links else [],
        "links": links, "home": home, "language_learner": user.role == "student",
        "personal": not internal, "manage_languages": not internal and can_configure(user),
        "certification": enabled() and user.role == "student",
        "certification_desk": bool("Academic publishing" in links and certification_grants(user)),
        "languages": languages, "reviews": reviews,
        "tenants": {"Organization": reporting, "Recruiting": recruiting, "jobs": jobs, "import": managers},
    }})


class Workspaces(StaffView):
    def get(self,request):
        u=request.user;out={}
        from common.core_security import held, privileged
        if held() and privileged(u):
            if u.role == "student":
                out["Learning"] = "/dashboard"
            elif u.role != "internal" and (PermissionService.can_participate_as_learner(u)
                    or u.enrollments.filter(status__in=("active", "completed")).exists()):
                out["Learning"] = "/courses"
            return Response({"workspaces": out, "dashboard_organizations": {"Recruiting": [], "Organization": []},
                "navigation": {
                    "links": out, "home": out.get("Learning", "/settings/notifications"),
                    "personal": u.role != "internal", "language_learner": u.role == "student",
                    "administration": {}, "departments": [], "languages": {}, "manage_languages": False,
                    "certification": False, "certification_desk": False,
                    "reviews": {"offers": False, "author": False, "review": False, "activate": False},
                    "tenants": {"Organization": [], "Recruiting": [], "jobs": [], "import": []},
                }})
        if u.role=="internal":
            from .internal_access import internal_reviewer
            if internal_reviewer(u):out["LMS Review"]="/reviewer/dashboard"
            if g.managers(u).exists():out["Staff and access"]="/platform/staff"
            if any(PermissionService.editorial_scopes(u).values()):out["Academic publishing"]="/language-learning/academic"
            if g.verified(u) and pending_invitations(u).exists():out["Staff invitations"]="/staff/invitations"
            return workspace_directory(u, out, [], [])
        if u.role=="student":out["Learning"]="/dashboard"
        elif PermissionService.can_participate_as_learner(u) or u.enrollments.filter(status__in=("active","completed")).exists():out["Learning"]="/courses"
        if u.role=="instructor":out["Teaching"]="/instructor/dashboard"
        if PermissionService.is_academic_reviewer(u):out["LMS Review"]="/reviewer/dashboard"
        from common.entitlements import EntitlementService
        from common.permission_service import ENTERPRISE_REPORT_ROLES, ORGANIZATION_ADMIN_ROLES
        membership=u.organization_memberships.filter(status="active")
        report_ids=list(membership.filter(role__in=ENTERPRISE_REPORT_ROLES).values_list("organization_id",flat=True))
        recruiting_ids, jobs, managers = [], [], []
        for member in membership.select_related("organization__recruiter_entitlement"):
            org = member.organization
            if EntitlementService.can_search_candidates(u, organization=org):
                recruiting_ids.append(org.pk)
            if member.role in ORGANIZATION_ADMIN_ROLES:
                managers.append(org.pk)
                jobs.append(org.pk)
            elif EntitlementService.can_post_job(u, organization=org):
                jobs.append(org.pk)
        if recruiting_ids:out["Recruiting"]="/recruiter/dashboard"
        global_reports=PermissionService.is_platform_admin(u)
        if global_reports or report_ids:out["Organization"]="/organization/dashboard"
        if PermissionService.is_platform_admin(u) or u.has_perm("profiles.review_english_offer"):out["Academic review"]="/platform/english-reviews"
        from apps.profiles.teacher_ratings import moderator
        if moderator(u):out["Review moderation"]="/review/english-teacher-ratings"
        if PermissionService.is_platform_admin(u):out["Platform administration"]="/platform/dashboard"
        editorial=PermissionService.editorial_scopes(u)
        if any(editorial.values()):out["Academic publishing"]="/language-learning/academic"
        if "" in editorial.get("publish",set()):out["Professional categories"]="/language-learning/career-english/manage"
        if highest(u) or g.managers(u).exists():out["Staff and access"]="/platform/staff"
        if pending_invitations(u).exists():out["Staff invitations"]="/staff/invitations"
        return workspace_directory(u, out, recruiting_ids, None if global_reports else report_ids,
                                   jobs=jobs, managers=None if global_reports else managers)
