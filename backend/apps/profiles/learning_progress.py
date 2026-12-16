"""Read-only, participant-scoped projections. Archive links retain their own authorization."""

from django.db.models import Count, Exists, F, Func, IntegerField, OuterRef, Q, Subquery, Sum
from django.db.models.functions import Cast, Coalesce
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated

from common.english import EnglishView, StrictInput, validated
from . import qa_timing
from django.conf import settings
from .classroom import dashboard_timeline
from .classroom_models import AttendanceConfirmation, ClassroomActivity, ClassroomEvent, LessonFinding
from .lesson_management import scope
from .lesson_notice import display_name
from .lesson_reports import private
from .postlesson_models import FeedbackReadReceipt, LessonReportVersion, LessonHomework, HomeworkEvent


class Filters(StrictInput):
    view = serializers.ChoiceField(choices=("overview","lessons","skills","words","corrections","feedback","homework","people"), default="overview")
    demo = serializers.BooleanField(default=False)
    page = serializers.IntegerField(min_value=1, max_value=100000, default=1)
    search = serializers.CharField(max_length=100, required=False)
    feedback_state = serializers.ChoiceField(choices=("published","draft"),required=False)
    relationship = serializers.UUIDField(required=False)
    since = serializers.DateTimeField(required=False)
    until = serializers.DateTimeField(required=False)
    status = serializers.ChoiceField(choices=("confirmed","completed","no_show","cancelled"),required=False)


def current_reports(ids):
    latest = LessonReportVersion.objects.filter(booking_id=OuterRef("booking_id"),published=True).order_by("-sequence")
    return LessonReportVersion.objects.filter(booking_id__in=ids,published=True,pk=Subquery(latest.values("pk")[:1]))


def current_drafts(ids):
    latest = LessonReportVersion.objects.filter(booking_id=OuterRef("booking_id")).order_by("-sequence")
    return LessonReportVersion.objects.filter(booking_id__in=ids,published=False,pk=Subquery(latest.values("pk")[:1]))


def homework_buckets(teacher):
    working = ("in_progress", "revision_requested")
    submitted = ("submitted", "under_review")
    if teacher:
        return {"drafts": ("draft",), "with_learner": ("assigned", *working),
                "awaiting_review": submitted, "reviewed": ("reviewed",)}
    return {"new": ("assigned",), "in_progress": working, "history": (*submitted, "reviewed")}


def read_by(learner):
    return Exists(FeedbackReadReceipt.objects.filter(revision_id=OuterRef("pk"), learner=learner))


def workspace_counts(ids, teacher, reports, drafts, actor):
    homework = LessonHomework.objects.filter(booking_id__in=ids).aggregate(**{
        key: Count("pk", filter=Q(state__in=states)) for key, states in homework_buckets(teacher).items()
    })
    if teacher:
        feedback = {"drafts": drafts.count(), "published": reports.count()}
    else:
        feedback = reports.aggregate(new=Count("pk", filter=~read_by(actor)),
                                     previous=Count("pk", filter=read_by(actor)))
    return {"homework": homework, "feedback": feedback}


def index_rows(rows,page,convert):
    offset = (page-1)*12
    return {"count":rows.count(),"rows":[convert(r) for r in rows[offset:offset+12]]}


def verified_time(ended,local):
    # Verified connection intervals only, clipped to the matching lesson generation.
    from django.db.models.functions import Greatest, Least
    cutoff = LessonFinding.objects.filter(booking_id=OuterRef("room__booking_id"),scheduled_start=OuterRef("room__start"))
    closed = ClassroomEvent.objects.filter(room_id=OuterRef("room_id"),kind="terminated").order_by("created_at")
    rows = ClassroomEvent.objects.filter(room__booking_id__in=ended.values("pk"),kind__in=("joined","reconnected","coverage_gap"),
        lease__user_id=F("room__booking__learner_id"),verified_through__isnull=False,
        room__start=Coalesce("room__booking__scheduled_start","room__booking__start"),
        room__end=Coalesce("room__booking__scheduled_end","room__booking__end")).annotate(
        stops=Subquery(cutoff.values("closed_at")[:1])).filter(stops__isnull=False)
    begin = F("room__start")
    if local:
        rows=rows.exclude(room__booking__review_clock__isnull=False,room__booking__review_clock__started_at__isnull=True)
        begin=Coalesce("room__booking__review_clock__started_at","room__start")
    rows=rows.annotate(a=Greatest("created_at",begin),z=Least("verified_through","stops",Subquery(closed.values("created_at")[:1])))
    total=0.0
    previous=through=None
    for learner,a,z in rows.order_by("room__booking__learner_id","a").values_list("room__booking__learner_id","a","z").iterator():
        if previous!=learner:through=None
        total+=max(0,(z-max(a,through or a)).total_seconds())
        previous,through=learner,max(through or a,z)
    return int(total) if previous is not None else None


