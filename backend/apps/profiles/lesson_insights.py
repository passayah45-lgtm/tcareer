"""Attendance policy over committed observations. No content or media is copied."""
from datetime import timedelta
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Q
from django.utils import timezone

from . import qa_timing
from .booking_models import scheduled
from .classroom_models import (Classroom, ClassroomAttachment, ClassroomEvent, ClassroomLease, LessonFinding,
                               ObservationPeriod, TeachingPage)


def observe_service(now):
    # The trusted guard enumerates every room, including an empty media server.
    last=ObservationPeriod.objects.order_by("-through").first()
    if not last or now-last.through>timedelta(seconds=12):
        ObservationPeriod.objects.create(start=now,through=now)
    elif now-last.through>=timedelta(seconds=4):
        ObservationPeriod.objects.filter(pk=last.pk,through__lt=now).update(through=now)


def observe_share(lease,now,sharing):
    last=ClassroomEvent.objects.filter(lease=lease,kind__in=("screen_on","screen_off")).order_by("-created_at","-pk").first()
    if sharing:
        if not last or last.kind=="screen_off" or now-last.verified_through>timedelta(seconds=12):
            ClassroomEvent.objects.create(room_id=lease.room_id,lease=lease,kind="screen_on",verified_through=now)
        elif now-last.verified_through>=timedelta(seconds=4):
            ClassroomEvent.objects.filter(pk=last.pk).update(verified_through=now)
    elif last and last.kind=="screen_on":
        ClassroomEvent.objects.create(room_id=lease.room_id,lease=lease,kind="screen_off")


def policy(shared,required,teacher,learner,covered):
    if shared>=required: return "attended"
    if teacher["incomplete"] or learner["incomplete"]: return "review"
    seen=[bool(p["first_joined"]) for p in (teacher,learner)]
    if not covered:
        return "review" if any(seen) else "unknown"
    if shared>0: return "partial"
    if all(seen): return "review"
    if any(seen):
        present=teacher if seen[0] else learner
        return ("absent" if seen[0] else "teacher_absent") if present["connected_seconds"] else "unknown"
    return "not_held"


def calculate(b,now,start,until,teacher,learner,ts,ls):
    from .attendance import together
    percent=settings.LESSON_ATTENDANCE_PERCENT
    if not 1<=percent<=100: raise ImproperlyConfigured("LESSON_ATTENDANCE_PERCENT must be 1 through 100")
    def overlap(a,z):
        def clip(spans): return [(max(x,a),min(y,z)) for x,y in spans if max(x,a)<min(y,z)]
        return together(clip(ts),clip(ls))
    end=start+timedelta(minutes=b.minutes) if start else None
    original=overlap(start,end) if start else 0
    extra=overlap(b.extra_from,b.extra_until) if b.extra_until else 0
    covered=bool(start and ObservationPeriod.objects.filter(start__lte=start,through__gte=end).exists())
    outcome=policy(original,b.minutes*60*percent/100,teacher,learner,covered)
    reliable=covered or all(p["connected_seconds"] is not None for p in (teacher,learner))
    return dict(policy_percent=percent,outcome=outcome,
        original_seconds=original if reliable else None,extra_seconds=extra if reliable or not b.extra_until else None,
        closed_at=until)


def resources(b):
    pages=TeachingPage.objects.filter(room__booking=b,deleted_at=None)
    counts=pages.aggregate(pages=Count("pk"),drawings=Count("pk",filter=Q(has_drawing=True)),
        notes=Count("pk",filter=Q(has_notes=True)),unknown_pages=Count("pk",filter=Q(has_notes=None,revision__gt=0)))
    files=ClassroomAttachment.objects.filter(room__booking=b,message__isnull=False)
    counts.update(files.aggregate(images=Count("pk",filter=Q(mime__startswith="image/")),
                                  documents=Count("pk",filter=Q(mime__startswith="application/")|Q(mime__startswith="text/"))))
    groups=list(Classroom.objects.filter(booking=b).values_list("insight_counts",flat=True))
    for k in ("raise","acknowledge","reactions"):
        counts[k]=sum(group.get(k,0) for group in groups) if groups and None not in groups else None
    from .attendance import merged,seconds
    tracks=list(ClassroomEvent.objects.filter(room__booking=b,kind="screen_on").values_list("created_at","verified_through"))
    counts.update(screen_segments=len(tracks) if tracks else None,
                  screen_seconds=seconds(merged(tracks)) if tracks else None)
    return counts


@transaction.atomic
def finalize(pk):
    from .attendance import analysis
    b=scheduled().select_for_update(of=("self",)).select_related("instructor").get(pk=pk)
    existing=LessonFinding.objects.filter(booking=b,scheduled_start=b.begins).first()
    if existing: return existing
    now=timezone.now()
    # Drain any media observation that began before expiry. Admission, cancellation
    # and accepted moves already serialize on the booking; the guard locks leases.
    list(ClassroomLease.objects.select_for_update(of=("self",)).filter(room__booking=b).order_by("pk").values_list("pk",flat=True))
    data=analysis(b,now)
    if not data["finished"]: return None
    return LessonFinding.objects.create(booking=b,scheduled_start=b.begins,**data["finding"])


def finalize_due(limit=60):
    now=timezone.now()
    due=Q(status="cancelled")|Q(finishes__lte=now-timedelta(minutes=getattr(settings,"CLASSROOM_GRACE",5)))
    if qa_timing.model():
        due=(due & Q(review_clock__isnull=True))|Q(status="cancelled")|qa_timing.expired("review_clock__",now)
    due=(due & Q(extra_until__isnull=True))|Q(extra_until__lte=now)|Q(status="cancelled")
    rows=scheduled().filter(due).exclude(Exists(LessonFinding.objects.filter(
        booking_id=OuterRef("pk"),scheduled_start=OuterRef("begins")))).order_by("finishes","pk")
    return sum(finalize(pk) is not None for pk in rows.values_list("pk",flat=True)[:limit])
