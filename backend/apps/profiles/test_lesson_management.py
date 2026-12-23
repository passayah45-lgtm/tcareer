from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from django.contrib.auth.models import Permission
from django.db import close_old_connections, connections
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.notifications.models import EmailDelivery, Notification
from apps.profiles.booking_models import TrialActivity, TrialBooking
from apps.profiles.teaching_calendar import free_trial_slots
from apps.profiles.test_teaching_calendar import calendar_offer_fixture, write  # noqa: F401
from apps.profiles.test_trial_booking import NOW, client, inputs, send
from apps.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db
ROOT = "/api/v1/english/lessons/"
START = NOW + timedelta(days=3, hours=9)
LATER = START + timedelta(days=1)


@pytest.fixture(name="setup")
def booked_lesson_fixture(offer, monkeypatch):
    monkeypatch.setattr(timezone, "now", lambda: NOW)
    write(offer, weekly={i: [(540, 720)] for i in range(7)})
    learner = UserFactory(role="student", full_name="Demo Reader")
    assert send(learner, inputs(offer, START)).status_code == 201
    b = TrialBooking.objects.get()
    return b, learner, offer.instructor.user, offer


def url(b):
    return ROOT + str(b.pk) + "/"


def get(b, u):
    return client(u).get(url(b)).data


def payload(b, u, action, **kw):
    return {"edit_token": get(b, u)["edit_token"], "action": action, "key": str(uuid4()), **kw}


def post(b, u, data):
    return client(u).post(url(b) + "actions/", data, format="json")


def proposal(b, u, start=LATER):
    res = post(b, u, payload(b, u, "propose", start=start.isoformat(), reason="Work schedule"))
    assert res.status_code == 200, res.json()
    return get(b, u)["proposal"]["id"]


def test_visibility_privacy_and_staff_review(setup):
    b, learner, teacher, offer = setup
    assert (
        get(b, teacher)["participant"] == "Demo Reader"
        and get(b, learner)["participant"] == offer.display_name
    )
    assert client(learner).get(ROOT).data["count"] == client(teacher).get(ROOT).data["count"] == 1
    assert client(None).get(ROOT).status_code == 401
    data = payload(b, teacher, "cancel", reason="A confidential reason")
    for outsider in (UserFactory(role="student"), UserFactory(role="instructor")):
        assert client(outsider).get(ROOT).data["count"] == 0
        assert client(outsider).get(url(b)).status_code == 404
        assert post(b, outsider, data).status_code == 404
    assert post(b, teacher, {**data, "reason": ""}).status_code == 400
    assert post(b, teacher, data).status_code == post(b, teacher, data).status_code == 200
    assert post(b, teacher, {**data, "reason": "changed"}).status_code == 409
    assert client(learner).get(ROOT, {"view": "cancelled"}).data["count"] == 1
    assert START in [a for a, _ in free_trial_slots(offer.pk)]
    private = TrialActivity.objects.get(kind="cancelled")
    assert (
        private.actor == teacher
        and private.private_reason == data["reason"]
        and private.previous_status == "confirmed"
        and private.new_status == "cancelled"
    )
    assert (
        AuditLog.objects.filter(action="english_trial_cancelled", target_id=str(b.pk)).count() == 1
    )
    notice = Notification.objects.get(recipient=learner, notification_type="trial_lesson_activity")
    assert notice.action_url == f"/language-learning/lessons/{b.pk}"
    for participant in (learner, teacher):
        detail = get(b, participant)
        assert detail["id"] == str(b.pk) and detail["status"] == "cancelled"
        for view in ("cancelled", "past", "upcoming"):
            ids = [row["id"] for row in client(participant).get(ROOT, {"view":view}).data["results"]]
            assert (str(b.pk) in ids) == (view != "upcoming")
    for exposed in (notice.body, str(get(b, teacher)), str(get(b, learner))):
        assert (
            data["reason"] not in exposed
            and learner.email not in exposed
            and teacher.email not in exposed
        )
    staff_url = "/api/v1/english/reviews/teacher-cancellations/" + str(b.instructor_id) + "/"
    assert client(teacher).get(staff_url).status_code == 403
    admin = UserFactory(is_staff=True)
    assert client(admin).get(staff_url).status_code == 403
    admin.user_permissions.add(Permission.objects.get(codename="review_trial_cancellations"))
    admin.refresh_from_db()
    admin = type(admin).objects.get(pk=admin.pk)
    assert client(admin).get(staff_url).data["results"][0]["reason"] == data["reason"]
    assert AuditLog.objects.filter(action="trial_cancellations_inspected").count() == 1
    assert not EmailDelivery.objects.filter(
        notification__notification_type="trial_lesson_activity"
    ).exists()


