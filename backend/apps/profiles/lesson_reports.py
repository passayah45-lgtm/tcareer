from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers as s
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from common.english import EnglishView, StrictInput, conflict, validated
from apps.notifications.models import NotificationCategory, NotificationPreference, NotificationService, NotificationType
from . import qa_timing
from .lesson_management import scope
from .postlesson_models import FeedbackReadReceipt, LessonReportVersion
from .lesson_notice import display_name
from .classroom_models import ClassroomActivity, LessonFinding, TeachingPage


def participant_booking(actor, pk, lock=False):
    q = scope(actor)
    return get_object_or_404(q.select_for_update(of=("self",)) if lock else q, pk=pk)


def writable(b):
    clock = qa_timing.designation(b)
    start = clock.started_at if clock else b.begins
    return bool(b.status in ("confirmed", "completed") and start and start <= timezone.now())


def notice(b, recipient, title, anchor, event_id):
    category = NotificationCategory.COURSE_UPDATES
    if NotificationPreference.objects.filter(user=recipient, category=category, in_app_enabled=False).exists():
        return
    root = "/language-learning" if recipient.pk == b.learner_id else "/instructor/language-teaching"
    NotificationService.notify(recipient, NotificationType.LESSON_LEARNING_UPDATE, title,
                               "Open your lesson materials for details.", f"{root}/lessons/{b.pk}/materials#{anchor}",
                               {"category": category}, event_key=f"learning:{event_id}:{recipient.pk}")


def private(data):
    return Response(data, headers={"Cache-Control":"private, no-store"})


