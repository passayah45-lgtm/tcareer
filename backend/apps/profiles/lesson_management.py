import hashlib
import json
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import F, Q, OuterRef, Subquery
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.crypto import salted_hmac
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.audit.models import AuditLog
from common.english import EnglishView, StrictInput, page, validated

from .booking_models import TrialActivity, TrialProposal, scheduled
from .calendar_models import TeachingCalendar, validate_calendar_zone
from .english_offers import published
from .language_access import public_learning
from .lesson_notice import display_name, notify_other
from .models import InstructorProfile, LearnerLanguageProfile
from .teaching_calendar import free_trial_slots
from .trial_booking import overlaps
from . import qa_timing


def scope(actor):
    q = scheduled().select_related("learner", "instructor__user", "offer")
    if actor.is_active and actor.role == "student":
        saved = LearnerLanguageProfile.objects.filter(user=actor, language_id=OuterRef("offer__language_id"))
        return q.filter(learner=actor).annotate(display_zone=Subquery(saved.values("timezone")[:1]))
    if actor.is_active and actor.role == "instructor":
        saved = TeachingCalendar.objects.filter(instructor_id=OuterRef("instructor_id"))
        return q.filter(instructor__user=actor).annotate(display_zone=Subquery(saved.values("timezone")[:1]))
    raise PermissionDenied()


def token(b):
    return salted_hmac("lesson-actions", f"{b.pk}:{b.version}", algorithm="sha256").hexdigest()


def cutoff(kind):
    hours = (
        settings.ENGLISH_TRIAL_CANCEL_NOTICE_HOURS
        if kind == "cancel"
        else settings.ENGLISH_TRIAL_RESCHEDULE_NOTICE_HOURS
    )
    return timedelta(hours=max(0, hours))


def post_trial(b, actor):
    if b.status != "completed" or actor.role != "student" or not actor.is_active or b.learner_id != actor.pk:
        return None
    code = b.offer.language_id
    directory = "/language-learning/" + ("" if code == "en" else f"languages/{code}/") + "teachers"
    try:
        public_learning(code)
        offers = published(code)
        available = offers.filter(pk=b.offer_id, instructor_id=b.instructor_id).exists()
    except Http404:
        directory, available = None, False
    result = {"language": b.offer.language.name_en, "code": code, "directory": directory,
            "profile": f"{directory}/{b.offer_id}" if available else None,
            "feedback": b.report_versions.filter(published=True).exists(),
            "homework": b.homework.exclude(state="draft").exists()}
    # The optional evaluator is not installed or imported by ordinary environments.
    if available and settings.SETTINGS_MODULE=="l10_demo_settings":
        from package_demo.services import current,local_only
        local_only()
        regular=current(b.offer)
        if regular and regular.quantities:
            result["demo_packages"]=True
    return result


