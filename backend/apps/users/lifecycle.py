"""Staff changes use existing account, appointment and department authority only."""
from datetime import timedelta
from uuid import uuid4

from django.db import transaction
from django.db.models import Exists, OuterRef, Q, Subquery
from django.conf import settings
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from common.english import conflict
from . import governance as g
from .staff_access import highest, verified
from .staff_models import StaffAppointment as Post, StaffRequest as Request


NEW_POST = ("appoint", "transfer", "promote", "demote", "succession", "acting", "reappoint")
CHANGES = ("delegate", "renew", "reinstate", "review")
EXITS = ("resignation", "termination", "offboard")


def require(condition):
    if not condition:
        raise PermissionDenied()


def check(condition, message):
    if not condition:
        raise ValidationError(message)


def current(condition):
    if not condition:
        conflict("staff_changed", "This record changed or expired. Refresh and try again.")


def state_of(post):
    now = timezone.now()
    if post.state in ("expired","revoked"):
        return post.state
    if post.ends_at and post.ends_at <= now or post.state == "invited" and post.invite_until and post.invite_until <= now:
        return "expired"
    if post.state == "active" and post.starts_at and post.starts_at > now:
        return "scheduled"
    return post.state


def status(case):
    now = timezone.now()
    if case.state in ("pending","approved") and case.deadline and case.deadline <= now:
        return "expired"
    if case.kind == "delegate" and case.state == "executed":
        if case.ends_at <= now:
            return "expired"
        if case.starts_at > now:
            return "scheduled"
        if (not highest(case.requester) or not highest(case.approver)
                or g.review_conflict(case.approver_id, case.requester_id, case.appointment.holder_id)
                or g.review_conflict(case.requester_id, case.appointment.holder_id)):
            return "restricted"
        return "active"
    return case.state


def delegated_roles(post):
    # Existing approved G1 mandates have no imposed expiration. New ones are bounded.
    if state_of(post) != "active" or post.role not in g.LEADS or post.department_id != "academic":
        return []
    roles = set(post.delegate_roles)
    grants = post.requests.filter(kind="delegate", state="executed", version=post.version,
                                  starts_at__lte=timezone.now(), ends_at__gt=timezone.now())
    for grant in grants.select_related("requester","approver"):
        if status(grant) == "active":
            roles.update(grant.roles)
    return sorted(roles & set(g.EDITORS))


def event(actor, case, action, before, reason):
    post = case.appointment
    g.audit(actor, post, action, request_id=str(case.pk), kind=case.kind,
            department=post.department_id, scope=post.pathway, role=post.role,
            holder=str(post.holder_id), requester=str(case.requester_id),
            approver=str(case.approver_id or ""), previous=before, result=case.state,
            starts_at=str(case.starts_at or ""), ends_at=str(case.ends_at or ""),
            predecessor=str(case.predecessor_id or ""), delegation=case.roles, reason=reason)


def set_state(actor, case, value, reason):
    previous = case.state
    case.state = value
    case.save()
    event(actor, case, "request_"+value, previous, reason)


def close_post(actor, post, reason, state="revoked"):
    previous = post.state
    post.state = state
    post.invite_digest = ""
    post.version = uuid4()
    post.save()
    g.audit(actor,post,state,department=post.department_id,scope=post.pathway,
            previous=previous,result=state,reason=reason)


def cancel_invites(actor, issuer, reason, department=None, roles=None):
    pending = Post.objects.select_for_update().filter(issuer=issuer, state="invited")
    if department:
        pending = pending.filter(department_id=department)
    if roles:
        pending = pending.filter(role__in=roles)
    for post in pending:
        if department and g.may_manage(issuer,post.holder,department,post.role,post.pathway):
            continue
        close_post(actor,post,reason)
        for case in post.requests.filter(state__in=["pending","approved"]):
            set_state(actor,case,"withdrawn",reason)


