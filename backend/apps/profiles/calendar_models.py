from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import IntegerRangeField, RangeOperators
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q

from common.models import BaseModel


def validate_calendar_zone(value):
    try:
        return ZoneInfo(value)
    except (ValueError, TypeError, ZoneInfoNotFoundError) as exc:
        raise ValidationError("Choose a valid teaching timezone.") from exc


class TeachingCalendar(BaseModel):
    instructor = models.OneToOneField("profiles.InstructorProfile", on_delete=models.CASCADE)
    timezone = models.CharField(max_length=64, validators=[validate_calendar_zone])
    active = models.BooleanField(default=False)
    revision = models.PositiveIntegerField(default=0)
    notice_hours = models.PositiveSmallIntegerField(default=24)
    horizon_days = models.PositiveSmallIntegerField(default=30)
    cutoff_hours = models.PositiveSmallIntegerField(default=24)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(horizon_days__range=(1, 180))
                & Q(notice_hours__lte=F("horizon_days") * 24)
                & Q(cutoff_hours__lte=F("horizon_days") * 24),
                name="english_calendar_policy_bounds",
            ),
        ]


class CalendarDay(BaseModel):
    calendar = models.ForeignKey(TeachingCalendar, on_delete=models.CASCADE, related_name="days")
    weekday = models.PositiveSmallIntegerField(null=True, blank=True)
    date = models.DateField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(weekday__isnull=False, weekday__range=(0, 6), date__isnull=True)
                    | Q(weekday__isnull=True, date__isnull=False)
                ),
                name="english_calendar_day_kind",
            ),
            models.UniqueConstraint(
                fields=("calendar", "weekday"), name="english_calendar_weekday_once"
            ),
            models.UniqueConstraint(fields=("calendar", "date"), name="english_calendar_date_once"),
        ]


class CalendarWindow(BaseModel):
    day = models.ForeignKey(CalendarDay, on_delete=models.CASCADE, related_name="windows")
    start_minute = models.PositiveSmallIntegerField()
    end_minute = models.PositiveSmallIntegerField()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(end_minute__lte=1440, start_minute__lt=F("end_minute")),
                name="english_calendar_window_bounds",
            ),
            ExclusionConstraint(
                name="english_calendar_windows_disjoint",
                expressions=[
                    ("day", RangeOperators.EQUAL),
                    (
                        models.Func(
                            "start_minute",
                            "end_minute",
                            function="int4range",
                            output_field=IntegerRangeField(),
                        ),
                        RangeOperators.OVERLAPS,
                    ),
                ],
            ),
        ]