def totals(hist, upcoming, demo):
    ids=hist.values("pk")
    finished=hist.exclude(status="cancelled")
    finding=LessonFinding.objects.filter(booking_id=OuterRef("pk"),scheduled_start=OuterRef("begins"))
    reviewed=AttendanceConfirmation.objects.filter(booking_id=OuterRef("pk"),correction__isnull=True,local_qa=demo)
    attended=finished.annotate(result=Coalesce(Subquery(reviewed.values("outcome")[:1]),Subquery(finding.values("outcome")[:1]))).filter(result="attended").count()
    observations=LessonFinding.objects.filter(booking_id__in=finished.values("pk"),scheduled_start=Coalesce("booking__scheduled_start","booking__start"))
    shared=observations.filter(original_seconds__isnull=False).aggregate(n=Sum(F("original_seconds")+Coalesce("extra_seconds",0)))["n"]
    extra=finished.filter(extra_until__isnull=False).aggregate(n=Sum(F("extra_until")-F("extra_from")))["n"]
    reports=current_reports(ids)
    rep=reports.aggregate(reports=Count("pk"),**{k:Sum(Func(F("content__"+k),function="jsonb_array_length",output_field=IntegerField())) for k in ("words","corrections")})
    hw=LessonHomework.objects.filter(booking_id__in=ids).exclude(state="draft")
    work=hw.aggregate(assigned=Count("pk"),submitted=Count("pk",filter=Exists(HomeworkEvent.objects.filter(assignment_id=OuterRef("pk"),action="submit"))),
                      reviewed=Count("pk",filter=Q(state="reviewed")),revision=Count("pk",filter=Q(state="revision_requested")))
    acts=ClassroomActivity.objects.filter(room__booking_id__in=ids,state="completed",answers__isnull=False)
    kinds=list(acts.values("definition__kind").annotate(count=Count("pk")).order_by("definition__kind"))
    scores=acts.filter(released=True).aggregate(**{k:Sum(Cast("grade__"+k,IntegerField())) for k in ("correct","incorrect","possible")})
    return dict(historical=hist.count(),upcoming=upcoming.count(),attended=attended,verified_seconds=verified_time(finished,demo),
                together_seconds=shared,extra_minutes=int(extra.total_seconds()/60) if extra else 0,activities=kinds,
                scores=scores,homework=work,**rep)