def invalidate(actor, post, reason):
    for case in Request.objects.select_for_update().filter(
            Q(appointment=post) | Q(predecessor=post),
            state__in=["pending","approved"]):
        set_state(actor,case,"withdrawn",reason)
        if case.predecessor_id == post.pk and case.appointment.state == "invited":
            close_post(actor,case.appointment,reason)
    for grant in post.requests.filter(kind="delegate",state="executed"):
        set_state(actor,grant,"revoked",reason)
    if post.role in g.LEADS:
        cancel_invites(actor,post.holder,reason,post.department_id)
        for sub in post.reports.select_for_update().filter(state__in=["active","invited","suspended"]):
            sub.reports_to = None
            sub.save(update_fields=["reports_to","updated_at"])
            g.audit(actor,sub,"reporting_review",department=sub.department_id,
                    previous=str(post.pk),result="unassigned",reason=reason)


def validate_reporting(post, lead):
    if lead is None:
        return
    require(lead.holder_id != post.holder_id and lead.department_id == post.department_id
            and (not lead.pathway or lead.pathway == post.pathway)
            and g.managers(lead.holder).filter(pk=lead.pk).exists())
    seen = {post.holder_id}
    while lead:
        require(lead.holder_id not in seen)
        seen.add(lead.holder_id)
        lead = lead.reports_to


def authorized(actor, case):
    post = case.appointment
    if not g.may_manage(actor, post.holder, post.department_id, post.role, post.pathway):
        return False
    if case.predecessor_id:
        prior = case.predecessor
        return highest(actor) and not g.review_conflict(actor.pk, prior.holder_id)
    if case.kind == "delegate" or case.roles:
        return highest(actor) and not post.holder.is_superuser
    return True


def register(actor, post, kind, reason, roles, prior):
    now = timezone.now()
    check(kind in NEW_POST, "Choose an appointment action.")
    check(not post.ends_at or post.ends_at > (post.starts_at or now), "Choose a future end after the start.")
    check(not roles or post.ends_at and reason != "Staff appointment", "Delegation needs a reason and an end date.")
    if kind == "acting":
        check(post.role in g.LEADS and post.ends_at, "An acting leader needs a temporary term.")
    if kind in ("transfer","promote","demote","succession"):
        require(prior and highest(actor) and prior.holder_id != actor.pk)
        current(state_of(prior) == "active")
        check(not post.starts_at or post.starts_at <= now, "A replacement takes effect on acceptance.")
        if kind == "succession":
            require(prior.role in g.LEADS and prior.holder_id != post.holder_id and
                    (prior.department_id,prior.role,prior.pathway)==(post.department_id,post.role,post.pathway))
        else:
            require(prior.holder_id == post.holder_id)
            check(prior.department_id != post.department_id if kind=="transfer" else prior.role != post.role,
                  "Choose a different destination.")
        require(post.reports_to_id != prior.pk)
    else:
        require(not prior)
    if kind=="reappoint":
        check(Post.objects.filter(holder=post.holder,role=post.role,department=post.department,
                                  state__in=["expired","revoked"]).exists(),"Select a previous appointment.")
    validate_reporting(post,post.reports_to)
    case = Request(appointment=post,version=post.version,kind=kind,requester=actor,reason=reason,
                   predecessor=prior,predecessor_version=prior.version if prior else None,
                   starts_at=post.starts_at,ends_at=post.ends_at,roles=sorted(set(roles)),
                   deadline=min(post.invite_until,post.ends_at or post.invite_until))
    require(authorized(actor,case))
    case.save()
    event(actor,case,"propose",None,reason)
    return case


