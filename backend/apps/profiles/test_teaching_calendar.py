from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from threading import Barrier
from zoneinfo import ZoneInfo

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import (
    IntegrityError,
    OperationalError,
    close_old_connections,
    connections,
    transaction,
)
from django.test import override_settings
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.geo.models import Currency, Language
from apps.profiles.models import (
    CalendarWindow,
    InstructorProfile,
    LanguageTeachingOffer,
    TeachingCalendar,
)
from apps.profiles.teaching_calendar import CalendarChangedError, free_trial_slots, replace_rules
from apps.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db
MONDAY = datetime(2026, 11, 16, tzinfo=UTC)


@pytest.fixture(name="offer")
def calendar_offer_fixture():
    en, _ = Language.objects.get_or_create(
        code="en", defaults={"name_en": "English", "is_content_language": True}
    )
    usd, _ = Currency.objects.get_or_create(code="USD", defaults={"name": "Dollar"})
    profile, _ = InstructorProfile.objects.update_or_create(
        user=UserFactory(role="instructor"), defaults={"verification_status": "verified"}
    )
    return LanguageTeachingOffer.objects.create(
        instructor=profile,
        language=en,
        currency=usd,
        timezone="UTC",
        display_name="Calendar Fixture",
        levels=["A2"],
        specializations=["general"],
        trial_minutes=30,
        price=0,
        experience_years=1,
        reviewer=UserFactory(role="platform_admin"),
        reviewed_at=timezone.now(),
        opted_in=True,
        state="published",
    )


def write(offer, **changes):
    return replace_rules(
        **dict(
            {
                "actor": offer.instructor.user,
                "instructor_id": offer.instructor_id,
                "expected_revision": 0,
                "zone": "UTC",
                "weekly": {0: [(540, 600)]},
                "overrides": {},
                "active": True,
            },
            **changes,
        )
    )


def starts(offer, now=MONDAY, days=1):
    return [a.strftime("%Y-%m-%d %H:%M") for a, _ in free_trial_slots(offer.pk, now=now, days=days)]


def test_policy_owner_audit_and_rollback(offer):
    assert free_trial_slots(offer.pk) == []
    for actor in (UserFactory(), UserFactory(role="instructor")):
        with pytest.raises(PermissionDenied):
            write(offer, actor=actor)
    with pytest.raises(ValidationError):
        write(offer, zone="Africa/Guinea")
    assert not TeachingCalendar.objects.exists()
    cal = write(offer)
    assert (cal.notice_hours, cal.horizon_days, cal.cutoff_hours) == (24, 30, 24)
    for changes in (
        {"horizon_days": 0},
        {"notice_hours": 721},
        {"weekly": {0: [(100, 200), (199, 220)]}},
        {"weekly": {6: [(1380, 60)], 0: [(30, 90)]}},
        {"overrides": {MONDAY.date(): [(1380, 60)]}},
    ):
        with pytest.raises(ValidationError):
            write(offer, expected_revision=1, **changes)
    with pytest.raises(CalendarChangedError):
        write(offer, expected_revision=0)
    cal.refresh_from_db()
    assert cal.revision == 1 and cal.days.get().windows.count() == 1
    write(offer, expected_revision=1, notice_hours=12)
    assert list(
        AuditLog.objects.filter(target_id=str(cal.pk))
        .order_by("created_at")
        .values_list("metadata__notice_hours", flat=True)
    ) == [24, 12]


def test_adjacent_windows_and_database_overlap(offer):
    cal = write(offer, weekly={0: [(540, 570), (570, 600), (660, 690)]}, notice_hours=0)
    day = cal.days.get()
    for a, b in [(550, 560), (570, 570), (600, 1441)]:
        with pytest.raises(IntegrityError), transaction.atomic():
            CalendarWindow.objects.create(day=day, start_minute=a, end_minute=b)
    assert starts(offer) == ["2026-11-16 09:00", "2026-11-16 09:30", "2026-11-16 11:00"]


def test_overnight_and_date_replacement(offer):
    weekly = {6: [(1425, 60)]}
    sunday = MONDAY - timedelta(days=1)
    write(offer, weekly=weekly, notice_hours=0)
    slots = free_trial_slots(offer.pk, now=sunday, days=2)
    assert (sunday + timedelta(hours=23, minutes=45), MONDAY + timedelta(minutes=15)) in slots
    write(offer, expected_revision=1, weekly=weekly, overrides={MONDAY.date(): []}, notice_hours=0)
    assert free_trial_slots(offer.pk, now=sunday, days=2) == []
    write(
        offer,
        expected_revision=2,
        weekly=weekly,
        overrides={MONDAY.date(): [(720, 750)]},
        notice_hours=0,
    )
    assert starts(offer, sunday, 2) == ["2026-11-16 12:00"]


@override_settings(ENGLISH_TRIAL_HORIZON_DAYS=2)
def test_notice_horizon_and_learner_date(offer):
    write(offer, zone="Asia/Kolkata", weekly={i: [(330, 390)] for i in range(7)}, horizon_days=2)
    slots = free_trial_slots(offer.pk, now=MONDAY, days=5)
    assert [a - MONDAY for a, _ in slots] == [
        timedelta(days=1),
        timedelta(days=1, minutes=30),
        timedelta(days=2),
    ]
    first = slots[0][0]
    assert first.astimezone(ZoneInfo("Asia/Kolkata")).hour == 5
    assert first.astimezone(ZoneInfo("America/New_York")).date() == MONDAY.date()


