"""Consent and extra occupancy for an existing live room; no booking terms are edited."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from common.english import EnglishView, StrictInput, validated
from . import qa_timing
from .classroom import allowed, record
from .classroom_models import ClassroomLease, LessonExtension
from .lesson_management import scope
from .models import InstructorProfile
from .teaching_calendar import covered_by_verification
from .trial_booking import overlaps

DURATIONS = (15,30,35,40,45)
REASONS = ("internet","microphone","camera","classroom","interrupted","explanation","activities","other")
WINDOW = timedelta(minutes=5)


class Proposal(StrictInput):
    minutes = serializers.ChoiceField(choices=DURATIONS)
    reason = serializers.ChoiceField(choices=REASONS)
    explanation = serializers.CharField(max_length=240, required=False)

    def validate(self, data):
        if (data["reason"] == "other") != bool(data.get("explanation")):
            raise serializers.ValidationError({"explanation":"Include a short explanation only for Other."})
        return data


class Decision(StrictInput):
    decision = serializers.ChoiceField(choices=("accept","decline"))


def original_end(b):
    qa = qa_timing.designation(b)
    if qa:
        return qa.started_at + qa_timing.DURATION if qa.started_at else None
    return b.scheduled_end or b.end


def extension_state(b, lease, now):
    end = original_end(b)
    row = LessonExtension.objects.filter(room=lease.room_id).first()
    state = {"status":"available" if end and end-WINDOW <= now < end else "unavailable","original_end":end,
             "can_act":lease.joined_before and not lease.revoked}
    if row:
        status = "expired" if row.status=="pending" and now>=row.original_end else row.status
        state.update(status=status,id=str(row.pk),mine=row.requester_id==lease.user_id,
                     minutes=row.minutes,reason=row.reason,explanation=row.explanation,
                     proposed_end=row.proposed_end)
    elif end and not covered_by_verification(end + timedelta(minutes=min(DURATIONS)), b.instructor.verified_until):
        state["status"] = "unavailable"
    elif end and end-WINDOW <= now < end and LessonExtension.objects.filter(
            room__booking=b,status__in=("declined","accepted")).exists():
        state["status"]="used"
    return state


def conflict(b, start, end, now):
    if not covered_by_verification(end, b.instructor.verified_until):
        return True
    people = Q(learner_id=b.learner_id)|Q(instructor_id=b.instructor_id)
    if overlaps(start,end).exclude(pk=b.pk).filter(people).exists():
        return True
    clocks = qa_timing.model()
    if clocks and clocks.objects.exclude(booking=b).filter(
            Q(booking__learner_id=b.learner_id)|Q(booking__instructor_id=b.instructor_id),
            booking__status="confirmed",revoked=False,started_at__lt=end,
            started_at__gt=start-qa_timing.DURATION).exists():
        return True
    from .classroom import wrap_limit
    from .booking_models import scheduled
    # A connected participant can still be using an ordinary lesson's wrap-up.
    other = scheduled().exclude(pk=b.pk).filter(people,status="confirmed",
        classroom__closed=False,classroom__classroomlease__connected=True,
        classroom__classroomlease__revoked=False,extra_until__isnull=True,finishes__lte=now)
    return any(wrap_limit(finish)>start for finish in other.values_list("finishes",flat=True))


class ExtensionAction(EnglishView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, pk, lease_id, proposal_id=None):
        data = validated(Decision if proposal_id else Proposal,request.data)
        seed = get_object_or_404(scope(request.user),pk=pk)
        # Same order as confirm/apply: learner, teacher, profile, booking. Exclusion constraints
        # additionally protect both schedules from a writer outside those services.
        # These operations never change participant keys. KEY SHARE for a concurrent
        # booking's FK must be able to commit while our exclusion check waits on it.
        users = get_user_model().objects.select_for_update(no_key=True)
        users.get(pk=seed.learner_id)
        users.get(pk=seed.instructor.user_id)
        InstructorProfile.objects.select_for_update(no_key=True).only("pk").get(pk=seed.instructor_id)
        b = get_object_or_404(scope(request.user).select_for_update(of=("self",)),pk=pk)
        lease = get_object_or_404(ClassroomLease.objects.select_related("room").select_for_update(of=("self",)),
                                  pk=lease_id,room__booking=b,user=request.user)
        if not request.auth or request.auth.get("sid")!=lease.family or not allowed(lease) or not lease.joined_before:
            raise PermissionDenied()
        now=timezone.now()
        end=original_end(b)
        if not end or not end-WINDOW <= now < end:
            return Response({"code":"lesson_cutoff"},status=409)
        row = LessonExtension.objects.filter(room=lease.room).first()
        if proposal_id:
            if not row or row.pk!=proposal_id or row.status!="pending":
                return Response({"code":"lesson_changed"},status=409)
            if row.requester_id==request.user.pk:
                raise PermissionDenied()
            row.status="declined"
            if data["decision"]=="accept":
                if conflict(b,end,row.proposed_end,now):
                    row.status="conflicted"
                else:
                    try:
                        with transaction.atomic():
                            row.status,row.responder,row.decided_at="accepted",request.user,now
                            row.save(update_fields=["status","responder","decided_at","updated_at"])
                            b.extra_from,b.extra_until=end,row.proposed_end
                            b.save(update_fields=["extra_from","extra_until"])
                        row.status="accepted"
                    except IntegrityError as exc:
                        if getattr(getattr(exc.__cause__,"diag",None),"constraint_name",None) not in (
                                "trial_instructor_extended_disjoint","trial_learner_extended_disjoint",
                                "lesson_instructor_occupancy","lesson_learner_occupancy"):
                            raise
                        row.status="conflicted"
            if timezone.now()>=end:
                transaction.set_rollback(True)
                return Response({"code":"lesson_cutoff"},status=409)
            row.responder,row.decided_at=request.user,timezone.now()
            row.save(update_fields=["status","responder","decided_at","updated_at"])
            record(lease.room,"extra_"+row.status,lease)
        else:
            if row or LessonExtension.objects.filter(room__booking=b,status__in=("accepted","declined")).exists():
                return Response({"code":"lesson_changed"},status=409)
            until=end+timedelta(minutes=data["minutes"])
            if conflict(b,end,until,now):
                return Response({"code":"extension_conflict"},status=409)
            LessonExtension.objects.create(room=lease.room,requester=request.user,original_end=end,proposed_end=until,**data)
            record(lease.room,"extra_requested",lease)
        confirmed_at=timezone.now()
        return Response({**extension_state(b,lease,confirmed_at),"server_now":confirmed_at},headers={"Cache-Control":"private, no-store"})
