"""Real signup views and worker, synthetic identities and a private TLS receiver."""
import json
import runpy

import pytest
from django.db import transaction
from django.urls import reverse
from rest_framework.test import APIClient

from apps.notifications.founder import registration
from apps.notifications.models import OwnerRegistrationEvent as Event
from apps.owner_reporting import background, private_mail, source
from apps.owner_reporting.models import Registration, Seat
from apps.owner_reporting.test_background import lab, enrolled, opted, worker  # noqa: F401
from apps.owner_reporting.test_gmail import receiver, credential  # noqa: F401
from apps.users.tests.factories import UserFactory
from config.settings import base
from apps.users.tests.test_founder_operations import founder, controlled_roster, alerts  # noqa: F401
from owner_mail_service import NoticeService

pytestmark = pytest.mark.django_db(transaction=True, databases=["default", "registration_source"])


@pytest.mark.parametrize("channel", ["email", "Google"])
def test_committed_signup_and_replay(worker, controlled_roster, google_token, channel, settings, monkeypatch, receiver):
    monkeypatch.setenv("OWNER_REGISTRATION_SOURCE_PIN", worker.policy.pin)
    monkeypatch.setenv("FOUNDER_CONTROLLED_ACCOUNTS", json.dumps(controlled_roster))
    settings.OWNER_REGISTRATION_SOURCE_PIN = runpy.run_path(base.__file__)["OWNER_REGISTRATION_SOURCE_PIN"]
    assert settings.OWNER_REGISTRATION_SOURCE_PIN == worker.policy.pin
    relay = NoticeService(approval=worker.approval, smtp=credential(worker.approval.binding))
    monkeypatch.setattr(private_mail, "exchange", lambda path, uid, frame: relay.handle(frame))
    client = APIClient()
    if channel == "Google":
        url = reverse("users:google-auth")
        payload = {"id_token": google_token(), "role": "student"}
    else:
        url = "/api/v1/auth/register/"
        payload = dict(email="fresh@example.test", full_name="Example Account", role="student",
                       password="Private-test-Only708!", password_confirm="Private-test-Only708!")
    assert client.post(url, payload, format="json").status_code == 201
    assert client.post(url, payload, format="json").status_code == (200 if channel == "Google" else 400)
    assert not alerts().exists() and not Seat.objects.get().session
    item = Event.objects.get()
    assert item.policy == worker.policy.pin and not item.consumed
    assert source.import_committed() == 1
    Event.objects.update(consumed=False)
    assert source.import_committed() == 1 and source.import_committed() == 0
    assert Registration.objects.count() == 1
    assert background.run_batch() == 1 and background.run_batch() == 0
    message, = receiver
    assert message["To"] == worker.policy.gmail
    assert message.get_content().strip() == "A new registration was recorded on T-Career."


def test_source_guards_and_rollback(worker, controlled_roster, settings):
    from apps.users.models import User

    user = UserFactory(role="student", is_active=True)
    settings.OWNER_REGISTRATION_SOURCE_PIN = worker.policy.pin
    with transaction.atomic():
        registration(user, "email")
        assert Event.objects.count() == 1
        transaction.set_rollback(True)
    with transaction.atomic():
        registration(User.objects.get(pk=controlled_roster["student"]), "email")
        registration(UserFactory(role="student", is_staff=True), "email")
        registration(UserFactory(role="student", is_active=False), "Google")
        settings.CORE_PRIVILEGE_HOLD = True
        registration(user, "email")
        settings.CORE_PRIVILEGE_HOLD = False
        settings.OWNER_REGISTRATION_SOURCE_PIN = "invalid"
        registration(user, "email")
        settings.OWNER_REGISTRATION_SOURCE_PIN = "0" * 64
        settings.FOUNDER_CONTROLLED_ACCOUNTS = ""
        registration(user, "email")
        assert not Event.objects.exists()
        settings.FOUNDER_CONTROLLED_ACCOUNTS = json.dumps(controlled_roster)
        registration(user, "email")
    assert not Event.objects.get().consumed
    assert source.import_committed() == 0 and not Registration.objects.exists()
    worker.sender.assert_not_called()
