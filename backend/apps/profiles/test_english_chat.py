from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from django.db import close_old_connections, connections
from rest_framework.test import APIClient

from apps.notifications.models import Notification, NotificationPreference, EmailDelivery
from apps.users.tests.factories import UserFactory
from apps.profiles.models import EnglishConversation, EnglishMessage
from apps.profiles.test_teaching_calendar import calendar_offer_fixture  # noqa: F401

pytestmark = pytest.mark.django_db
root = "/api/v1/english/messages/"


@pytest.fixture(autouse=True)
def pilot(settings):
    settings.ENGLISH_CHAT_LOCAL_PILOT = True
    assert APIClient().get(root+"availability/").json()["data"] == {"enabled": True}


def test_production_gate_even_if_flag_enabled(offer, settings):
    settings.DEPLOY_ENVIRONMENT = "production"
    assert APIClient().get(root+"availability/").json()["data"] == {"enabled": False}
    assert start(as_user(UserFactory(role="student")), offer).status_code == 404


def as_user(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


def start(client, offer):
    return client.post(f"/api/v1/english/teachers/{offer.pk}/conversation/", {}, format="json")


def send(client, url, body, key=None):
    return client.post(url, {"body": body, "key": str(key or uuid4())}, format="json")


def test_journey_and_privacy(offer):
    student = UserFactory(role="student", full_name="Learner Demo")
    learner, teacher = as_user(student), as_user(offer.instructor.user)
    first = start(learner, offer)
    assert first.status_code == 201
    cid = first.json()["data"]["id"]
    assert start(learner, offer).json()["data"]["id"] == cid
    url = root + cid + "/"
    key = uuid4()
    msg = "Can we practise speaking? <b>Tuesday</b>"
    assert send(learner, url, msg, key).status_code == 201
    assert send(learner, url, msg, key).status_code == 200
    assert send(learner, url, "Changed", key).status_code == 409
    note = Notification.objects.get(notification_type="english_message")
    assert note.title == "Learner Demo sent you a message."
    assert note.recipient_id == offer.instructor.user_id and note.action_url.endswith("/"+cid)
    assert msg not in str([note.title, note.body, note.payload])
    assert teacher.get(root).json()["data"][0]["unread"]
    assert not learner.get(root).json()["data"][0]["unread"]
    detail = teacher.get(url).json()["data"]
    assert set(detail) == {"messages", "name", "read", "before"}
    assert set(detail["messages"][0]) == {"body", "mine", "at", "sequence"}
    assert detail["messages"][0]["body"] == msg and not detail["messages"][0]["mine"]
    assert teacher.post(url+"read/", {"through": 1}, format="json").status_code == 200
    assert not teacher.get(root).json()["data"][0]["unread"]
    note.refresh_from_db()
    assert note.is_read
    assert send(teacher, url, "Yes, Tuesday works.").status_code == 201
    assert learner.get(root).json()["data"][0]["unread"]
    assert Notification.objects.filter(recipient=student, title=offer.display_name+" sent you a message.").exists()
    assert [m["sequence"] for m in as_user(student).get(url).json()["data"]["messages"]] == [1, 2]
    for outsider in (UserFactory(role="student"), UserFactory(role="instructor")):
        c = as_user(outsider)
        assert not c.get(root).json()["data"]
        assert c.get(url).status_code == send(c, url, "Hello").status_code == 404
        assert c.post(url+"read/", {"through": 2}, format="json").status_code == 404
    assert APIClient().get(url).status_code == 401
    assert start(teacher, offer).status_code == 403
    assert not EmailDelivery.objects.filter(notification__notification_type="english_message").exists()


@pytest.mark.parametrize("restriction", ["suspended", "draft", "unverified", "blocked", "inactive", "optout", "disabled"])
def test_revocation_on_every_operation(offer, restriction, settings):
    user = UserFactory(role="student")
    learner, teacher = as_user(user), as_user(offer.instructor.user)
    cid = start(learner, offer).json()["data"]["id"]
    if restriction in ("suspended", "draft"):
        offer.state = restriction
        offer.save()
    elif restriction == "unverified":
        offer.instructor.verification_status = "pending"
        offer.instructor.save()
    elif restriction == "inactive":
        user.is_active = False
        user.save()
    elif restriction == "blocked":
        EnglishConversation.objects.update(blocked=True)
    elif restriction == "optout":
        offer.opted_in = False
        offer.save()
    else:
        settings.ENGLISH_CHAT_LOCAL_PILOT = False
        assert not APIClient().get(root+"availability/").json()["data"]["enabled"]
    url = root+cid+"/"
    assert start(learner, offer).status_code in (403, 404)
    for client in (learner, teacher):
        assert client.get(url).status_code in (403, 404)
        assert send(client, url, "Hello").status_code in (403, 404)
        assert client.post(url+"read/", {"through": 1}, format="json").status_code in (403, 404)
    assert not EnglishMessage.objects.exists()


def test_validation_preferences_paging_and_limits(offer):
    learner = as_user(UserFactory(role="student"))
    teacher = as_user(offer.instructor.user)
    cid = start(learner, offer).json()["data"]["id"]
    url = root+cid+"/"
    for bad in (" ", "a"*2001, "x\x01y"):
        assert send(learner, url, bad).status_code == 400
    NotificationPreference.objects.update_or_create(user=offer.instructor.user, category="course_updates",
                                                    defaults={"in_app_enabled": False})
    for i in range(27):
        assert send(learner, url, f"Line {i}").status_code == 201
    assert send(learner, url, "Too soon").status_code == 429
    assert not Notification.objects.filter(notification_type="english_message").exists()
    for i in range(6):
        assert send(teacher, url, f"Reply {i}").status_code == 201
    batch = learner.get(url).json()["data"]
    assert [m["sequence"] for m in batch["messages"]] == list(range(4, 34))
    early = learner.get(url, {"before": batch["before"]}).json()["data"]
    assert [m["sequence"] for m in early["messages"]] == [1, 2, 3] and early["before"] is None
    assert learner.get(url, {"before": -1}).status_code == 400
    for _ in range(11):
        assert start(learner, offer).status_code == 200
    assert start(learner, offer).status_code == 429


@pytest.mark.django_db(transaction=True)
def test_concurrent_retries(offer):
    learner = UserFactory(role="student")
    def race(action):
        barrier = Barrier(2)
        def work(_):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                return action(as_user(learner))
            finally:
                connections.close_all()
        with ThreadPoolExecutor(2) as pool:
            return list(pool.map(work, range(2)))
    assert sorted(race(lambda c: start(c, offer).status_code)) == [200, 201]
    url = root+str(EnglishConversation.objects.get().pk)+"/"
    key = uuid4()
    assert sorted(race(lambda c: send(c, url, "Hello", key).status_code)) == [200, 201]
    assert EnglishMessage.objects.count() == Notification.objects.filter(notification_type="english_message").count() == 1