def project(b, actor, detail=False, family=None):
    teacher = b.learner_id != actor.pk
    now = timezone.now()
    latest = b.proposals.filter(status="pending").first()
    p = latest if latest and latest.expires_at > now else None
    teacher_name = display_name(b.teacher_name)
    learner_name = display_name(b.learner.full_name)
    base = {
        "id": str(b.pk),
        "participant": (learner_name or "Your learner") if teacher else (teacher_name or "Your teacher"),
        "teacher_name": teacher_name or None,
        "learner_name": learner_name or None,
        "start": b.begins,
        "end": b.finishes,
        "minutes": b.minutes,
        "timezone": getattr(b, "display_zone", None) or (b.teacher_timezone if teacher else b.learner_timezone),
        "status": b.status,
        "pending": bool(p),
    }
    from .classroom import continuing_session, enabled, permitted
    available = enabled()
    is_open = available and permitted(b, teacher)
    base["entry_state"] = ("ended" if (b.extra_until or b.finishes) <= now else "open" if is_open else
                           "upcoming" if available and b.status == "confirmed" and b.begins > now else "unavailable")
    qa = qa_timing.designation(b)
    if qa:
        base["local_review"] = True
        base["entry_state"] = "open" if is_open else "ended" if now >= qa_timing.deadline(qa) else "unavailable"
    active_card = hasattr(b, "active_until") and b.status == "confirmed" and b.active_from and b.active_from <= now < b.active_until
    if available and (detail or active_card):
        wrap_up = (not qa and not is_open and b.finishes <= now and permitted(b, teacher, continuation=True)
                   and continuing_session(b, actor, family))
        base["classroom_open"] = is_open or wrap_up
        if wrap_up:
            base["entry_state"] = "wrap_up"
    if not detail:
        if active_card:
            base.update(server_now=now, classroom_until=b.active_until, returning=b.previously_joined)
        return base
    if b.finishes <= now:
        base["next_lesson"] = scope(actor).filter(status="confirmed", finishes__gt=now).order_by(
            "begins", "pk").values_list("pk", flat=True).first()
    future = b.status == "confirmed" and b.begins > now
    late = b.begins - now < cutoff("cancel")
    history = [
        {
            "kind": e.kind,
            "at": e.created_at,
            "by": "System"
            if e.kind == "expired"
            else "Learner"
            if e.actor_id == b.learner_id
            else "Teacher" if e.actor_id == b.instructor.user_id else "Unknown",
            "previous": e.previous_start,
            "proposed": e.proposed_start,
        }
        for e in b.activity.order_by("-created_at")[:50]
    ]
    if len(history) < 50 and not any(e["kind"] == "confirmed" for e in history):
        history.append(
            {
                "kind": "confirmed",
                "at": b.confirmed_at,
                "by": "Learner",
                "previous": b.start,
                "proposed": None,
            }
        )
    if latest and not p:
        history.insert(
            0,
            {
                "kind": "expired",
                "at": latest.expires_at,
                "by": "System",
                "previous": b.begins,
                "proposed": latest.start,
            },
        )
    for entry in history:
        entry["actor_name"] = {"Teacher": teacher_name, "Learner": learner_name}.get(entry["by"]) or None
    return {
        **base,
        "continuation": post_trial(b, actor),
        "participant_name": (learner_name if teacher else teacher_name) or None,
        "offer": str(b.offer_id),
        "edit_token": token(b),
        "original_start": b.start,
        "can_cancel": future and (teacher or not late),
        "urgent_required": future and late and teacher,
        "can_propose": future and b.begins - now > cutoff("move") and not p,
        "proposal": None
        if not p
        else {
            "id": str(p.pk),
            "start": p.start,
            "end": p.end,
            "reason": p.reason,
            "expires": p.expires_at,
            "can_decide": p.proposer_id != actor.pk,
        },
        "activity": history,
    }


class ListFilter(StrictInput):
    view = serializers.ChoiceField(
        choices=("upcoming", "scheduled", "in_progress", "ended", "past", "cancelled", "completed"), default="upcoming"
    )
    sort = serializers.ChoiceField(choices=("earliest", "latest"), default="earliest")
    page = serializers.IntegerField(min_value=1, required=False)


class Lessons(EnglishView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk=None):
        rows = scope(request.user)
        if pk:
            family = request.auth.get("sid") if request.auth else None
            return Response(project(get_object_or_404(rows, pk=pk), request.user, True, family))
        args = validated(ListFilter, request.query_params.dict())
        now = timezone.now()
        family = request.auth.get("sid") if request.auth else None
        from .classroom import dashboard_timeline
        if args["view"] in ("upcoming", "scheduled", "in_progress", "ended", "past"):
            rows = dashboard_timeline(rows,request.user,family,now)
            if args["view"] in ("upcoming", "scheduled"):
                rows = rows.filter(Q(active_from__gt=now)|Q(active_from__isnull=True),status="confirmed",active_until__gt=now)
            elif args["view"] == "in_progress":
                rows = rows.filter(status="confirmed",active_from__lte=now,active_until__gt=now)
            elif args["view"] == "ended":
                rows = rows.filter(active_until__lte=now).exclude(status="cancelled")
            else:
                rows = rows.filter(Q(active_until__lte=now) | ~Q(status="confirmed"))
        else:
            rows = rows.filter(status=args["view"])
        return page(
            request,
            rows.order_by("begins" if args["sort"] == "earliest" else "-begins", "pk"),
            lambda b: project(b, request.user, family=family),
        )