def validate_case(case):
    post = case.appointment
    current(post.version == case.version and not post.department.archived and status(case) != "expired")
    require(authorized(case.requester,case))
    if case.approver_id:
        require(not g.review_conflict(case.approver_id, case.requester_id) and authorized(case.approver,case))
    if case.kind != "review":
        require(verified(post.holder))
    if case.kind in NEW_POST:
        current(state_of(post)=="invited" and post.issuer_id==case.requester_id)
        validate_reporting(post,post.reports_to)
        if case.predecessor_id:
            current(case.predecessor.version == case.predecessor_version and state_of(case.predecessor)=="active")
    elif case.kind=="reinstate":
        current(post.source=="appointment" and post.accepted_at and state_of(post)=="suspended")
    else:
        current(state_of(post)=="active")
        if case.kind=="renew":
            current(post.ends_at and case.ends_at > post.ends_at)
        if case.kind=="delegate":
            require(post.role in g.LEADS and post.department_id=="academic" and
                    post.source=="appointment" and case.roles and set(case.roles)<=set(g.EDITORS))
            current(case.ends_at > timezone.now() and (not post.ends_at or case.ends_at <= post.ends_at))


def validate_offer(post):
    case = post.requests.filter(kind__in=NEW_POST).first()
    if not case and g.TITLES[post.role].status=="reserved":
        return None
    require(case and case.state=="approved")
    validate_case(case)
    return case


def finish_offer(post,case):
    if case.predecessor_id:
        old = case.predecessor
        close_post(post.holder,old,case.reason)
        # Close the approved request before invalidating other replacement offers.
    set_state(post.holder,case,"executed",case.reason)
    if case.predecessor_id:
        invalidate(post.holder,old,case.reason)
    if case.roles:
        grant = Request.objects.create(appointment=post,version=post.version,kind="delegate",
            requester=case.requester,approver=case.approver,decided_at=case.decided_at,decision=case.decision,
            state="executed",roles=case.roles,reason=case.reason,
            starts_at=post.starts_at or timezone.now(),ends_at=post.ends_at)
        event(post.holder,grant,"delegation_started",None,case.reason)


def notice(post):
    from apps.notifications.models import NotificationService, NotificationType
    NotificationService.notify(post.holder,NotificationType.STAFF_APPOINTMENT_INVITATION,
        "Staff appointment invitation","Review the approved role and its scope.","/staff/invitations",
        {"appointment_id": str(post.pk), "version": str(post.version)}, event_key=f"staff-invite:{post.pk}")


def departure(actor, holder, action, reason):
    require(highest(actor) and not holder.is_superuser and actor.pk!=holder.pk)
    posts = list(Post.objects.select_for_update().filter(holder=holder,state__in=["invited","active","suspended"]))
    for item in posts:
        close_post(actor,item,reason)
        invalidate(actor,item,reason)
    cancel_invites(actor,holder,reason)
    for case in Request.objects.filter(Q(requester=holder)|Q(approver=holder),state__in=["pending","approved"]):
        set_state(actor,case,"withdrawn",reason)
        if case.kind in NEW_POST and case.appointment.state=="invited":
            close_post(actor,case.appointment,reason)
    for sub in Post.objects.filter(issuer=holder,state="active"):
        g.audit(actor,sub,"subordinate_review",department=sub.department_id,
                previous="active",result="review_required",reason=reason)
        if sub.holder_id != actor.pk and state_of(sub)=="active" and not sub.requests.filter(kind="review",state="pending").exists():
            checkup=Request.objects.create(appointment=sub,version=sub.version,requester=actor,
                kind="review",reason="Review after issuing manager departure",deadline=sub.ends_at)
            event(actor,checkup,"propose",None,checkup.reason)
    g.audit(actor,holder,action,previous=len(posts),result="staff_access_removed",reason=reason)


