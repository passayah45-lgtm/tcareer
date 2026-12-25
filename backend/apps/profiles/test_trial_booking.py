from concurrent.futures import ThreadPoolExecutor
from copy import copy
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from django.db import IntegrityError, close_old_connections, connections, transaction
from django.utils import timezone
from rest_framework.test import APIClient

from apps.audit.models import AuditLog
from apps.profiles.booking_models import TrialBooking, TrialRequest
from apps.profiles.models import InstructorProfile
from apps.profiles.english_offers import published
from apps.profiles.teaching_calendar import available_this_week, free_trial_slots
from apps.profiles.test_teaching_calendar import calendar_offer_fixture, write  # noqa: F401
from apps.profiles.trial_booking import terms_token
from apps.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db
NOW = datetime(2026, 11, 22, tzinfo=UTC)
START = NOW + timedelta(days=1, hours=9)


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(timezone, "now", lambda: NOW)


def inputs(offer, start=START):
    return {
        "offer": str(offer.pk),
        "teacher": offer.display_name,
        "terms": terms_token(offer),
        "currency": offer.currency_id,
        "start": start.isoformat(),
        "end": (start + timedelta(minutes=30)).isoformat(),
        "timezone": "Asia/Kolkata",
    }


def client(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


def url(key):
    return f"/api/v1/english/trial-bookings/requests/{key}/"


def send(actor, payload, key=None):
    return client(actor).post(url(key or uuid4()), payload, format="json")


def test_confirm_snapshot_replay_private_receipt_adjacent(offer):
    write(offer)
    learner, key = UserFactory(role="student"), uuid4()
    payload = inputs(offer)
    res = send(learner, payload, key)
    assert res.status_code == 201
    receipt = res.json()["data"]
    assert set(receipt) == {
        "outcome",
        "teacher",
        "start",
        "end",
        "timezone",
        "minutes",
        "currency",
        "price",
    }
    assert receipt["timezone"] == "Asia/Kolkata" and receipt["minutes"] == 30
    row = TrialBooking.objects.get()
    assert row.status == "confirmed" and row.teacher_timezone == "UTC" and row.start == START
    assert row.offer_revision == offer.revision and row.confirmed_at and row.version == 1
    assert (
        AuditLog.objects.filter(
            actor=learner, target_id=str(row.pk), action="english_free_trial_confirmed"
        ).count()
        == 1
    )
    assert not any(a == START for a, b in free_trial_slots(offer.pk))
    assert send(learner, inputs(offer, START + timedelta(minutes=30))).status_code == 201
    offer.price, offer.display_name, offer.state = 25, "Changed name", "draft"
    offer.save()
    assert send(learner, payload, key).json()["data"] == receipt
    assert send(learner, {**payload, "timezone": "UTC"}, key).status_code == 409
    assert client(learner).get(url(key)).json()["data"] == receipt
    assert client(UserFactory(role="student")).get(url(key)).status_code == 404
    assert client(offer.instructor.user).get(url(key)).status_code == 403
    assert APIClient().get(url(key)).status_code == 401
    with pytest.raises(IntegrityError), transaction.atomic():
        TrialBooking.objects.filter(pk=row.pk).update(minutes=40)
    assert TrialBooking.objects.count() == 2 and TrialRequest.objects.count() == 2


@pytest.mark.parametrize(
    "change",
    [
        "notice",
        "closure",
        "inactive",
        "suspended",
        "draft",
        "paid",
        "duration",
        "currency",
        "revision",
    ],
)
def test_stale_review(offer, change):
    cal = write(offer)
    payload = inputs(offer)
    if change == "closure":
        write(offer, expected_revision=1, overrides={START.date(): []})
    elif change in ("notice", "inactive"):
        cal.notice_hours = 96 if change == "notice" else 24
        cal.active = change != "inactive"
        cal.save()
    elif change == "suspended":
        InstructorProfile.objects.filter(pk=offer.instructor_id).update(
            verification_status="suspended"
        )
    elif change == "currency":
        payload["currency"] = "GNF"
    else:
        field, value = {
            "paid": ("price", 12),
            "duration": ("trial_minutes", 20),
            "draft": ("state", "draft"),
            "revision": ("revision", 9),
        }[change]
        setattr(offer, field, value)
        offer.save()
    learner, key = UserFactory(role="student"), uuid4()
    assert send(learner, payload, key).status_code == 409
    assert client(learner).get(url(key)).data["outcome"] in ("terms_changed", "unavailable")
    assert send(learner, payload, key).status_code == 409
    assert TrialRequest.objects.count() == 1 and not TrialBooking.objects.exists()


@pytest.mark.parametrize("minute,covered", [(1410, True), (1425, False)])
def test_verification_window_discovery_and_booking(offer, minute, covered):
    with timezone.override("UTC"):
        write(offer, weekly={0: [(minute, (minute + 30) % 1440)]})
        start = NOW + timedelta(days=1, minutes=minute)
        selected = inputs(offer, start)
        assert free_trial_slots(offer.pk)
        offer.instructor.verified_until = start.date()
        offer.instructor.save(update_fields=["verified_until"])
        assert bool(available_this_week(published(), NOW)) is covered
        assert bool(free_trial_slots(offer.pk)) is covered
        response = send(UserFactory(role="student"), selected)
        assert response.status_code == (201 if covered else 409)
        assert TrialBooking.objects.exists() is covered
        if not covered:
            assert response.data["code"] == "trial_unavailable"


def test_paid_offer_cannot_be_booked_even_with_current_terms(offer):
    write(offer)
    offer.price = 12
    offer.save(update_fields=["price"])
    payload = inputs(offer)
    assert send(None, payload).status_code == 401
    assert send(offer.instructor.user, payload).status_code == 403
    response = send(UserFactory(role="student"), payload)
    assert response.status_code == 409 and response.data["code"] == "trial_unavailable"
    assert not TrialBooking.objects.exists()


def test_denials_and_rollback(offer, monkeypatch):
    write(offer)
    payload = inputs(offer)
    assert send(None, payload).status_code == 401
    from apps.users.session_security import SessionRefreshToken

    cookie_only = APIClient(enforce_csrf_checks=True)
    cookie_only.cookies["tcareer_refresh"] = str(
        SessionRefreshToken.for_user(UserFactory(role="student"))
    )
    assert cookie_only.post(url(uuid4()), payload, format="json").status_code == 401
    assert send(offer.instructor.user, payload).status_code == 403
    learner = UserFactory(role="student")
    assert send(learner, {**payload, "timezone": "Invalid/City"}).status_code == 400

    def fail(**kwargs):
        raise RuntimeError("synthetic audit outage")

    monkeypatch.setattr(AuditLog.objects, "create", fail)
    failed = send(learner, payload)
    assert failed.status_code == 500 and failed.json()["errors"] == {
        "detail": "Something went wrong. Please try again later."
    }
    assert not TrialRequest.objects.exists() and not TrialBooking.objects.exists()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("mode", ["identical", "partial", "learner", "retry"])
def test_concurrent_confirmations(offer, mode):
    write(offer, weekly={0: [(540, 555), (555, 645)]})
    learner = UserFactory(role="student")
    first = (learner, inputs(offer), uuid4())
    second = first
    if mode != "retry":
        other = offer
        if mode == "learner":
            other = copy(offer)
            other.pk = None
            other.instructor, _ = InstructorProfile.objects.update_or_create(
                user=UserFactory(role="instructor"), defaults={"verification_status": "verified"}
            )
            other.save(force_insert=True)
            write(other, weekly={0: [(555, 645)]})
        second = (
            learner if mode == "learner" else UserFactory(role="student"),
            inputs(other, START + timedelta(minutes=0 if mode == "identical" else 15)),
            uuid4(),
        )
    barrier = Barrier(2, timeout=10)

    def attempt(args):
        close_old_connections()
        try:
            barrier.wait()
            return send(*args).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(attempt, [first, second])) == (
            [200, 201] if mode == "retry" else [201, 409]
        )
    assert TrialBooking.objects.count() == 1
    assert AuditLog.objects.filter(action="english_free_trial_confirmed").count() == 1
    assert TrialRequest.objects.count() == (1 if mode == "retry" else 2)