def test_cutoffs_urgent_and_past(setup, monkeypatch):
    b, learner, teacher, _ = setup
    monkeypatch.setattr(timezone, "now", lambda: START - timedelta(hours=2))
    assert post(b, learner, payload(b, learner, "cancel")).status_code == 409
    assert post(b, learner, payload(b, learner, "cancel", urgent=True)).status_code == 403
    assert post(b, teacher, payload(b, teacher, "cancel", reason="Ill")).status_code == 409
    assert (
        post(b, teacher, payload(b, teacher, "cancel", urgent=True, reason="Ill")).status_code
        == 200
    )
    assert TrialActivity.objects.get(kind="cancelled").emergency


@pytest.mark.parametrize("teacher_cancels", [True, False])
def test_participant_names_and_notice_destinations(setup, teacher_cancels, monkeypatch):
    from itertools import count
    ticks = count(1)
    monkeypatch.setattr(timezone, "now", lambda: NOW + timedelta(seconds=next(ticks)))
    b, learner, teacher, offer = setup
    teacher_name, learner_name = offer.display_name, learner.full_name
    def notes(user):
        return client(user).get("/api/v1/notifications/").data["notifications"]
    assert notes(teacher)[0]["title"] == f"{learner_name} confirmed a trial lesson with you."
    pid = proposal(b, teacher)
    assert notes(learner)[0]["title"] == f"{teacher_name} proposed a new trial lesson time."
    decision = "accept" if teacher_cancels else "decline"
    assert post(b,learner,payload(b,learner,decision,proposal=pid)).status_code == 200
    verb = "accepted" if teacher_cancels else "declined"
    assert notes(teacher)[0]["title"] == f"{learner_name} {verb} the proposed trial lesson time."
    actor, recipient = (teacher,learner) if teacher_cancels else (learner,teacher)
    actor_name = teacher_name if teacher_cancels else learner_name
    assert post(b,actor,payload(b,actor,"cancel",reason="Private circumstance")).status_code == 200
    entry = notes(recipient)[0]
    assert entry["action_url"].endswith(f"/lessons/{b.pk}")
    assert entry["title"] == f"{actor_name} cancelled your trial lesson."
    assert entry["payload"] == {}
    for viewer in (teacher,learner):
        d = get(b,viewer)
        assert d["participant_name"] == (learner_name if viewer==teacher else teacher_name)
        assert d["activity"][0]["actor_name"] == actor_name
        assert d["activity"][0]["by"] == ("Teacher" if teacher_cancels else "Learner")
        assert d["status"] == "cancelled" and "Private circumstance" not in str(d)+str(entry)
    assert not notes(UserFactory(role="student"))


def test_historical_names_require_a_safe_name_and_participant_ownership(setup):
    b,learner,teacher,_ = setup
    # A legacy event without a name payload still has its verified booking destination.
    note = Notification.objects.get(recipient=teacher, title="Trial lesson confirmed")
    Notification.objects.filter(pk=note.pk).update(payload={},event_key=None)
    learner.full_name = "Contact me at +1 212 555 1234"
    learner.save(update_fields=["full_name"])
    api = "/api/v1/notifications/"
    assert client(teacher).get(api).data["notifications"][0]["title"] == "Your learner confirmed a trial lesson with you."
    assert get(b,teacher)["participant_name"] is None
    assert get(b,teacher)["activity"][0]["actor_name"] is None
    outsider = UserFactory(role="instructor")
    Notification.objects.create(recipient=outsider,notification_type=note.notification_type,
        title=note.title, action_url=note.action_url)
    assert client(outsider).get(api).data["notifications"][0]["title"] == note.title
    assert client(outsider).get(url(b)).status_code == 404


