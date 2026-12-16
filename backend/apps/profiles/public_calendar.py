"""Public read projection; no calendar rules, learner records or booking operations."""

from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from common.english import EnglishView, StrictInput, validated

from .calendar_models import validate_calendar_zone
from .english_offers import published
from .teaching_calendar import free_trial_slots
from .trial_booking import terms_token


class PublicWeek(StrictInput):
    week = serializers.IntegerField(min_value=0, max_value=4, default=0)
    timezone = serializers.CharField(max_length=64, default="UTC")

    def validate_timezone(self, value):
        try:
            return validate_calendar_zone(value)
        except ValidationError as exc:
            raise serializers.ValidationError("Select a valid timezone.") from exc


class PublicAvailability(EnglishView):
    permission_classes = [AllowAny]

    def get(self, request, pk):
        offer = get_object_or_404(published().only("price", "revision"), pk=pk)
        args = validated(PublicWeek, request.query_params.dict())
        if offer.price != 0:
            return Response({"trial": "paid", "days": [], "has_next": False})
        zone = args["timezone"]
        now = timezone.now()
        first = now.astimezone(zone).date() + timedelta(weeks=args["week"])
        horizon = (
            (now + timedelta(days=settings.ENGLISH_TRIAL_HORIZON_DAYS)).astimezone(zone).date()
        )
        last = min(first + timedelta(days=6), horizon)
        days = {first + timedelta(days=i): [] for i in range((last - first).days + 1)}
        if days:
            # Teacher and viewer dates can differ by two dates across the date line.
            # Generate using teacher-local rules first, then clip by actual viewer date.
            slots = free_trial_slots(
                pk, now=now, first_date=first - timedelta(days=2), days=len(days) + 4
            )
            for start, end in slots:
                local_day = start.astimezone(zone).date()
                if local_day in days:
                    days[local_day].append({"start": start, "end": end})
        response = Response(
            {
                "trial": "free",
                "terms": terms_token(offer),
                "days": [{"date": d, "slots": w} for d, w in days.items()],
                "has_next": last < horizon,
            }
        )
        return response
