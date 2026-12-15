"""Use the platform's calendar generator and shared PostgreSQL occupancy, never a parallel calendar."""
from django.db import IntegrityError,transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied,ValidationError
from apps.profiles.lesson_management import cutoff
from apps.profiles.shared_schedule import LessonSchedule,COLLISIONS
from apps.profiles.teaching_calendar import teaching_slots
from apps.profiles.models import InstructorProfile,LanguageTeachingOffer,TeachingCalendar
from apps.profiles.calendar_models import validate_calendar_zone
from apps.profiles.trial_booking import overlaps
from apps.users.models import User
from common.english import require_role
from . import services as svc
from .models import Change,Movement,Purchase


def owned(actor,pk):
    svc.local_only()
    require_role(actor,"student")
    return get_object_or_404(Purchase.objects.select_related("version__offer","confirmation"),pk=pk,learner=actor)


def locked(p):
    # Serialize writers in trial lock order without blocking deferred FK key-share
    # checks from a competing booking that already owns the GiST interval.
    o=p.version.offer
    User.objects.select_for_update(no_key=True).get(pk=p.learner_id)
    User.objects.select_for_update(no_key=True).get(pk=o.instructor.user_id)
    InstructorProfile.objects.select_for_update(no_key=True).get(pk=o.instructor_id)
    p=Purchase.objects.select_for_update(no_key=True).get(pk=p.pk)
    LanguageTeachingOffer.objects.select_for_update(no_key=True).get(pk=o.pk)
    return p


def choices(p,now,*,start=None,skip=None):
    c=getattr(p,"confirmation",None)
    if not c or not c.accepted or not p.learner.is_active or p.learner.role!="student":
        return []
    o=p.version.offer
    if not svc.can_schedule(p):
        return []
    if start and timezone.is_naive(start):
        raise ValidationError("Choose a timezone-aware lesson time.")
    cal=TeachingCalendar.objects.filter(instructor=o.instructor,active=True).first()
    if not cal:
        return []
    day=start.astimezone(validate_calendar_zone(cal.timezone)).date() if start else None
    slots=teaching_slots(o.instructor_id,p.version.minutes,now=now,first_date=day,days=1 if start else 31,
                         include_occupied=True)
    deadline=svc.deadline(p,c)
    if p.source=='cycle' and not p.cycle.begins<=now<deadline:
        return []
    slots=[(a,b) for a,b in slots if b<=deadline and (not start or a==start)]
    if not slots:return []
    busy=overlaps(slots[0][0],slots[-1][1]).filter(Q(instructor=o.instructor)|Q(learner=p.learner)).exclude(pk=skip)
    intervals=[x for a,b,c,d in busy.values_list("begins","finishes","extra_from","extra_until")
               for x in [(a,b),(c,d)] if x[0] is not None]
    return [(a,b) for a,b in slots if not any(s<b and e>a for s,e in intervals)]


def record_slot(fn):
    try:
        with transaction.atomic():
            return fn()
    except IntegrityError as exc:
        if getattr(getattr(exc.__cause__,"diag",None),"constraint_name",None) not in COLLISIONS:
            raise
        raise ValidationError("That time is no longer available.") from exc


def participant_reservation(actor,pk):
    svc.local_only()
    if not actor.is_active or actor.role not in ("student","instructor"):
        raise PermissionDenied()
    return get_object_or_404(Movement.objects.filter(kind="reserve",schedule__kind="regular_demo").filter(
        Q(purchase__learner=actor) if actor.role=="student" else Q(schedule__instructor__user=actor)),schedule_id=pk)


@transaction.atomic
def reserve(actor,pk,start,key):
    p=locked(owned(actor,pk))
    old=Movement.objects.filter(request=key).first()
    if old:
        if (old.kind!="reserve" or old.purchase_id!=p.pk or
                not Change.objects.filter(schedule=old.schedule,kind="confirmed",before=start).exists()):
            raise ValidationError("The request already identifies another operation.")
        return old
    slots=choices(p,timezone.now(),start=start)
    if not slots or svc.balance(p)["available"]<=0:
        raise ValidationError("No credit or eligible lesson time is available.")
    a,b=slots[0]
    lesson=record_slot(lambda:LessonSchedule.objects.create(kind="regular_demo",status="confirmed",begins=a,
        finishes=b,instructor_id=p.version.offer.instructor_id,learner_id=actor.pk))
    entry=Movement.objects.create(purchase=p,kind="reserve",units=1,schedule=lesson,request=key)
    Change.objects.create(schedule=lesson,actor=actor,request=key,kind="confirmed",before=a)
    return entry


@transaction.atomic
def change(actor,pk,action,key,*,start=None,reason="",proposal=None,urgent=False):
    svc.local_only()
    if urgent and (actor.role!="instructor" or action!="cancel"):
        raise PermissionDenied()
    if ((action=="propose")!=(start is not None) or
            (action in ("accept","decline"))!=(proposal is not None)):
        raise ValidationError("The supplied fields do not match this lesson action.")
    reserve=participant_reservation(actor,pk)
    p=locked(reserve.purchase)
    actor=get_object_or_404(User.objects.filter(is_active=True),pk=actor.pk,role=actor.role)
    lesson=LessonSchedule.objects.select_for_update().get(pk=pk)
    old=Change.objects.filter(request=key).first()
    if old:
        if (old.actor_id,old.schedule_id,old.kind,old.previous_id,old.reason,old.urgent)!=(actor.pk,pk,action,proposal,reason,urgent) or (
                action=="propose" and old.after!=start):
            raise ValidationError("This request identifies another change.")
        return old
    now=timezone.now()
    if lesson.status!="confirmed" or lesson.begins<=now:
        raise ValidationError("This lesson is no longer open for changes.")
    before=lesson.begins
    pending=Change.objects.filter(schedule=lesson,kind="propose",change__isnull=True).order_by("-at").first()
    if action=="cancel":
        if actor.role=="instructor" and not reason.strip():
            raise ValidationError({"reason":"Give a reason for the cancellation."})
        if before-now<cutoff("cancel") and not urgent:
            raise ValidationError("The cancellation notice period has passed.")
        lesson.status="cancelled"
        lesson.save(update_fields=["status"])
        if before-now>=cutoff("cancel"):
            Movement.objects.create(purchase=p,schedule=lesson,request=key,kind="release",units=1)
        # An urgent teacher cancellation keeps its original reservation pending review.
    elif action=="propose":
        if not start or start==before or min(before,start)-now<=cutoff("move") or (
                pending and min(pending.before,pending.after)-now>cutoff("move")) or not choices(p,now,start=start,skip=pk):
            raise ValidationError("Choose an available replacement time within the notice window.")
    elif action in ("accept","decline"):
        if not pending or str(pending.pk)!=str(proposal) or pending.actor_id==actor.pk:
            raise ValidationError("Only the other participant may decide the pending proposal.")
        if min(before,pending.after)-now<=cutoff("move"):
            raise ValidationError("The proposal has expired.")
        start=pending.after
        if action=="accept":
            slots=choices(p,now,start=start,skip=pk)
            if not slots:raise ValidationError("The proposed time is no longer available.")
            lesson.begins,lesson.finishes=slots[0]
            record_slot(lambda:lesson.save(update_fields=["begins","finishes"]))
    else:
        raise ValidationError("Unknown lesson action.")
    return Change.objects.create(schedule=lesson,actor=actor,kind=action,request=key,before=before,
        after=start,reason=reason,previous_id=proposal,urgent=urgent)
