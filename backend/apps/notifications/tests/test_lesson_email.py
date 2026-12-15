from datetime import timedelta
from email import policy
from email.parser import BytesParser
from uuid import uuid4

import pytest
from django.db import transaction
from django.utils import timezone

from apps.notifications import lesson_capture
from apps.notifications.lesson_receipts import interval, recover
from apps.notifications.models import (
    EmailDelivery,
    EmailSuppression,
    Notification,
    NotificationPreference,
)
from apps.profiles.test_lesson_management import (  # noqa: F401
    LATER,
    NOW,
    START,
    booked_lesson_fixture,
    payload,
    post,
    proposal,
)
from apps.profiles.test_teaching_calendar import calendar_offer_fixture  # noqa: F401
from apps.profiles.test_trial_booking import client, inputs, send
from apps.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db(transaction=True)
HISTORY = "/api/v1/notifications/delivery-history/"


@pytest.fixture(autouse=True)
def capture(settings, tmp_path):
    settings.FRONTEND_URL = "https://preview.example.test"
    settings.LESSON_EMAIL_CAPTURE_DIR = tmp_path
    settings.LESSON_EMAIL_CAPTURE_INLINE = True
    return tmp_path


def rows(kind):
    return EmailDelivery.objects.filter(template_key="english_trial_" + kind)


@pytest.mark.parametrize("decision,kind", [("accept", "accepted"), ("decline", "declined")])
def test_committed_private_messages(setup, capture, decision, kind):
    b, learner, teacher, _ = setup
    assert set(rows("confirmed").values_list("recipient_id", flat=True)) == {teacher.pk, learner.pk}
    assert Notification.objects.filter(notification_type="trial_lesson_activity").count() == 1
    pid = proposal(b, teacher)
    assert rows("proposed").get().recipient == learner
    d = payload(b, learner, decision, proposal=pid)
    assert post(b, learner, d).status_code == post(b, learner, d).status_code == 200
    receipt = rows(kind).get()
    assert receipt.recipient == teacher
    for t in (START, LATER):
        assert interval(t.isoformat(), b.minutes, b.teacher_timezone) in receipt.body
    assert (
        post(b, teacher, payload(b, teacher, "cancel", reason="PRIVATE REASON")).status_code == 200
    )
    assert rows("cancelled").get().recipient == learner
    recover()
    assert len(list(capture.glob("*.eml"))) == EmailDelivery.objects.count() == 5
    for row in EmailDelivery.objects.all():
        assert row.status == "sent" and row.provider_message_id
        mail = BytesParser(policy=policy.default).parsebytes(
            (capture / (str(row.pk) + ".eml")).read_bytes()
        )
        assert str(mail["To"]) == row.recipient.email
        plain = mail.get_body(preferencelist=("plain",)).get_content()
        html = mail.get_body(preferencelist=("html",)).get_content()
        assert "PRIVATE REASON" not in plain + html and "Work schedule" not in plain + html
        assert "Open My Lessons" in html and row.metadata["workspace_url"] in plain
        assert row.metadata["zone"] == (
            b.teacher_timezone if row.recipient == teacher else b.learner_timezone
        )
    for user, path in (
        (teacher, "/instructor/language-teaching/lessons"),
        (learner, "/language-learning/lessons"),
    ):
        history = client(user).get(HISTORY).data["deliveries"]
        assert {v["id"] for v in history} == {
            str(v.pk) for v in EmailDelivery.objects.filter(recipient=user)
        }
        assert all(v["message"]["action_url"] == path and "metadata" not in v for v in history)
    assert client(UserFactory()).get(HISTORY).data["deliveries"] == []


def test_expiry_without_traffic_and_later_action(setup, monkeypatch):
    b, learner, teacher, _ = setup
    pid = proposal(b, learner)
    recover()
    assert not rows("expired").exists()
    monkeypatch.setattr(timezone, "now", lambda: START - timedelta(hours=23))
    recover()
    assert set(rows("expired").values_list("recipient_id", flat=True)) == {learner.pk, teacher.pk}
    assert post(b, teacher, payload(b, teacher, "accept", proposal=pid)).status_code == 409
    recover()
    assert rows("expired").count() == 2 and b.proposals.get().status == "expired"


