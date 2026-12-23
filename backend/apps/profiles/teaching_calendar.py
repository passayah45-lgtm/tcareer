"""Teacher-local rules; no reservation, payment or public write operations."""

from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.audit.models import AuditLog

from .shared_schedule import LessonSchedule
from .calendar_models import CalendarDay, CalendarWindow, TeachingCalendar, validate_calendar_zone
from .english_offers import published
from .models import InstructorProfile


class CalendarChangedError(ValidationError):
    pass


def _rules(weekly, overrides):
    days = defaultdict(list)
    for dated, rules in ((False, weekly), (True, overrides)):
        for key, windows in rules.items():
            valid_key = type(key) is date if dated else type(key) is int and 0 <= key <= 6
            if not valid_key:
                raise ValidationError("Choose a valid calendar day.")
            intervals = days[key]  # An empty date override is a closure.
            for start, end in windows:
                if (
                    type(start) is not int
                    or type(end) is not int
                    or not 0 <= start < 1440
                    or not 0 <= end <= 1440
                    or start == end
                ):
                    raise ValidationError("Choose a valid time window.")
                if start < end:
                    intervals.append((start, end))
                elif dated:
                    raise ValidationError("Enter overnight exceptions on both dates.")
                else:
                    intervals.append((start, 1440))
                    if end:
                        days[(key + 1) % 7].append((0, end))
    for windows in days.values():
        windows.sort()
        if any(b > c for (_, b), (c, _) in zip(windows, windows[1:], strict=False)):
            raise ValidationError("Teaching windows must not overlap.")
    return days


@transaction.atomic
def replace_rules(
    *,
    actor,
    instructor_id,
    expected_revision,
    zone,
    weekly,
    overrides,
    notice_hours=24,
    horizon_days=None,
    active=False,
):
    """Internal aggregate write. Lock the owner also on first calendar creation."""
    if (
        not actor.is_authenticated
        or not InstructorProfile.objects.select_for_update()
        .filter(pk=instructor_id, user=actor, user__is_active=True, user__role="instructor")
        .exists()
    ):
        raise PermissionDenied()
    validate_calendar_zone(zone)
    if horizon_days is not None and horizon_days != settings.ENGLISH_TRIAL_HORIZON_DAYS:
        raise ValidationError("The booking window is managed by T-Career.")
    horizon_days = settings.ENGLISH_TRIAL_HORIZON_DAYS
    if notice_hours > horizon_days * 24:
        raise ValidationError("Minimum notice must fit within the advance booking window.")
    calendar, _ = TeachingCalendar.objects.select_for_update().get_or_create(
        instructor_id=instructor_id, defaults={"timezone": zone}
    )
    if expected_revision != calendar.revision:
        raise CalendarChangedError("Your calendar has changed. Reload and try again.")
    days = _rules(weekly, overrides)
    calendar.timezone, calendar.active = zone, active
    calendar.notice_hours = notice_hours
    # Keep the historical horizon when the DB constraint needs it to preserve a legacy
    # cutoff. Slot generation always uses the platform horizon, not this snapshot.
    if calendar.cutoff_hours <= horizon_days * 24:
        calendar.horizon_days = horizon_days
    calendar.revision += 1
    calendar.full_clean()
    calendar.save()
    calendar.days.all().delete()
    for key, windows in days.items():
        day = CalendarDay.objects.create(
            calendar=calendar, **({"date": key} if type(key) is date else {"weekday": key})
        )
        CalendarWindow.objects.bulk_create(
            [CalendarWindow(day=day, start_minute=a, end_minute=b) for a, b in windows]
        )
    AuditLog.objects.create(
        actor=actor,
        action="english_calendar_updated",
        target_type="TeachingCalendar",
        target_id=str(calendar.pk),
        metadata={
            "revision": calendar.revision,
            "timezone": zone,
            "active": active,
            "notice_hours": notice_hours,
            "horizon_days": horizon_days,
            "cutoff_hours": calendar.cutoff_hours,
        },
    )
    return calendar


def _instant(wall, zone):
    # A unique round-trip distinguishes ordinary times from both gaps and folds.
    candidates = {wall.replace(tzinfo=zone, fold=f).astimezone(UTC) for f in (0, 1)}
    valid = [u for u in candidates if u.astimezone(zone).replace(tzinfo=None) == wall]
    return valid[0] if len(valid) == 1 else None


def _covered_by_verification(end, verified_until):
    # Match the offer and classroom's local date. A slot ending at midnight
    # occupies only the preceding day; its end is exclusive.
    return verified_until is None or timezone.localdate(end - timedelta(microseconds=1)) <= verified_until


@transaction.atomic
def free_trial_slots(offer_id, *, now=None, first_date=None, days=7, include_occupied=False):
    """Return UTC pairs. Start bounds are inclusive; horizon is elapsed UTC days."""
    if not 1 <= days <= 31:
        raise ValidationError("Choose up to 31 days.")
    now = now or timezone.now()
    if timezone.is_naive(now):
        raise ValueError("An aware instant is required")
    now = now.astimezone(UTC)
    offer = (
        published().filter(pk=offer_id, price=0)
        .values("instructor_id", "trial_minutes", "instructor__verified_until").first()
    )
    if not offer:
        return []
    slots = teaching_slots(offer["instructor_id"], offer["trial_minutes"], now=now,
                           first_date=first_date, days=days, include_occupied=include_occupied)
    return [(a, b) for a, b in slots if _covered_by_verification(b, offer["instructor__verified_until"])]


