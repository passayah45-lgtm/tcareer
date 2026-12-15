"""Private aggregate editor. GET is read-only, including before the first save."""

from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as ModelError
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from rest_framework import serializers
from rest_framework.parsers import JSONParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from common.english import EnglishView, StrictInput, conflict, require_role, validated

from .calendar_models import TeachingCalendar, validate_calendar_zone
from .english_offers import published
from .models import InstructorProfile, LanguageTeachingOffer
from .teaching_calendar import _rules, free_trial_slots, replace_rules


def fail(message):
    raise serializers.ValidationError({"non_field_errors": [message]})


class Windows(serializers.ListField):
    def __init__(self, **kwargs):
        super().__init__(max_length=16, **kwargs)

    def to_internal_value(self, value):
        if (
            not isinstance(value, list)
            or len(value) > 16
            or any(
                not isinstance(w, list) or len(w) != 2 or any(type(n) is not int for n in w)
                for w in value
            )
        ):
            fail("Check the teaching windows for this day.")
        return value


class Override(StrictInput):
    date = serializers.DateField()
    windows = Windows()


class Rules(StrictInput):
    edit_token = serializers.CharField(max_length=128)
    timezone = serializers.CharField(max_length=64)
    timezone_confirmed = serializers.BooleanField()
    active = serializers.BooleanField()
    notice_hours = serializers.IntegerField(min_value=0, max_value=4320)
    # Legacy clients echo this field. Validate its shape but never use it as policy.
    horizon_days = serializers.IntegerField(required=False, min_value=1, max_value=180)
    cutoff_hours = serializers.IntegerField(required=False, min_value=0, max_value=4320)
    weekly = serializers.ListField(min_length=7, max_length=7, child=Windows())
    overrides = serializers.ListField(max_length=60, child=Override())

    def validate(self, data):
        if any(type(self.initial_data[k]) is not bool for k in ("timezone_confirmed", "active")):
            fail("Check the submitted fields.")
        dates = {d["date"]: d["windows"] for d in data["overrides"]}
        if len(dates) != len(data["overrides"]):
            fail("Enter each date only once.")
        if data["notice_hours"] > settings.ENGLISH_TRIAL_HORIZON_DAYS * 24:
            fail("Minimum notice must fit within the advance booking window.")
        try:
            validate_calendar_zone(data["timezone"])
            normalized = _rules(dict(enumerate(data["weekly"])), dates)
        except ModelError as exc:
            fail(exc.messages[0])
        if (
            any(len(w) > 16 for w in normalized.values())
            or sum(map(len, normalized.values())) > 256
        ):
            fail("Reduce the number of teaching windows.")
        return data


def context(user):
    owner = get_user_model().objects.select_for_update().get(pk=user.pk)
    require_role(owner, "instructor")
    profile = InstructorProfile.objects.select_for_update().filter(user=owner).first()
    calendar = TeachingCalendar.objects.select_for_update().filter(instructor=profile).first()
    default = (
        LanguageTeachingOffer.objects.filter(instructor=profile, language__code="en")
        .values_list("timezone", flat=True)
        .first()
        or "UTC"
    )
    zone = calendar.timezone if calendar else default
    identity = calendar.pk if calendar else "new"
    stamp = f"{owner.pk}:{identity}:{calendar.revision if calendar else 0}:{zone}"
    token = salted_hmac("english.calendar.editor", stamp, algorithm="sha256").hexdigest()
    return profile, calendar, zone, token


def project(calendar, zone, token):
    weekly, dates = [[] for _ in range(7)], []
    if calendar:
        for day in calendar.days.order_by("date").prefetch_related("windows"):
            windows = sorted([w.start_minute, w.end_minute] for w in day.windows.all())
            if day.date is None:
                weekly[day.weekday] = windows
            else:
                dates.append({"date": day.date.isoformat(), "windows": windows})
    return {
        "timezone": zone,
        "edit_token": token,
        "active": bool(calendar and calendar.active),
        "notice_hours": calendar.notice_hours if calendar else 24,
        "horizon_days": settings.ENGLISH_TRIAL_HORIZON_DAYS,
        "cutoff_hours": calendar.cutoff_hours if calendar else 24,
        "weekly": weekly,
        "overrides": dates,
    }


class OwnerCalendar(EnglishView):
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser]

    @transaction.atomic
    def get(self, request):
        _, calendar, zone, token = context(request.user)
        return Response(project(calendar, zone, token))

    @transaction.atomic
    def put(self, request):
        profile, calendar, zone, token = context(request.user)
        d = validated(Rules, request.data)
        if not constant_time_compare(token, d["edit_token"]):
            conflict("draft_changed", "Reload your saved calendar before editing again.")
        if zone != d["timezone"] and not d["timezone_confirmed"]:
            fail("Confirm the teaching timezone change before saving.")
        if profile is None:
            profile = InstructorProfile.objects.create(user=request.user)
        replace_rules(
            actor=request.user,
            instructor_id=profile.pk,
            expected_revision=calendar.revision if calendar else 0,
            zone=d["timezone"],
            weekly=dict(enumerate(d["weekly"])),
            overrides={r["date"]: r["windows"] for r in d["overrides"]},
            active=d["active"],
            notice_hours=d["notice_hours"],
        )
        return self.get(request)


class PreviewRange(StrictInput):
    start = serializers.DateField(required=False)
    days = serializers.IntegerField(default=7, min_value=1, max_value=31)


class OwnerPreview(EnglishView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def get(self, request):
        profile, calendar, zone, _ = context(request.user)
        params = validated(PreviewRange, request.query_params.dict())
        today = timezone.now().astimezone(validate_calendar_zone(zone)).date()
        start = params.get("start", today)
        if not today - timedelta(days=7) <= start <= today + timedelta(days=180):
            fail("Choose a date within the preview range.")
        eligible = (
            published()
            .filter(instructor=profile, language__code="en", price=0)
            .values_list("pk", flat=True)
            .first()
        )
        reason = (
            "ineligible"
            if not eligible
            else "inactive"
            if not calendar or not calendar.active
            else "empty"
        )
        slots = (
            free_trial_slots(eligible, first_date=start, days=params["days"])
            if reason == "empty"
            else []
        )
        return Response(
            {
                "state": "available" if slots else reason,
                "start": start,
                "timezone": zone,
                "slots": [{"start": a, "end": b} for a, b in slots],
            }
        )