@transaction.atomic
def change(actor, data):
    g.serialize_staff()
    pk = data["post"]
    holder = get_object_or_404(Post,pk=pk).holder_id
    actor, person = g.accounts(actor.pk,holder)
    post = get_object_or_404(Post.objects.select_for_update(),pk=pk)
    kind,reason = data["kind"],data["reason"]
    require(g.may_manage(actor,person,post.department_id,post.role,post.pathway))
    current(post.version==data["token"])
    if kind in EXITS:
        current(post.state not in ("expired","revoked"))
        departure(actor,person,kind,reason)
        return
    if kind=="reporting":
        require(highest(actor))
        current(state_of(post)=="active")
        lead=get_object_or_404(Post,pk=data["lead"]) if data.get("lead") else None
        validate_reporting(post,lead)
        previous=str(post.reports_to_id or "")
        if post.reports_to_id == getattr(lead,"pk",None) and post.responsibility == data.get("responsibility",""):
            return
        post.reports_to=lead
        post.responsibility=data.get("responsibility","")
        post.save(update_fields=["reports_to","responsibility","updated_at"])
        g.audit(actor,post,"reporting",department=post.department_id,previous=previous,
                result=str(post.reports_to_id or "unassigned"),reason=reason)
        return
    require(kind in CHANGES)
    now=timezone.now()
    roles=sorted(set(data.get("roles",[])))
    start,end=data.get("starts_at") or now,data.get("ends_at")
    if kind=="delegate":
        require(highest(actor) and roles and set(roles)<=set(g.EDITORS))
        check(end and end>max(now,start),"Choose the end of this delegation.")
        for grant in post.requests.filter(kind="delegate",state="executed",ends_at__gt=start,starts_at__lt=end):
            check(not set(roles).intersection(grant.roles),"An existing delegation already covers that responsibility.")
        check(not set(roles).intersection(post.delegate_roles),"An existing mandate already covers this responsibility.")
    else:
        require(not roles and not data.get("starts_at"))
        if kind=="renew":
            check(post.ends_at and end and end>post.ends_at,"Choose a later expiration for a temporary appointment.")
        else:
            require(end is None)
    due=data.get("review_due")
    check(not due or kind=="review" and due>now,"Choose a future review date.")
    for old in post.requests.filter(kind=kind,state="pending"):
        current(status(old)=="expired")
        set_state(actor,old,"expired","Decision window closed")
    case=Request(appointment=post,requester=actor,kind=kind,version=post.version,reason=reason,
                 roles=roles,starts_at=start if roles else None, ends_at=end,review_due=due,
                 deadline=post.ends_at)
    validate_case(case)
    case.save()
    event(actor,case,"propose",None,reason)


@transaction.atomic
def decide(actor,pk,action,reason):
    g.serialize_staff()
    snapshot=get_object_or_404(Request.objects.select_related("appointment"),pk=pk)
    ids=[actor.pk,snapshot.requester_id,snapshot.appointment.holder_id]
    if snapshot.predecessor_id:
        ids.append(snapshot.predecessor.holder_id)
    actor=g.accounts(*ids)[0]
    case=Request.objects.select_for_update().get(pk=pk)
    post=Post.objects.select_for_update().get(pk=case.appointment_id)
    case.appointment=post
    if action=="revoke":
        require(highest(actor) and case.kind=="delegate" and actor.pk!=post.holder_id)
        current(case.state=="executed")
        set_state(actor,case,"revoked",reason)
        cancel_invites(actor,post.holder,reason,post.department_id,case.roles)
        return
    if action=="withdraw":
        require(actor.pk==case.requester_id and authorized(actor,case))
        current(case.state in ("pending","approved"))
    else:
        require(not g.review_conflict(actor.pk, case.requester_id) and authorized(actor,case))
        current(case.state=="pending")
    if status(case)=="expired":
        set_state(actor,case,"expired","Decision window closed")
        if post.state=="invited":
            close_post(actor,post,"Decision window closed","expired")
        return
    if action in ("reject","withdraw"):
        if action=="reject":
            case.approver=actor
        # A withdrawal after approval is a new audit event, not an edit to the decision.
        if case.state == "pending":
            case.decided_at=timezone.now()
            case.decision=reason
        set_state(actor,case,"rejected" if action=="reject" else "withdrawn",reason)
        if post.state=="invited":
            close_post(actor,post,reason)
        return
    require(action=="approve" or (action=="remove" and case.kind=="review"))
    case.approver=actor
    case.decision=reason
    case.decided_at=timezone.now()
    validate_case(case)
    if case.kind in NEW_POST:
        set_state(actor,case,"approved",reason)
        notice(post)
        return
    set_state(actor,case,"executed",reason)
    if case.kind=="renew":
        previous=post.ends_at
        post.ends_at=case.ends_at
        post.save(update_fields=["ends_at","updated_at"])
        g.audit(actor,post,"renew",previous=str(previous),result=str(post.ends_at),reason=reason)
    elif case.kind=="reinstate":
        post.state="active"
        post.version=uuid4()
        post.save()
        g.audit(actor,post,"reinstate",previous="suspended",result="active",reason=reason)
    elif case.kind=="review" and action=="remove":
        close_post(actor,post,reason)
        invalidate(actor,post,reason)