@pytest.mark.parametrize("suppressed", [False, True])
def test_preference_and_suppression_keep_in_app(setup, suppressed):
    b, learner, teacher, _ = setup
    if suppressed:
        EmailSuppression.objects.create(email=teacher.email, category="course_updates")
    else:
        NotificationPreference.objects.filter(user=teacher, category="course_updates").update(
            email_enabled=False
        )
    assert post(b, learner, payload(b, learner, "cancel")).status_code == 200
    assert rows("cancelled").get().status == "cancelled"
    assert Notification.objects.filter(recipient=teacher, title="Trial lesson cancelled").exists()


def test_idempotent_booking_and_rollback(setup, capture):
    _, _, _, offer = setup
    other, key = UserFactory(role="student"), uuid4()
    data = inputs(offer, LATER)
    with pytest.raises(RuntimeError), transaction.atomic():
        assert send(other, data, key).status_code == 201
        assert not rows("confirmed").filter(recipient=other).exists()
        raise RuntimeError("local rollback")
    assert len(list(capture.glob("*.eml"))) == 2
    assert send(other, data, key).status_code == 201
    assert send(other, data, key).status_code in (200, 201)
    assert rows("confirmed").filter(recipient=other).count() == 1
    assert len(list(capture.glob("*.eml"))) == 4


@pytest.mark.parametrize("permanent", [True, False])
def test_retry_lost_ack_and_terminal_failure(setup, capture, monkeypatch, permanent):
    b, learner, _, _ = setup
    original = lesson_capture.capture

    def fail(delivery):
        if not permanent:
            original(delivery)
        raise OSError("private provider diagnostic")

    monkeypatch.setattr(lesson_capture, "capture", fail)
    assert post(b, learner, payload(b, learner, "cancel")).status_code == 200
    row = rows("cancelled").get()
    assert row.status == "retrying"
    if not permanent:
        monkeypatch.setattr(lesson_capture, "capture", original)
    for _ in range(4):
        rows("cancelled").update(updated_at=NOW - timedelta(days=1))
        recover()
    row.refresh_from_db()
    assert row.status == ("failed" if permanent else "sent")
    assert row.retry_count == (3 if permanent else 1)
    assert "private provider" not in row.last_error
    assert len(list(capture.glob("*.eml"))) == (2 if permanent else 3)
    b.refresh_from_db()
    assert b.status == "cancelled"


def test_dst_fold_and_cross_date():
    times = interval("2026-11-01T05:45:00+00:00", 30, "America/New_York")
    assert "01:45 EDT (-0400)" in times and "01:15 EST (-0500)" in times
    times = interval("2026-11-01T18:20:00+00:00", 30, "Asia/Kolkata")
    assert "01 Nov 2026, 23:50" in times and "02 Nov 2026, 00:20" in times


def test_disabled_transport_never_uses_smtp(setup, settings, capture, monkeypatch):
    b, learner, _, _ = setup
    settings.LESSON_EMAIL_CAPTURE_DIR = None
    monkeypatch.setattr(
        "apps.notifications.models.send_mail", lambda **kw: pytest.fail("Unexpected real transport")
    )
    assert post(b, learner, payload(b, learner, "cancel")).status_code == 200
    recover()
    from apps.notifications.models import EmailDeliveryService

    EmailDeliveryService.send_email_delivery(rows("cancelled").get().pk)
    assert rows("cancelled").get().status == "pending" and len(list(capture.glob("*.eml"))) == 2


def test_dispatch_rechecks_preference(setup, settings, capture):
    b, learner, teacher, _ = setup
    settings.LESSON_EMAIL_CAPTURE_DIR = None
    assert post(b, learner, payload(b, learner, "cancel")).status_code == 200
    assert rows("cancelled").get().status == "pending"
    NotificationPreference.objects.filter(user=teacher, category="course_updates").update(
        email_enabled=False
    )
    settings.LESSON_EMAIL_CAPTURE_DIR = capture
    recover()
    assert rows("cancelled").get().status == "cancelled" and len(list(capture.glob("*.eml"))) == 2