class Action(StrictInput):
    action = serializers.ChoiceField(choices=("cancel", "propose", "accept", "decline"))
    key = serializers.UUIDField()
    edit_token = serializers.RegexField(r"^[0-9a-f]{64}$")
    reason = serializers.CharField(max_length=500, required=False, allow_blank=True)
    urgent = serializers.BooleanField(default=False)
    start = serializers.DateTimeField(required=False)
    proposal = serializers.UUIDField(required=False)

    def validate(self, d):
        action = d["action"]
        if ("start" in d) != (action == "propose") or ("proposal" in d) != (
            action in ("accept", "decline")
        ):
            raise serializers.ValidationError("Check the lesson action.")
        if action == "propose" and not d.get("reason"):
            raise serializers.ValidationError({"reason": "Complete this field."})
        if d["urgent"] and action != "cancel":
            raise serializers.ValidationError("Check the lesson action.")
        return d


def possible(b, start, now):
    if not b.learner.is_active or b.learner.role != "student":
        return False
    if not now < start <= now + timedelta(days=settings.ENGLISH_TRIAL_HORIZON_DAYS):
        return False
    offer = (
        published()
        .select_for_update(of=("self",))
        .filter(pk=b.offer_id, price=0, trial_minutes=b.minutes, currency_id=b.currency)
        .first()
    )
    cal = (
        TeachingCalendar.objects.select_for_update()
        .filter(instructor_id=b.instructor_id, active=True)
        .first()
    )
    if not offer or not cal:
        return False
    day = start.astimezone(validate_calendar_zone(cal.timezone)).date()
    end = start + timedelta(minutes=b.minutes)
    return (start, end) in free_trial_slots(
        offer.pk, now=now, first_date=day, days=1, include_occupied=True
    ) and not overlaps(start, end).exclude(pk=b.pk).filter(
        Q(instructor_id=b.instructor_id) | Q(learner_id=b.learner_id)
    ).exists()


def update_proposal(p, status):
    p.status = status
    p.save(update_fields=["status", "updated_at"])


def event(b, actor, kind, before, d, fingerprint, proposed=None, outcome="ok", proposal=None):
    TrialActivity.objects.create(
        booking=b,
        actor=actor,
        kind=kind,
        previous_status="confirmed",
        new_status=b.status,
        previous_start=before,
        proposed_start=proposed,
        private_reason=d.get("reason", "") if kind == "cancelled" else "",
        emergency=d["urgent"],
        key=d["key"],
        fingerprint=fingerprint,
        outcome=outcome,
    )
    AuditLog.objects.create(
        actor=actor,
        action="english_trial_" + kind,
        target_type="TrialBooking",
        target_id=str(b.pk),
        metadata={"version": b.version, "emergency": d["urgent"]},
    )
    notify_other(b, actor, kind, before, proposal)


def feedback(code):
    return Response({"result": "updated"}) if code == "ok" else Response({"code": code}, status=409)