def current_leaders(posts):
    """Bulk equivalent of verified() for the leadership directory."""
    proof = g.StaffIdentityDecision.objects.filter(
        holder_id=OuterRef("holder_id"),local_qa=bool(getattr(settings,"CLASSROOM_LOCAL",False))
    ).order_by("-created_at","-pk")
    acting = Request.objects.filter(appointment_id=OuterRef("pk"),kind="acting",state="executed")
    return posts.filter(role__in=g.LEADS,source="appointment",holder__is_email_verified=True).exclude(
        holder__role="internal",accepted_at=None
    ).annotate(latest=Subquery(proof.values("status")[:1]),acting=Exists(acting)).filter(latest="verified")


def visible_requests(rows, actor, *, executive):
    cases=Request.objects.filter(appointment__in=rows).select_related(
        "requester","approver","appointment__holder","appointment__department","predecessor__holder")
    if not executive:
        cases=cases.filter(predecessor=None).exclude(kind="delegate").filter(
            Q(requester=actor) | Q(appointment__role__in=g.EDITORS))
    return cases


def for_decision(pending, actor):
    """Queue projection only. decide() always rechecks both parties under lock."""
    from common.controller_conflicts import excluded_reviewers
    excluded = excluded_reviewers(actor.pk)
    if excluded is None:
        return pending.none()
    pending=pending.exclude(requester_id__in=excluded).exclude(
        appointment__holder_id__in=excluded).exclude(predecessor__holder_id__in=excluded)
    if highest(actor):
        return pending.exclude(appointment__role="platform_super_admin").exclude(
            Q(kind="delegate") | ~Q(roles=[]),appointment__holder__is_superuser=True,predecessor=None)
    scope=Q(pk__in=[])
    for lead in g.managers(actor):
        roles=delegated_roles(lead)
        if roles:
            scope |= Q(appointment__department_id=lead.department_id,appointment__role__in=roles,
                       **({"appointment__pathway":lead.pathway} if lead.pathway else {}))
    return pending.filter(scope,predecessor=None,roles=[]).exclude(kind="delegate").exclude(
        appointment__holder__role__in=["admin","platform_admin","super_admin"]).exclude(
        appointment__holder__is_superuser=True)


def describe(case, actor):
    post=case.appointment
    own=actor.pk==case.requester_id
    allowed=authorized(actor,case) if case.state in ("pending","approved") else False
    return dict(id=case.pk,kind=case.kind,state=status(case),name=post.holder.full_name,
        role=post.role,department=post.department.name,scope=post.pathway,roles=case.roles,
        reason=case.reason,decision=case.decision,requester=case.requester.full_name,
        approver=case.approver.full_name if case.approver_id else None,
        previous=case.predecessor.holder.full_name if case.predecessor_id else None,
        deadline=case.deadline,starts_at=case.starts_at,ends_at=case.ends_at,
        created_at=case.created_at,decided_at=case.decided_at,review_due=case.review_due,
        can_decide=allowed and status(case)=="pending" and not g.review_conflict(actor.pk, case.requester_id),
        can_withdraw=own and allowed and status(case) in ("pending","approved"),
        can_revoke=highest(actor) and post.holder_id!=actor.pk and case.kind=="delegate"
                   and status(case) in ("active","scheduled","restricted"))