def test_existing_notification_link_repair_preserves_identity(setup):
    from importlib import import_module
    from django.db import connection

    b, learner, teacher, _ = setup
    base = "/instructor/language-teaching/lessons"
    assert post(b, learner, payload(b, learner, "cancel")).status_code == 200
    note = Notification.objects.get(recipient=teacher, title="Trial lesson cancelled")
    assert note.action_url == f"{base}/{b.pk}"
    Notification.objects.filter(pk=note.pk).update(action_url=base)
    outsider = UserFactory(role="student")
    wrong = Notification.objects.create(recipient=outsider, notification_type=note.notification_type,
        title=note.title, action_url="/language-learning/lessons")
    migration = import_module("apps.notifications.migrations.0012_trial_notification_destinations")
    with connection.cursor() as db:
        db.execute(migration.LINKS)
        note.refresh_from_db()
        assert note.action_url == f"{base}/{b.pk}"
    note.refresh_from_db()
    wrong.refresh_from_db()
    assert note.action_url == f"{base}/{b.pk}" and wrong.action_url == "/language-learning/lessons"
    assert not note.is_read and b.activity.filter(kind="cancelled").count() == 1


def test_legacy_notice_without_key_requires_original_transaction(setup, monkeypatch):
    from importlib import import_module
    from django.db import connection

    b, learner, teacher, _ = setup
    base = "/language-learning/lessons"
    def old_writer(booking, actor, kind, *_):
        Notification.objects.create(recipient=learner, title="Trial lesson cancelled",
            notification_type="trial_lesson_activity", action_url=base)
    monkeypatch.setattr("apps.profiles.lesson_management.notify_other", old_writer)
    assert post(b,teacher,payload(b,teacher,"cancel",reason="private")).status_code == 200
    notice = Notification.objects.get(recipient=learner,title="Trial lesson cancelled")
    other = Notification.objects.create(recipient=learner,title=notice.title,
        notification_type=notice.notification_type,action_url=base)
    with connection.cursor() as db:
        db.execute(import_module("apps.notifications.migrations.0012_trial_notification_destinations").LINKS)
    notice.refresh_from_db()
    other.refresh_from_db()
    assert notice.event_key is None and notice.action_url == f"{base}/{b.pk}"
    assert other.action_url == base


@pytest.mark.parametrize("action", ["accept", "decline"])
def test_mutual_decision_history_and_stale_token(setup, action):
    b, learner, teacher, offer = setup
    old = payload(b, learner, "cancel")
    pid = proposal(b, teacher)
    assert (
        get(b, learner)["proposal"]["can_decide"] and not get(b, teacher)["proposal"]["can_decide"]
    )
    assert post(b, teacher, payload(b, teacher, action, proposal=pid)).status_code == 403
    assert post(b, learner, old).status_code == 409
    assert LATER in [a for a, _ in free_trial_slots(offer.pk)]
    cmd = payload(b, learner, action, proposal=pid)
    assert post(b, learner, cmd).status_code == post(b, learner, cmd).status_code == 200
    b.refresh_from_db()
    assert b.start == START and (b.scheduled_start or b.start) == (
        LATER if action == "accept" else START
    )
    assert b.version == 3 and not get(b, learner)["proposal"]
    assert set(b.activity.values_list("kind", flat=True)) == {
        "confirmed",
        "proposed",
        {"accept": "accepted", "decline": "declined"}[action],
    }
    assert Notification.objects.filter(notification_type="trial_lesson_activity").count() == 3


def test_expiry_and_learner_cancel(setup, monkeypatch):
    b, learner, teacher, _ = setup
    pid = proposal(b, learner)
    monkeypatch.setattr(timezone, "now", lambda: START - timedelta(hours=23))
    assert (
        get(b, teacher)["proposal"] is None and get(b, teacher)["activity"][0]["kind"] == "expired"
    )
    assert post(b, teacher, payload(b, teacher, "accept", proposal=pid)).status_code == 409
    b.refresh_from_db()
    assert b.status == "confirmed" and b.scheduled_start is None
    monkeypatch.setattr(timezone, "now", lambda: START + timedelta(hours=1))
    assert client(learner).get(ROOT, {"view": "past"}).data["results"][0]["status"] == "confirmed"
    assert client(learner).get(ROOT, {"view": "completed"}).data["count"] == 0


def race(jobs):
    barrier = Barrier(2, timeout=15)

    def attempt(job):
        close_old_connections()
        try:
            barrier.wait()
            return post(*job).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        return sorted(pool.map(attempt, jobs))


@pytest.mark.django_db(transaction=True)
def test_competing_acceptances(setup):
    b, learner, teacher, offer = setup
    other = UserFactory(role="student")
    assert send(other, inputs(offer, START + timedelta(minutes=30))).status_code == 201
    b2 = TrialBooking.objects.get(learner=other)
    p1, p2 = proposal(b, learner), proposal(b2, other)
    assert race(
        [
            (row, teacher, payload(row, teacher, "accept", proposal=pid))
            for row, pid in ((b, p1), (b2, p2))
        ]
    ) == [200, 409]
    assert TrialBooking.objects.filter(scheduled_start=LATER).count() == 1
    loser = TrialBooking.objects.get(scheduled_start=None)
    assert loser.status == "confirmed" and loser.proposals.get().status == "conflicted"


