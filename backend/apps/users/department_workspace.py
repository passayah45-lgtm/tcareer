"""Read-only G5 projections. A selector narrows an existing grant; it never grants one."""
from django.db.models import Count, Q, F, Max
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.audit.models import AuditLog
from apps.profiles import academics
from apps.profiles.education_models import AcademicDecision
from apps.profiles.language_access import ACTIONS
from common.english import page
from . import governance as g, lifecycle
from .staff_access import appointments, editorial_scopes, highest, in_term, verified
from .staff_catalog import CAPABILITIES, TITLES
from .staff_models import StaffDepartment


PILOTS = ("academic", "operations", "trust")


def _contexts(user):
    if not user.is_authenticated or not user.is_active:
        return
    if highest(user) and user.role != "internal":
        for department in StaffDepartment.objects.filter(pk__in=PILOTS, archived=False).order_by("name"):
            yield {"key": "oversight-"+department.pk, "department": department.pk,
                   "name": department.name, "title": "Executive oversight",
                   "pathway": "", "mode": "executive"}, None
    posts = list(appointments(user).filter(role__in=g.LEADS+g.EDITORS,source__in=["appointment","legacy"])
                 .select_related("department").order_by("department_id","role","pathway","pk"))
    if not posts:
        return
    managers = set(g.managers(user).values_list("pk",flat=True))
    grants = editorial_scopes(user) if any(p.role in g.EDITORS for p in posts) else {}
    proof = verified(user)
    for post in posts:
        mode = "staff"
        if post.role in g.EDITORS:
            if post.department_id != "academic" or post.pathway not in grants[ACTIONS[post.role]]:
                continue
            if post.source == "appointment" and not proof:
                continue
            if post.source == "legacy" and post.pathway not in editorial_scopes(user, legacy_only=True)[ACTIONS[post.role]]:
                continue
            mode = ACTIONS[post.role]
        elif post.pk not in managers:
            continue
        elif post.role == "academic_director" and post.department_id == "academic":
            mode = "director"
        yield {"key": str(post.pk), "department": post.department_id, "name": post.department.name,
               "title": TITLES[post.role].label, "pathway": post.pathway, "mode": mode}, post


def choices(user):
    return [entry for entry, _ in _contexts(user)]


def _editor(request, post, view, term, data):
    user = request.user
    # staff_rows normally unions all rights. Re-intersect the chosen job and
    # pathway so another appointment cannot contribute records to this page.
    rows = academics.staff_rows(user)
    if post.pathway:
        rows = rows.filter(draft__pathway=post.pathway)
    if post.role == "academic_author":
        rows = rows.filter(author=user)
        due = Q(state__in=("draft","changes"))
    else:
        rows = rows.filter(~Q(state="draft") | Q(reviewer=user))
        due = Q(state="submitted") & ~Q(author=user)
        if post.role == "academic_publisher":
            due = Q(state="approved") & ~Q(author=user) & ~Q(reviewer=user)
            if post.pathway:
                due &= Q(live=None) | Q(live__content__pathway=post.pathway)
    pending = rows.filter(due).order_by("-updated_at","pk")
    if view == "summary":
        data["content"] = rows.aggregate(total=Count("pk"), pending=Count("pk",filter=due),
            published=Count("pk",filter=Q(live__isnull=False)),updated=Max("updated_at"))
        data["content"]["next"]=[academics.staff_card(item) for item in pending[:3]]
        return Response(data)
    if view == "history":
        actions={"author":("create","save","submit"),"review":("approve","changes"),
                 "publish":("publish","archive")}[ACTIONS[post.role]]
        events = AcademicDecision.objects.filter(item__in=rows, actor=user, action__in=actions)
        if post.pathway:
            events=events.filter(snapshot__pathway=post.pathway)
        return _history(request,events,term)
    if view not in ("materials","pending","published"):
        raise PermissionDenied()
    if view=="pending":
        rows=pending
    if view=="published":
        rows=rows.filter(live__isnull=False)
    if term:
        rows=rows.filter(draft__title__icontains=term)
    return page(request,rows.order_by("-updated_at","pk"),
                lambda r: dict(**academics.staff_card(r),at=r.updated_at))