class LearningProgress(EnglishView):
    permission_classes=[IsAuthenticated]

    def get(self,request):
        d=validated(Filters,request.query_params.dict())
        actor=request.user
        rows=scope(actor)
        local=qa_timing.model() is not None
        if d["demo"] and not local:raise PermissionDenied()
        if getattr(settings,"CLASSROOM_LOCAL",False) and not d["demo"]:rows=rows.none()
        teacher=actor.role=="instructor"
        now=timezone.now()
        rows=dashboard_timeline(rows,actor,None,now)
        future=rows.filter(status="confirmed",active_until__gt=now).filter(Q(active_from__gt=now)|Q(active_from__isnull=True))
        historical=rows.filter(Q(active_until__lte=now)|~Q(status="confirmed"))
        view=d["view"]
        draft_view = d.get("feedback_state") == "draft"
        if draft_view and (not teacher or view != "feedback"):
            raise PermissionDenied()
        if view=="overview":
            return private(dict(qa_available=local,demo=d["demo"],**totals(historical,future,d["demo"])))
        if d.get("relationship"):
            by="learner_id" if teacher else "instructor_id"
            partner=rows.filter(pk=d["relationship"]).values(by)[:1]
            rows=rows.filter(**{by:Subquery(partner)})
        if d.get("since"):rows=rows.filter(begins__gte=d["since"])
        if d.get("until"):rows=rows.filter(begins__lt=d["until"])
        if d.get("status"):rows=rows.filter(status=d["status"])
        if view=="lessons":rows=rows.filter(Q(active_until__lte=now)|~Q(status="confirmed"))
        term=d.get("search","")
        if term and view in ("lessons","people"):
            rows=rows.filter(**{("learner__full_name__icontains" if teacher else "teacher_name__icontains"):term})
        ids=rows.order_by().values("pk")
        reports=current_drafts(ids) if draft_view else current_reports(ids)
        hw=LessonHomework.objects.filter(booking_id__in=ids)
        if not teacher or view!="homework":hw=hw.exclude(state="draft")
        page=d["page"]
        if view=="people":
            by="learner_id" if teacher else "instructor_id"
            people=rows.order_by().values(by).annotate(lessons=Count("pk"))
            latest=rows.filter(**{by:OuterRef(by)}).order_by("-begins","pk")
            pair_key="booking__"+by
            feedback=reports.filter(**{pair_key:OuterRef(by)}).order_by("-created_at")
            waiting=hw.filter(**{pair_key:OuterRef(by)},state__in=("submitted","under_review")).order_by("due","pk")
            people=people.annotate(booking=Subquery(latest.values("pk")[:1]),name=Subquery(latest.values("teacher_name")[:1]),
                                   learner_name=Subquery(latest.values("learner__full_name")[:1]),
                                   following=Subquery(latest.filter(status="confirmed",begins__gt=now).order_by("begins","pk").values("pk")[:1]),
                                   feedback_booking=Subquery(feedback.values("booking_id")[:1]),review_booking=Subquery(waiting.values("booking_id")[:1]))
            result=index_rows(people.order_by(by),page,lambda p:dict(booking=p["booking"],name=display_name(p["learner_name"] if teacher else p["name"]),lessons=p["lessons"],following=p["following"],
                feedback_booking=p["feedback_booking"],review_booking=p["review_booking"]))
        elif view=="lessons":
            report=reports.filter(booking_id=OuterRef("pk"))
            finding=LessonFinding.objects.filter(booking_id=OuterRef("pk"),scheduled_start=OuterRef("begins"))
            review=AttendanceConfirmation.objects.filter(booking_id=OuterRef("pk"),correction__isnull=True,local_qa=d["demo"])
            rows=rows.annotate(topic=Subquery(report.values("content__topic")[:1]),feedback=Exists(report),
                automatic=Subquery(finding.values("outcome")[:1]),assessment=Subquery(review.values("outcome")[:1]),
                work=Subquery(hw.filter(booking_id=OuterRef("pk")).order_by("-created_at").values("state")[:1]),
                activities=Subquery(ClassroomActivity.objects.filter(room__booking_id=OuterRef("pk"),state="completed",answers__isnull=False).values("room__booking_id").annotate(n=Count("pk")).values("n")[:1]))
            result=index_rows(rows.order_by("-begins","pk"),page,lambda b:dict(booking=b.pk,name=display_name(b.learner.full_name if teacher else b.teacher_name),
                date=b.begins,zone=b.display_zone or (b.teacher_timezone if teacher else b.learner_timezone),minutes=b.minutes,status=b.status,
                topic=b.topic,automatic=b.automatic,assessment=b.assessment,feedback=b.feedback,homework=b.work,activities=b.activities or 0))
        elif view=="homework":
            if term:hw=hw.filter(Q(definition__title__icontains=term)|Q(state__icontains=term))
            result=index_rows(homework_rows(hw.order_by("-created_at","pk"),rows,teacher),page,homework_item)
        else:
            if view!="feedback":
                reports=reports.filter(**{"content__"+view+"__0__isnull":False})
            if term:reports=reports.filter(**{"content__"+("summary" if view=="feedback" else view)+"__icontains":term})
            key="summary" if view=="feedback" else view
            zone=rows.filter(pk=OuterRef("booking_id")).values("display_zone")[:1]
            include_read = view == "feedback" and not teacher
            if include_read:
                reports = reports.annotate(viewed=read_by(actor))
            records=reports.annotate(zone=Coalesce(Subquery(zone),F("booking__teacher_timezone" if teacher else "booking__learner_timezone"))).order_by("-created_at","pk").values(
                "booking_id","created_at","zone","booking__teacher_name","content__"+key,*(["viewed"] if include_read else []))
            result=index_rows(records,page,lambda r:dict(booking=r["booking_id"],name=display_name(r["booking__teacher_name"]),date=r["created_at"],
                zone=r["zone"],entries=r["content__"+key],**({"private_draft":True} if draft_view else {}),
                **({"viewed":r["viewed"]} if include_read else {})))
        return private(dict(qa_available=local,demo=d["demo"],**result))