class FactualReport(EnglishView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        from .attendance import deadline, participation
        from .lesson_insights import finalize
        b = participant_booking(request.user, pk)
        now = timezone.now()
        finding = LessonFinding.objects.filter(booking=b, scheduled_start=b.begins).first()
        if not finding and (b.status == "cancelled" or now >= deadline(b, now)):
            finding = finalize(b.pk)
        if not finding:
            return private({"report": None})
        # Use the same released-results projection for both participants.
        activity = participation(b, False)
        qa = qa_timing.designation(b)
        published = b.report_versions.filter(published=True).order_by("-sequence").values_list("content",flat=True).first() or {}
        authored = {k:published[k] for k in ("topic","objectives","practice") if isinstance(published.get(k),str) and published[k]}
        for k,fields in (("skills",("skill","assessment")),("words",("word",)),("corrections",("original","corrected"))):
            if isinstance(published.get(k),list):
                authored[k]=[{field:item[field] for field in fields if isinstance(item.get(field),str)}
                             for item in published[k] if isinstance(item,dict)]
        return private({"report": {
            "start": (qa.started_at if qa else None) or b.begins,
            "zone": b.display_zone or (b.teacher_timezone if request.user.pk==b.instructor.user_id else b.learner_timezone),
            "teacher_contributions": authored,
            "teacher": display_name(b.teacher_name), "learner": display_name(b.learner.full_name), "minutes": b.minutes,
            "attendance": finding.outcome, "original_seconds": finding.original_seconds,
            "extra_seconds": finding.extra_seconds,
            "extra_minutes": int((b.extra_until-b.extra_from).total_seconds()//60) if b.extra_until else 0,
            "activities": activity["started"], "activities_ended": activity["ended"], "submissions": activity["responses"],
            "work": activity["work"], "files": activity["files"],
            "unsubmitted": list(ClassroomActivity.objects.filter(room__booking=b,answers__isnull=True)
                                .exclude(state="draft").order_by("pk").values_list("definition__title",flat=True)),
            "pages": list(TeachingPage.objects.filter(room__booking=b, deleted_at=None)
                          .order_by("room__created_at","position","pk").values_list("title", flat=True)),
            "homework": list(b.homework.exclude(state="draft").order_by("created_at","pk")
                             .values_list("definition__title", flat=True)),
        }})


def textfield(limit=2500):
    return s.CharField(max_length=limit, required=False, allow_blank=True)


SKILLS=("speaking","listening","reading","writing","grammar","vocabulary","pronunciation")

class Skill(StrictInput):
    skill=s.ChoiceField(choices=SKILLS)
    assessment=s.ChoiceField(choices=["Strength demonstrated","Developing","Needs more practice","Not assessed"])
    explanation=textfield(1000)

class Correction(StrictInput):
    original=textfield(500)
    corrected=textfield(500)
    explanation=textfield(1000)
    topic=textfield(120)
    practice=textfield(500)

class Vocabulary(StrictInput):
    word=textfield(160)
    definition=textfield(1000)
    example=textfield(1000)
    pronunciation=textfield(180)
    usage=textfield(500)
    practice=textfield(500)

class ReportContent(StrictInput):
    skills=Skill(many=True,max_length=7,required=False)
    corrections=Correction(many=True,max_length=20,required=False)
    words=Vocabulary(many=True,max_length=24,required=False)
    resource=s.ChoiceField(choices=["","Teaching pages and notes","Released activities and results","Shared resources"],required=False,allow_blank=True)

    def validate_skills(self, value):
        if len({v["skill"] for v in value})!=len(value):
            raise s.ValidationError("Choose each skill only once.")
        return value

    topic = textfield(160)
    objectives = textfield()
    topics = textfield()
    summary = textfield()
    strengths = textfield()
    improve = textfield()
    vocabulary = textfield()
    grammar = textfield()
    speaking = textfield()
    listening = textfield()
    reading = textfield()
    writing = textfield()
    pronunciation = textfield()
    practice = textfield()
    next_topic = textfield()
    feedback = textfield()


class ReportWrite(StrictInput):
    previous = s.UUIDField(allow_null=True)
    request_id = s.UUIDField()
    action = s.ChoiceField(choices=["draft","publish"])
    content = ReportContent()


def report_view(b, teacher):
    rows = LessonReportVersion.objects.filter(booking=b).order_by("-sequence")
    pub = rows.filter(published=True)
    latest = pub.first()
    first = pub.last() if latest else None
    zone=b.display_zone or (b.teacher_timezone if teacher else b.learner_timezone)
    data = {"publication": {"revision": latest.pk, "content": latest.content, "timezone":zone, "published_at":first.created_at,
                            "updated_at":latest.created_at if latest!=first else None} if latest else None}
    if teacher:
        head = rows.first()
        data.update(token=head.pk if head else None, draft=head.content if head else {},
                    can_write=writable(b), unpublished=bool(head and not head.published))
    return data


class FeedbackViewed(EnglishView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk, revision):
        booking = participant_booking(request.user, pk)
        if booking.learner_id != request.user.pk:
            raise PermissionDenied()
        # A later publication must not be acknowledged by a delayed older tab.
        published = get_object_or_404(booking.report_versions, pk=revision, published=True)
        FeedbackReadReceipt.objects.get_or_create(revision=published, learner=request.user)
        return private({"viewed": True})


class LessonReport(EnglishView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        b = participant_booking(request.user,pk)
        return private(report_view(b,request.user.pk==b.instructor.user_id))

    @transaction.atomic
    def post(self, request, pk):
        b = participant_booking(request.user, pk, lock=True)
        if request.user.pk != b.instructor.user_id:
            raise PermissionDenied()
        d = validated(ReportWrite, request.data)
        rows = LessonReportVersion.objects.filter(booking=b)
        publish = d["action"]=="publish"
        replay = rows.filter(request_id=d["request_id"]).first()
        if replay:
            if (replay.previous,replay.content,replay.published)!=(d["previous"],d["content"],publish):
                conflict("report_changed","Reload the report before saving.")
            return private(report_view(b,True))
        if not writable(b):
            conflict("report_closed","You cannot change feedback for this lesson now.")
        latest = rows.order_by("-sequence").first()
        if (latest.pk if latest else None)!=d["previous"]:
            conflict("report_changed","Your report has changed. Reload before saving.")
        if publish:
            content = d["content"]
            has_text = any(isinstance(v, str) and v.strip() for v in content.values())
            has_assessment = any(v["assessment"] != "Not assessed" or v.get("explanation")
                                 for v in content.get("skills", []))
            if not (has_text or has_assessment or content.get("words") or content.get("corrections")):
                raise s.ValidationError({"content":"Choose an assessment or add feedback before publishing."})
            for key,required in [("corrections",("original","corrected","explanation")),("words",("word","definition","example"))]:
                if any(not all(row.get(k) for k in required) for row in d["content"].get(key,[])):
                    raise s.ValidationError({key:"Complete or remove the unfinished entry before publishing."})
        if not latest or latest.content!=d["content"] or (publish and not latest.published):
            version = rows.create(booking=b, author=request.user, sequence=latest.sequence+1 if latest else 1, previous=d["previous"],
                        request_id=d["request_id"], published=publish, content=d["content"])
            if publish:
                notice(b,b.learner,"Teacher feedback is available","feedback",version.pk)
        return private(report_view(b,True))