@transaction.atomic
def teaching_slots(instructor_id,minutes,*,now,first_date=None,days=7,include_occupied=False):
    if not 1<=days<=31 or not 5<=minutes<=120 or timezone.is_naive(now):
        raise ValidationError("Invalid lesson duration or date range.")
    # Rules are replaced atomically; read one coherent version across the prefetch queries.
    calendar = (
        TeachingCalendar.objects.select_for_update()
        .filter(instructor_id=instructor_id, active=True)
        .first()
    )
    if not calendar:
        return []
    ordered = _grid(calendar, minutes, now, first_date, days)
    if not ordered or include_occupied:
        return ordered
    return _without_busy(ordered, _busy([instructor_id], ordered[0][0], ordered[-1][1])[instructor_id])


def _grid(calendar, minutes, now, first_date, days, prefetched=None):
    zone = validate_calendar_zone(calendar.timezone)
    earliest = now + timedelta(hours=calendar.notice_hours)
    # Historical per-calendar values are not an expiry or an override of pilot policy.
    latest = now + timedelta(days=settings.ENGLISH_TRIAL_HORIZON_DAYS)
    first = first_date or now.astimezone(zone).date()
    if (
        first > latest.astimezone(zone).date()
        or first + timedelta(days=days) <= earliest.astimezone(zone).date()
    ):
        return []
    rules = {
        d.date if d.date is not None else d.weekday: sorted(
            (w.start_minute, w.end_minute) for w in d.windows.all()
        )
        for d in (prefetched if prefetched is not None else calendar.days.filter(
            Q(date__isnull=True) | Q(date__range=(first, first + timedelta(days=days)))
        ).prefetch_related("windows"))
    }
    intervals = []
    for i in range(days + 1):  # Look ahead for overnight lessons.
        day = first + timedelta(days=i)
        midnight = datetime.combine(day, time.min)
        for a, b in rules.get(day, rules.get(day.weekday(), [])):
            intervals.append((midnight + timedelta(minutes=a), midnight + timedelta(minutes=b)))
    duration = timedelta(minutes=minutes)
    slots = set()
    # Keep each window's start grid, but allow a whole lesson across adjacent windows.
    through = None
    next_start = None
    for start, end in reversed(intervals):
        if end != next_start:
            through = end
        next_start = start
        wall = start
        while (
            wall < end and wall.date() < first + timedelta(days=days) and wall + duration <= through
        ):
            a, b = _instant(wall, zone), _instant(wall + duration, zone)
            if a and b and earliest <= a <= latest and b - a == duration:
                slots.add((a, b))
            wall += duration
    return sorted(slots)


def _busy(instructors, start, end):
    grouped = defaultdict(list)
    rows = LessonSchedule.objects.filter(instructor_id__in=instructors, status="confirmed").filter(
        Q(begins__lt=end, finishes__gt=start) | Q(extra_from__lt=end, extra_until__gt=start))
    for teacher, a, b, extra, until in rows.values_list("instructor_id", "begins", "finishes", "extra_from", "extra_until"):
        grouped[teacher].append((a, b))
        if extra and until:
            grouped[teacher].append((extra, until))
    return grouped


def _without_busy(ordered, intervals):
    busy = iter(sorted(intervals))
    interval = next(busy, None)
    available = []
    for start, end in ordered:
        while interval and interval[1] <= start:
            interval = next(busy, None)
        if interval is None or end <= interval[0]:
            available.append((start, end))
    return available


def available_this_week(offers, now):
    """Read-only discovery snapshot. Booking still locks and revalidates the chosen slot."""
    from django.db.models import Prefetch
    stop = now + timedelta(days=7)
    terms = {
        teacher: (minutes, until)
        for teacher, minutes, until in offers.filter(price=0, language_id="en", trial_minutes__range=(5, 120))
        .values_list("instructor_id", "trial_minutes", "instructor__verified_until")
    }
    days = CalendarDay.objects.filter(Q(date=None) | Q(date__range=(
        now.date()-timedelta(days=1), stop.date()+timedelta(days=2)))).prefetch_related("windows")
    calendars = TeachingCalendar.objects.filter(active=True, instructor_id__in=terms).prefetch_related(
        Prefetch("days", queryset=days, to_attr="search_days"))
    occupied = _busy(terms.keys(), now, stop + timedelta(hours=2))
    matches = []
    for calendar in calendars.iterator(chunk_size=100):
        teacher = calendar.instructor_id
        minutes, until = terms[teacher]
        slots = _grid(calendar, minutes, now, None, 9, calendar.search_days)
        if any(now <= start < stop and _covered_by_verification(end, until)
               for start, end in _without_busy(slots, occupied[teacher])):
            matches.append(teacher)
    return matches