@override_settings(ENGLISH_TRIAL_HORIZON_DAYS=90)
def test_bounded_queries_can_reach_extended_horizon(offer):
    write(offer, horizon_days=90)
    later = MONDAY.date() + timedelta(days=70)
    assert free_trial_slots(offer.pk, now=MONDAY, first_date=later, days=1)
    assert not free_trial_slots(offer.pk, now=MONDAY, first_date=later + timedelta(days=21))


@pytest.mark.parametrize("old_horizon", [2, 90])
def test_pilot_rolls_without_resaving_or_expiring_calendar(offer, old_horizon):
    first = MONDAY.date()
    closed = first + timedelta(days=35)
    extra = first + timedelta(days=70)
    cal = write(
        offer,
        zone="Asia/Kolkata",
        weekly={0: [(540, 600)]},
        overrides={closed: [], extra: [(720, 750)]},
    )
    TeachingCalendar.objects.filter(pk=cal.pk).update(horizon_days=old_horizon)
    days_before = set(cal.days.values_list("pk", flat=True))
    windows_before = set(
        CalendarWindow.objects.filter(day__calendar=cal).values_list("pk", flat=True)
    )

    def slots(elapsed, target):
        return free_trial_slots(
            offer.pk, now=MONDAY + timedelta(days=elapsed), first_date=target, days=1
        )

    assert slots(0, first + timedelta(days=28))
    assert not slots(0, first + timedelta(days=42))
    assert not slots(32, closed)
    assert slots(32, first + timedelta(days=42))
    assert not slots(32, extra)
    extra_slots = slots(61, extra)
    assert len(extra_slots) == 1
    assert extra_slots[0][0].astimezone(ZoneInfo("Asia/Kolkata")).hour == 12
    assert slots(92, first + timedelta(days=98))
    cal.refresh_from_db()
    assert cal.active and cal.revision == 1 and cal.horizon_days == old_horizon
    assert set(cal.days.values_list("pk", flat=True)) == days_before
    assert (
        set(CalendarWindow.objects.filter(day__calendar=cal).values_list("pk", flat=True))
        == windows_before
    )
    assert (
        AuditLog.objects.filter(target_id=str(cal.pk), action="english_calendar_updated").count()
        == 1
    )


@pytest.mark.parametrize(
    "day,expected",
    [
        (date(2026, 3, 8), ["05:00", "05:30", "06:00", "07:00", "07:30"]),
        (date(2026, 11, 1), ["04:00", "07:00", "07:30", "08:00", "08:30"]),
    ],
)
def test_dst_skips_gaps_folds_and_crossing_slots(offer, day, expected):
    zone = ZoneInfo("America/New_York")
    write(offer, zone=zone.key, weekly={6: [(0, 240)]}, notice_hours=0)
    now = datetime.combine(day, datetime.min.time(), zone)
    slots = free_trial_slots(offer.pk, now=now, days=1)
    assert [a.strftime("%H:%M") for a, _ in slots] == expected
    assert all(b - a == timedelta(minutes=30) for a, b in slots)


@pytest.mark.parametrize(
    "change",
    ["paid", "private", "unverified", "expired", "suspended", "opted_out", "inactive", "disabled"],
)
def test_unavailable_offers_have_no_free_slots(offer, change):
    cal = write(offer, notice_hours=0)
    assert starts(offer)
    if change in ("unverified", "suspended", "expired"):
        p = offer.instructor
        if change == "expired":
            p.verified_until = timezone.localdate() - timedelta(days=1)
        else:
            p.verification_status = "pending" if change == "unverified" else "suspended"
        p.save()
    elif change == "inactive":
        user = offer.instructor.user
        user.is_active = False
        user.save()
    elif change == "disabled":
        cal.active = False
        cal.save()
    else:
        LanguageTeachingOffer.objects.filter(pk=offer.pk).update(
            **{
                "paid": {"price": 12},
                "private": {"state": "approved"},
                "opted_out": {"opted_in": False},
            }[change]
        )
    assert not starts(offer)


@pytest.mark.django_db(transaction=True)
def test_concurrent_calendar_creation_and_overlap(offer):
    barrier = Barrier(2, timeout=10)

    def run(fn):
        close_old_connections()
        try:
            barrier.wait()
            fn()
            return "saved"
        except CalendarChangedError:
            return "stale"
        except IntegrityError as exc:
            assert exc.__cause__.diag.constraint_name == "english_calendar_windows_disjoint"
            return "overlap"
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(run, [lambda: write(offer)] * 2)) == ["saved", "stale"]
        day = TeachingCalendar.objects.get().days.get()

        def insert(a):
            def attempt():
                CalendarWindow.objects.create(day=day, start_minute=a, end_minute=a + 30)

            try:
                attempt()
            except OperationalError as exc:
                # Raw concurrent GiST inserts can deadlock before either tuple commits.
                # Replay only that aborted autocommit statement; it must still be excluded.
                if exc.__cause__.diag.sqlstate != "40P01":
                    raise
                attempt()

        assert sorted(pool.map(run, [lambda: insert(720), lambda: insert(735)])) == [
            "overlap",
            "saved",
        ]
        assert day.windows.filter(start_minute__in=[720, 735]).count() == 1
