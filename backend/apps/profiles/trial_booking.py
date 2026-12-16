import hashlib
import json
from datetime import UTC, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.crypto import salted_hmac
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.audit.models import AuditLog
from common.english import EnglishView, StrictInput, require_role, validated

from .booking_models import TrialActivity, TrialBooking, TrialRequest
from .calendar_models import TeachingCalendar, validate_calendar_zone
from .english_offers import published
from .lesson_notice import notify_other
from .models import InstructorProfile, LanguageTeachingOffer
from .teaching_calendar import free_trial_slots


def terms_token(offer):
    return salted_hmac(
        "trial-public-terms-v1", f"{offer.pk}:{offer.revision}", algorithm="sha256"
    ).hexdigest()


class Selection(StrictInput):
    offer = serializers.UUIDField()
    start = serializers.DateTimeField()
    end = serializers.DateTimeField()
    timezone = serializers.CharField(max_length=64)
    currency = serializers.ChoiceField(choices=("USD", "GNF"))
    teacher = serializers.CharField(max_length=80)
    terms = serializers.RegexField(r"^[0-9a-f]{64}$")

    def validate_timezone(self, value):
        try:
            validate_calendar_zone(value)
        except ValidationError as exc:
            raise serializers.ValidationError("Select a valid timezone.") from exc
        return value

    def validate(self, data):
        if not timedelta(0) < data["end"] - data["start"] <= timedelta(hours=2):
            raise serializers.ValidationError("Select a listed lesson time.")
        return data


def result(row):
    if not row.booking_id:
        return {"outcome": row.outcome}
    b = row.booking
    return {
        "outcome": "confirmed",
        "teacher": b.teacher_name,
        "start": b.start,
        "end": b.end,
        "timezone": b.learner_timezone,
        "minutes": b.minutes,
        "currency": b.currency,
        "price": str(b.price),
    }


def overlaps(start, end):
    from .shared_schedule import LessonSchedule
    return LessonSchedule.objects.filter(Q(begins__lt=end, finishes__gt=start) |
                              Q(extra_from__lt=end, extra_until__gt=start), status="confirmed")


def allocate(learner, data):
    # Lock the same teacher account before the offer, as in teaching-offer edits.
    ids = (
        LanguageTeachingOffer.objects.filter(pk=data["offer"])
        .values_list("instructor_id", "instructor__user_id")
        .first()
    )
    if not ids or ids[1] == learner.pk:
        return "unavailable", None
    if (
        not get_user_model()
        .objects.select_for_update()
        .filter(pk=ids[1], role="instructor", is_active=True)
        .exists()
    ):
        return "unavailable", None
    if not InstructorProfile.objects.select_for_update().filter(pk=ids[0]).exists():
        return "unavailable", None
    offer = (
        published()
        .select_for_update(of=("self",))
        .filter(pk=data["offer"], instructor_id=ids[0])
        .first()
    )
    if not offer or offer.price != 0:
        return "unavailable", None
    start, end = data["start"], data["end"]
    if (
        data["terms"] != terms_token(offer)
        or end - start != timedelta(minutes=offer.trial_minutes)
        or offer.display_name != data["teacher"]
        or offer.currency_id != data["currency"]
    ):
        return "terms_changed", None
    calendar = (
        TeachingCalendar.objects.select_for_update()
        .filter(instructor_id=ids[0], active=True)
        .first()
    )
    if not calendar:
        return "unavailable", None
    now = timezone.now()
    if not now <= start <= now + timedelta(days=settings.ENGLISH_TRIAL_HORIZON_DAYS):
        return "unavailable", None
    day = start.astimezone(validate_calendar_zone(calendar.timezone)).date()
    # Only disclose a conflict for a real offered slot, never for an arbitrary interval.
    if (start, end) not in free_trial_slots(
        offer.pk, now=now, first_date=day, days=1, include_occupied=True
    ):
        return "unavailable", None
    if (
        overlaps(start, end).filter(instructor_id=ids[0]).exists()
        or overlaps(start, end).filter(learner=learner).exists()
    ):
        return "slot_taken", None
    try:
        with transaction.atomic():
            booking = TrialBooking.objects.create(
                instructor_id=ids[0],
                learner=learner,
                offer=offer,
                teacher_name=offer.display_name,
                start=start,
                end=end,
                teacher_timezone=calendar.timezone,
                learner_timezone=data["timezone"],
                minutes=offer.trial_minutes,
                price=offer.price,
                currency=offer.currency_id,
                offer_revision=offer.revision,
            )
    except IntegrityError as exc:
        if getattr(getattr(exc.__cause__, "diag", None), "constraint_name", None) not in {
            "trial_learner_confirmed_disjoint",
            "lesson_instructor_occupancy", "lesson_learner_occupancy",
            "trial_instructor_confirmed_disjoint",
            "trial_learner_extended_disjoint", "trial_instructor_extended_disjoint",
        }:
            raise
        return "slot_taken", None
    AuditLog.objects.create(
        actor=learner,
        action="english_free_trial_confirmed",
        target_type="TrialBooking",
        target_id=str(booking.pk),
        metadata={"version": booking.version},
    )
    TrialActivity.objects.create(booking=booking,actor=learner,kind="confirmed",previous_status="",
        new_status="confirmed",previous_start=booking.start)
    notify_other(booking, learner, "confirmed")
    return "confirmed", booking


@transaction.atomic
def confirm(actor, key, data):
    learner = get_user_model().objects.select_for_update().get(pk=actor.pk)
    require_role(learner, "student")
    canonical = {
        **data,
        "offer": str(data["offer"]),
        **{field: data[field].astimezone(UTC).isoformat() for field in ("start", "end")},
    }
    fingerprint = hashlib.sha256(json.dumps(canonical, sort_keys=True).encode()).hexdigest()
    row = TrialRequest.objects.filter(learner=learner, key=key).select_related("booking").first()
    if row:
        return (
            (result(row), 200)
            if row.fingerprint == fingerprint
            else ({"outcome": "key_changed"}, 409)
        )
    outcome, booking = allocate(learner, data)
    row = TrialRequest.objects.create(
        learner=learner, key=key, fingerprint=fingerprint, outcome=outcome, booking=booking
    )
    return result(row), 201 if booking else 409


class BookingRequest(EnglishView):
    permission_classes = [IsAuthenticated]

    def get(self, request, key):
        require_role(request.user, "student")
        row = get_object_or_404(
            TrialRequest.objects.select_related("booking"), learner=request.user, key=key
        )
        return Response(result(row))

    def post(self, request, key):
        require_role(request.user, "student")
        data, status = confirm(request.user, key, validated(Selection, request.data))
        if data["outcome"] != "confirmed":
            return Response({"code": "trial_" + data["outcome"]}, status=409)
        return Response(data, status=status)