@pytest.mark.parametrize("participant", ["instructor", "learner"])
def test_database_excludes_partial_overlap(offer, participant):
    write(offer)
    assert send(UserFactory(role="student"), inputs(offer)).status_code == 201
    other = copy(TrialBooking.objects.get())
    other.pk = None
    if participant == "instructor":
        other.learner = UserFactory(role="student")
    else:
        other.instructor, _ = InstructorProfile.objects.get_or_create(
            user=UserFactory(role="instructor")
        )
    other.start += timedelta(minutes=15)
    other.end += timedelta(minutes=15)
    with pytest.raises(IntegrityError) as caught, transaction.atomic():
        other.save(force_insert=True)
    assert caught.value.__cause__.diag.constraint_name == f"lesson_{participant}_occupancy"
    assert caught.value.__cause__.diag.table_name == "profiles_lessonschedule"


def test_dst_booking(offer, monkeypatch):
    now = datetime(2026, 11, 1, 4, tzinfo=UTC)
    monkeypatch.setattr(timezone, "now", lambda: now)
    write(offer, zone="America/New_York", weekly={6: [(0, 240)]}, notice_hours=0)
    learner = UserFactory(role="student")
    assert send(learner, inputs(offer, now + timedelta(hours=1))).status_code == 409
    assert send(learner, inputs(offer, now + timedelta(hours=3))).status_code == 201
    b = TrialBooking.objects.get()
    assert b.teacher_timezone == "America/New_York" and b.start == now + timedelta(hours=3)
    assert b.end - b.start == timedelta(minutes=30)


def test_conflict_does_not_disclose_non_offered_intervals(offer):
    write(offer)
    assert send(UserFactory(role="student"), inputs(offer)).status_code == 201
    another = UserFactory(role="student")
    from_listing = send(another, inputs(offer))
    not_listed = send(another, inputs(offer, START + timedelta(minutes=5)))
    assert from_listing.json()["errors"]["code"] == "trial_slot_taken"
    assert not_listed.json()["errors"]["code"] == "trial_unavailable"
