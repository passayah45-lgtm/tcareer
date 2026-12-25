from datetime import timedelta

import pytest
from django.utils import timezone

from apps.notifications.access import Inbox
from apps.notifications.models import (
    EmailDelivery, Notification, NotificationCategory, NotificationPreference,
)

from apps.profiles.tasks import english_trial_reminders
from apps.profiles.test_lesson_management import (  # noqa: F401
    LATER, START, booked_lesson_fixture, payload, post, proposal,
)
from apps.profiles.test_teaching_calendar import calendar_offer_fixture  # noqa: F401
from apps.profiles.trial_reminders import _remind

pytestmark = pytest.mark.django_db


def due(monkeypatch, start=START):
    monkeypatch.setattr(timezone, "now", lambda: start - timedelta(minutes=30))


def notices():
    return Notification.objects.filter(event_key__startswith="trial-due:")


def test_trial_reminders_are_opt_in_to_run_and_private(setup, settings, monkeypatch):
    booking, learner, teacher, _ = setup
    before = EmailDelivery.objects.count()
    due(monkeypatch)
    settings.ENGLISH_TRIAL_REMINDERS_ENABLED = False
    assert english_trial_reminders.run() == 0
    settings.ENGLISH_TRIAL_REMINDERS_ENABLED = True
    assert english_trial_reminders.run() == 2
    assert english_trial_reminders.run() == 0
    for viewer, other in ((learner, teacher), (teacher, learner)):
        note = notices().get(recipient=viewer)
        assert Inbox(viewer).project(note)[1].endswith(str(booking.pk))
        assert not Inbox(other).project(note)
        assert not note.payload and other.email not in note.body
    assert EmailDelivery.objects.count() == before


@pytest.mark.parametrize("excluded", ["student", "instructor"])
def test_recheck_both_pilot_participants_at_dispatch(setup, settings, monkeypatch, excluded):
    _, learner, teacher, _ = setup
    due(monkeypatch)
    settings.ENGLISH_TRIAL_REMINDERS_ENABLED = True
    settings.FREE_PILOT = True
    settings.PILOT_ACCOUNTS = frozenset(str(u.pk) for u in (learner, teacher) if u.role != excluded)
    assert english_trial_reminders.run() == 0
    assert not notices().exists()
    settings.PILOT_ACCOUNTS = frozenset({str(learner.pk), str(teacher.pk)})
    assert english_trial_reminders.run() == 2
    assert english_trial_reminders.run() == 0


def test_uses_only_agreed_time_and_honours_mute(setup, monkeypatch):
    booking, learner, teacher, _ = setup
    pid = proposal(booking, teacher)
    assert post(booking, learner, payload(booking, learner, "accept", proposal=pid)).status_code == 200
    NotificationPreference.objects.update_or_create(
        user=learner, category=NotificationCategory.COURSE_UPDATES,
        defaults={"in_app_enabled": False},
    )
    due(monkeypatch)
    assert _remind(booking.pk) == 0
    due(monkeypatch, LATER)
    assert _remind(booking.pk) == 1
    assert notices().get().recipient == teacher


@pytest.mark.parametrize("overrun,expected", [(timedelta(), 2), (timedelta(microseconds=1), 0)])
def test_reminder_requires_verification_through_rescheduled_end(setup, monkeypatch, overrun, expected):
    booking, _, _, offer = setup
    with timezone.override("UTC"):
        midnight = LATER.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        offer.instructor.verified_until = LATER.date()
        offer.instructor.save(update_fields=["verified_until"])
        booking.scheduled_end = midnight + overrun
        booking.scheduled_start = booking.scheduled_end - (booking.end - booking.start)
        booking.save(update_fields=["scheduled_start", "scheduled_end"])
        due(monkeypatch, booking.scheduled_start)
        assert _remind(booking.pk) == expected
        assert notices().count() == expected


@pytest.mark.parametrize("change", ["cancelled", "revoked", "inactive", "started", "paid"])
def test_recheck_before_delivery(setup, monkeypatch, change):
    booking, learner, teacher, offer = setup
    if change == "cancelled":
        assert post(booking, teacher, payload(booking, teacher, "cancel", reason="Unavailable")).status_code == 200
    elif change == "revoked":
        offer.instructor.verification_status = "suspended"
        offer.instructor.save(update_fields=["verification_status"])
    elif change == "inactive":
        learner.is_active = False
        learner.save(update_fields=["is_active"])
    elif change == "paid":
        offer.price = 10
        offer.save(update_fields=["price"])
    due(monkeypatch)
    if change == "started":
        monkeypatch.setattr(timezone, "now", lambda: START)
    assert _remind(booking.pk) == 0
    assert not notices().exists()