def homework_rows(q,bookings,teacher):
    saved=bookings.filter(pk=OuterRef("booking_id")).values("display_zone")[:1]
    return q.annotate(zone=Coalesce(Subquery(saved),F("booking__teacher_timezone" if teacher else "booking__learner_timezone")),
        partner=F("booking__learner__full_name" if teacher else "booking__teacher_name"),
        lesson_date=Coalesce("booking__scheduled_start","booking__start")).values(
        "pk","booking_id","definition__title","state","due","zone","partner","lesson_date")


def homework_item(row):
    return dict(assignment=row["pk"],booking=row["booking_id"],title=row["definition__title"],status=row["state"],due=row["due"],zone=row["zone"],
                name=display_name(row["partner"]),date=row["lesson_date"])


class LearningDashboard(EnglishView):
    permission_classes=[IsAuthenticated]

    def get(self,request):
        from .english_chat import enabled as messaging_enabled, threads
        from .lesson_management import project
        actor=request.user
        teacher=actor.role=="instructor"
        now=timezone.now()
        family=request.auth.get("sid") if request.auth else None
        scope_rows=scope(actor)
        rows=dashboard_timeline(scope_rows.filter(status="confirmed"),actor,family,now)
        if qa_timing.model():rows=rows.select_related("review_clock")
        current=rows.filter(active_from__lte=now,active_until__gt=now).order_by("active_until","pk").first()
        future=rows.filter(Q(active_from__isnull=True)|Q(active_from__gt=now),active_until__gt=now).order_by("begins","pk")
        next_lesson=future.first()
        card=current or next_lesson
        detail=project(card,actor,family=family) if card else None
        if card:
            from apps.geo.lesson_currency import UNITS, equivalent, lesson_rate
            target=request.query_params.get("display_currency")
            detail["listing"]={"price":format(card.price,"f"),"currency":card.currency}
            if target:
                if target not in UNITS:
                    raise serializers.ValidationError({"display_currency":"Choose USD or GNF."})
                detail["listing"]["equivalent"]=equivalent(card.price,card.currency,target,
                    lesson_rate() if card.price and card.currency!=target else None)
        if card and messaging_enabled():
            detail["thread"]=threads(actor).filter(learner_id=card.learner_id,offer_id=card.offer_id).values_list("pk",flat=True).first()
        ids=scope_rows.values("pk")
        tasks=LessonHomework.objects.filter(booking_id__in=ids,state__in=(("submitted","under_review") if teacher else
            ("assigned","in_progress","revision_requested"))).order_by(F("due").asc(nulls_last=True),"pk")
        pubs=current_reports(ids)
        drafts=current_drafts(ids)
        base=dict(qa_available=qa_timing.model() is not None,clock=now,current=bool(current),lesson=detail,
            totals=dict(upcoming=future.count(),homework=tasks.count(),reports=pubs.count()),
            upcoming=[dict(booking=b.pk,name=display_name(b.learner.full_name if teacher else b.teacher_name),date=b.begins,minutes=b.minutes,
                zone=b.display_zone or (b.teacher_timezone if teacher else b.learner_timezone)) for b in future[:4]],
            messaging=messaging_enabled())
        if request.query_params.get("summary_only") == "1":
            return private({**base, "summaries":workspace_counts(ids,teacher,pubs,drafts,actor)})
        # Keep the existing detailed response for earlier API consumers.
        return private(dict(**base,homework=[homework_item(h) for h in homework_rows(tasks,scope_rows,teacher)[:5]],
            reports=[dict(booking=r["booking_id"],title=r["content__topic"] or "Lesson feedback",date=r["lesson_date"],
                          name=display_name(r["partner"]),zone=r["zone"]) for r in
                pubs.annotate(partner=F("booking__learner__full_name" if teacher else "booking__teacher_name"),
                              lesson_date=Coalesce("booking__scheduled_start","booking__start"),
                              zone=Coalesce(Subquery(scope_rows.filter(pk=OuterRef("booking_id")).values("display_zone")[:1]),
                                            F("booking__teacher_timezone" if teacher else "booking__learner_timezone")))
                .order_by("-created_at","pk").values("booking_id","content__topic","lesson_date","partner","zone")[:5]],
            drafts=list(drafts.order_by("-created_at").values_list("booking_id",flat=True)[:5]) if teacher else []))