@transaction.atomic
def apply(actor, pk, d):
    # Both roles acquire participant locks in the same order as new confirmations.
    seed = get_object_or_404(scope(actor), pk=pk)
    users = get_user_model().objects.select_for_update()
    learner = users.get(pk=seed.learner_id)
    teacher = users.get(pk=seed.instructor.user_id)
    actor = learner if actor.pk == learner.pk else teacher
    InstructorProfile.objects.select_for_update().get(pk=seed.instructor_id)
    b = get_object_or_404(scope(actor).select_for_update(of=("self",)), pk=pk)
    fp = hashlib.sha256(json.dumps(d, sort_keys=True, default=str).encode()).hexdigest()
    old = b.activity.filter(actor=actor, key=d["key"]).first()
    if old:
        return feedback(old.outcome if old.fingerprint == fp else "trial_key_changed")
    if token(b) != d["edit_token"] or b.status != "confirmed":
        return feedback("lesson_changed")
    now = timezone.now()
    before = b.begins
    p = b.proposals.filter(status="pending").first()
    action = d["action"]
    if p and p.expires_at <= now:
        update_proposal(p, "expired")
        b.version += 1
        b.save(update_fields=["version", "updated_at"])
        decision = action in ("accept", "decline")
        event(
            b,
            actor,
            "expired",
            before,
            {**d, "urgent": False, "key": d["key"] if decision else None},
            fp,
            p.start,
            "lesson_expired",
            p,
        )
        if decision:
            return feedback("lesson_expired")
        # Urgent cancellation must never wait for administrative action or a retry.
        p = None
    proposed = None
    outcome = "ok"
    if action == "cancel":
        if actor.pk == teacher.pk and not d.get("reason"):
            raise serializers.ValidationError({"reason": "Complete this field."})
        if d["urgent"] and actor.pk != teacher.pk:
            raise PermissionDenied()
        if before <= now or (before - now < cutoff("cancel") and not d["urgent"]):
            return feedback("lesson_cutoff")
        if p:
            update_proposal(p, "withdrawn")
        b.status = "cancelled"
        kind = "cancelled"
    elif action == "propose":
        if p:
            return feedback("lesson_changed")
        proposed = d["start"]
        if proposed <= now:
            return feedback("lesson_cutoff")
        expires = min(before, proposed) - cutoff("move")
        if expires <= now:
            return feedback("lesson_cutoff")
        if proposed == before or not possible(b, proposed, now):
            return feedback("lesson_time_unavailable")
        p = TrialProposal.objects.create(
            booking=b,
            proposer=actor,
            start=proposed,
            end=proposed + timedelta(minutes=b.minutes),
            expires_at=expires,
            reason=d["reason"],
        )
        kind = "proposed"
    else:
        if not p or p.pk != d["proposal"]:
            return feedback("lesson_changed")
        if p.proposer_id == actor.pk:
            raise PermissionDenied()
        proposed = p.start
        kind = "declined"
        if action == "accept":
            if min(before, proposed) - now <= cutoff("move") or not possible(b, proposed, now):
                kind, outcome = "conflicted", "lesson_time_unavailable"
            else:
                try:
                    with transaction.atomic():
                        b.scheduled_start, b.scheduled_end = p.start, p.end
                        b.extra_from = b.extra_until = None
                        b.save(update_fields=["scheduled_start", "scheduled_end","extra_from","extra_until"])
                    kind = "accepted"
                except IntegrityError as exc:
                    if getattr(
                        getattr(exc.__cause__, "diag", None), "constraint_name", None
                    ) not in {
                        "trial_instructor_confirmed_disjoint",
                        "lesson_instructor_occupancy", "lesson_learner_occupancy",
                        "trial_learner_confirmed_disjoint",
                        "trial_learner_extended_disjoint", "trial_instructor_extended_disjoint",
                    }:
                        raise
                    b.refresh_from_db()
                    kind, outcome = "conflicted", "lesson_time_unavailable"
        update_proposal(p, kind)
    b.version += 1
    b.save(update_fields=["version", "status", "updated_at"])
    if kind in ("accepted", "cancelled"):
        from .classroom import close_booking
        close_booking(b)
    event(b, actor, kind, before, d, fp, proposed, outcome, p)
    return feedback(outcome)


class LessonAction(EnglishView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        return apply(request.user, pk, validated(Action, request.data))


class CancellationInvestigation(EnglishView):
    permission_classes = [IsAuthenticated]

    def get(self, request, teacher_id):
        if not (
            request.user.is_active
            and request.user.is_staff
            and request.user.has_perm("profiles.review_trial_cancellations")
        ):
            raise PermissionDenied()
        events = TrialActivity.objects.filter(
            booking__instructor_id=teacher_id,
            kind="cancelled",
            actor_id=F("booking__instructor__user_id"),
        ).order_by("-created_at", "pk")
        AuditLog.objects.create(
            actor=request.user,
            action="trial_cancellations_inspected",
            target_type="InstructorProfile",
            target_id=str(teacher_id),
        )
        return page(
            request,
            events,
            lambda e: {
                "date": e.created_at,
                "lesson": e.previous_start,
                "urgent": e.emergency,
                "reason": e.private_reason,
            },
        )