def _history(request, events, term):
    if term:
        events=events.filter(action__icontains=term)
    return page(request,events.order_by("-created_at","-pk"),
                lambda r: dict(id=r.pk,action=r.action,at=r.created_at))


def _management(request, entry, view, term, data):
    user=request.user
    executive=entry["mode"]=="executive"
    rows=g.visible(user).filter(department_id=entry["department"])
    if entry["pathway"]:
        rows=rows.filter(pathway=entry["pathway"])
    current=rows.filter(in_term(),state="active",holder__is_active=True,department__archived=False)
    if view=="team":
        team=current.select_related("holder","reports_to__holder")
        if term:
            team=team.filter(Q(holder__full_name__icontains=term)|Q(role__icontains=term))
        return page(request,team.order_by("holder__full_name","pk"),lambda r:dict(
            id=r.pk,name=r.holder.full_name,title=TITLES[r.role].label,pathway=r.pathway,
            reports_to=r.reports_to.holder.full_name if r.reports_to_id else None,
            ends_at=r.ends_at,responsibility=r.responsibility))
    if view=="history":
        from django.db.models import CharField
        from django.db.models.functions import Cast
        ids=rows.annotate(ref=Cast("pk",CharField())).values("ref")
        return _history(request, AuditLog.objects.filter(action__startswith="staff.",
                        target_type="StaffAppointment",target_id__in=ids), term)
    cases=lifecycle.visible_requests(rows,user,executive=executive)
    pending=cases.filter(Q(deadline=None)|Q(deadline__gt=timezone.now()),state="pending")
    if view in ("pending","reviews"):
        if view=="reviews":
            pending=pending.filter(kind="review")
        if term:
            pending=pending.filter(Q(appointment__holder__full_name__icontains=term)|Q(kind__icontains=term))
        def describe(case):
            result=lifecycle.describe(case,user)
            if not executive and case.appointment.role not in data["delegated"]:
                result.update(can_decide=False,can_withdraw=False,can_revoke=False)
            return result
        return page(request,pending.order_by("deadline","pk"),describe)
    if view!="summary":
        raise PermissionDenied()
    leads=lifecycle.current_leaders(current).order_by("holder__full_name","pk")
    data["staff"]=dict(assignments=current.count(),pending=pending.count(),reviews=pending.filter(kind="review").count(),
                       leaders=[dict(name=r.holder.full_name,acting=r.acting,pathway=r.pathway) for r in leads])
    if entry["department"]=="academic" and entry["mode"] in ("executive","director"):
        resources=academics.items()
        if entry["pathway"]:
            resources=resources.filter(draft__pathway=entry["pathway"])
        data["curriculum"]=dict(states=dict(resources.order_by().values_list("state")
            .annotate(n=Count("pk"))),coverage=list(resources.filter(kind="curriculum",live__isnull=False)
            .order_by("live__content__level").values(level=F("live__content__level")).annotate(count=Count("pk"))))
    return Response(data)


def read(request):
    query=request.query_params
    selection=query.get("scope")
    for entry, post in _contexts(request.user):
        if entry["key"]==selection:
            break
    else:
        raise PermissionDenied()
    if set(query)-{"scope","view","q","page"} or any(len(query.getlist(k))!=1 for k in query):
        raise ValidationError("Choose one department view.")
    view=query.get("view","summary")
    term=query.get("q","").strip()[:100]
    data=dict(context=entry,as_of=timezone.now(),delegated=[],responsibilities=[])
    if post:
        data.update(ends_at=post.ends_at,responsibility=post.responsibility,
                    responsibilities=[CAPABILITIES[k] for k in TITLES[post.role].capabilities])
        if entry["mode"] in ACTIONS.values():
            return _editor(request,post,view,term,data)
        data["delegated"]=lifecycle.delegated_roles(post)
    return _management(request,entry,view,term,data)