@pytest.mark.django_db(transaction=True)
def test_cancel_vs_accept(setup):
    b, learner, teacher, _ = setup
    p = proposal(b, teacher)
    assert race(
        [
            (b, learner, payload(b, learner, "accept", proposal=p)),
            (b, teacher, payload(b, teacher, "cancel", reason="Private")),
        ]
    ) == [200, 409]
    b.refresh_from_db()
    assert (b.status, b.scheduled_start) in (("cancelled", None), ("confirmed", LATER))


def test_independent_cutoffs_and_tx_rollback(setup, settings, monkeypatch):
    b, learner, teacher, _ = setup
    settings.ENGLISH_TRIAL_RESCHEDULE_NOTICE_HOURS = 100
    assert (
        post(
            b, learner, payload(b, learner, "propose", start=LATER.isoformat(), reason="Change")
        ).status_code
        == 409
    )
    cmd = payload(b, learner, "cancel")

    def fail(*args):
        raise RuntimeError("test notification fault")

    with monkeypatch.context() as m:
        m.setattr("apps.profiles.lesson_management.notify_other", fail)
        assert post(b, learner, cmd).status_code == 500
    assert (
        TrialBooking.objects.get().status == "confirmed"
        and not TrialActivity.objects.filter(kind="cancelled").exists()
    )
    assert post(b, learner, cmd).status_code == 200


@pytest.mark.parametrize("change", ["paid", "unpublished", "learner_occupied", "calendar_disabled",
                                    "verification_window"])
def test_accept_rechecks_current_conditions(setup, change):
    from copy import copy

    from apps.profiles.models import InstructorProfile, TeachingCalendar

    b, learner, teacher, offer = setup
    pid = proposal(b, teacher)
    if change == "learner_occupied":
        second = copy(offer)
        second.pk = None
        second.instructor, _ = InstructorProfile.objects.update_or_create(
            user=UserFactory(role="instructor"), defaults={"verification_status": "verified"}
        )
        second.save(force_insert=True)
        write(second, weekly={i: [(540, 720)] for i in range(7)})
        assert send(learner, inputs(second, LATER)).status_code == 201
    elif change == "calendar_disabled":
        TeachingCalendar.objects.filter(instructor=offer.instructor).update(active=False)
    elif change == "verification_window":
        InstructorProfile.objects.filter(pk=b.instructor_id).update(verified_until=timezone.localdate(START))
    else:
        if change == "paid":
            offer.price = 12
        else:
            offer.state = "draft"
        offer.save()
    cmd = payload(b, learner, "accept", proposal=pid)
    assert post(b, learner, cmd).status_code == post(b, learner, cmd).status_code == 409
    b.refresh_from_db()
    assert b.scheduled_start is None and b.status == "confirmed"
    assert TrialActivity.objects.filter(kind="conflicted", booking=b).count() == 1


def test_move_across_dst_keeps_elapsed_duration_and_original_receipt(offer, monkeypatch):
    from datetime import UTC, datetime
    from zoneinfo import ZoneInfo

    now = datetime(2026, 10, 28, tzinfo=UTC)
    monkeypatch.setattr(timezone, "now", lambda: now)
    write(offer, zone="America/New_York", weekly={i: [(540, 600)] for i in range(7)})
    learner = UserFactory(role="student")
    original = datetime(2026, 10, 31, 13, tzinfo=UTC)
    moved = datetime(2026, 11, 2, 14, tzinfo=UTC)
    assert send(learner, inputs(offer, original)).status_code == 201
    b = TrialBooking.objects.get()
    pid = proposal(b, learner, moved)
    assert (
        post(
            b, offer.instructor.user, payload(b, offer.instructor.user, "accept", proposal=pid)
        ).status_code
        == 200
    )
    b.refresh_from_db()
    assert b.start == original and b.scheduled_start == moved
    assert (
        b.start.astimezone(ZoneInfo(b.teacher_timezone)).hour
        == b.scheduled_start.astimezone(ZoneInfo(b.teacher_timezone)).hour
        == 9
    )
    assert b.scheduled_end - b.scheduled_start == timedelta(minutes=b.minutes)
