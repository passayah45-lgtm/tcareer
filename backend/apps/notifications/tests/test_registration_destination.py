"""Synthetic grants only. No SMTP, external issuer, or real mailboxes."""
import json
import time
from unittest.mock import patch
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from django.core import mail
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from apps.notifications import founder, registration_destination as destination
from apps.notifications.management.commands.check_founder_alerts import inspect_alerts
from apps.notifications.models import EmailDelivery
from apps.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(settings):
    user = UserFactory(role="super_admin", is_staff=True, is_superuser=True, is_active=True,
                       is_verified=True, is_email_verified=True)
    settings.CORE_PRIVILEGE_HOLD = False
    settings.FOUNDER_ALERT_USER_ID = ""
    settings.FOUNDER_ALERT_EMAIL = ""
    settings.FOUNDER_CONTROLLED_ACCOUNTS = json.dumps({
        "super_admin": str(user.pk), "instructor": str(UserFactory(role="instructor").pk),
        "platform_admin": str(UserFactory(role="platform_admin").pk),
    })
    return user


@pytest.fixture
def grant(owner, settings, monkeypatch):
    signer = Ed25519PrivateKey.generate()
    settings.FOUNDER_REGISTRATION_VERIFY_KEY = signer.public_key().public_bytes_raw().hex()
    settings.FOUNDER_REGISTRATION_GRANT_ID = str(uuid4())
    now = int(time.time())
    claims = dict(iss=destination.ISSUER, aud=destination.AUDIENCE, sub=str(owner.pk),
                  jti=settings.FOUNDER_REGISTRATION_GRANT_ID, iat=now, exp=now + 600,
                  mailbox_verified=True, registration_approved=True, email="syntheticfixture@gmail.com")
    monkeypatch.setattr(destination, "read_receipt", lambda: jwt.encode(claims, signer, algorithm="EdDSA"))
    return claims


def enable(owner, role="student"):
    status = founder.registration_status(owner, timezone.now())
    choice = next(row for row in status["choices"] if row["role"] == role)
    assert not choice["enabled"]
    founder.change_registration(owner, {**choice, "enabled": True})


@pytest.mark.parametrize("role", ["student", "instructor", "recruiter"])
def test_registration_only_after_opt_in(owner, grant, role):
    original = owner.email
    founder.registration(UserFactory(role=role), "Google")
    assert not EmailDelivery.objects.filter(template_key="founder_alert").exists()
    enable(owner, role)
    founder.registration(UserFactory(role=role), "email")
    item = EmailDelivery.objects.get(template_key="founder_alert")
    report = inspect_alerts()
    assert report["destination_mode"] == "separate" and not report["delivery_verified"]
    assert report["opt_ins"][role] and item.recipient_email == ""
    assert "bound_email" not in item.metadata and item.metadata["bound_registration"]
    for value in [grant["email"], grant["jti"], original]:
        assert value not in json.dumps([item.metadata, item.body, report])
    founder.deliver(item.pk)
    assert [m.to for m in mail.outbox] == [[grant["email"]]]
    assert founder.recipient() is None
    owner.refresh_from_db()
    assert owner.email == original and owner.is_email_verified


@pytest.mark.parametrize("fault", ["missing", "partial", "other_signer", "other_owner", "wrong_grant",
                                   "login_alias", "unverified", "unauthorized", "expiry", "future",
                                   "lifetime", "purpose", "issuer", "injection", "hold", "bad_roster"])
def test_invalid_grant_never_falls_back_to_login(owner, grant, settings, monkeypatch, fault):
    settings.FOUNDER_ALERT_USER_ID = str(owner.pk)
    settings.FOUNDER_ALERT_EMAIL = owner.email
    if fault == "missing":
        monkeypatch.setattr(destination, "read_receipt", lambda: None)
    elif fault == "partial":
        settings.FOUNDER_REGISTRATION_GRANT_ID = ""
    elif fault == "other_signer":
        settings.FOUNDER_REGISTRATION_VERIFY_KEY = Ed25519PrivateKey.generate().public_key().public_bytes_raw().hex()
    elif fault == "hold":
        settings.CORE_PRIVILEGE_HOLD = True
    elif fault == "bad_roster":
        settings.FOUNDER_CONTROLLED_ACCOUNTS = "{}"
    elif fault == "login_alias":
        owner.email = "synthetic.fixture+admin@googlemail.com"
        owner.save(update_fields=["email"])
        settings.FOUNDER_ALERT_EMAIL = owner.email
    else:
        grant.update({
            "other_owner": {"sub": str(uuid4())}, "wrong_grant": {"jti": str(uuid4())},
            "unverified": {"mailbox_verified": False}, "unauthorized": {"registration_approved": 1},
            "expiry": {"exp": grant["iat"] - 1}, "future": {"iat": grant["iat"] + 60},
            "lifetime": {"exp": grant["iat"] + 31 * 86400}, "purpose": {"aud": "recovery"},
            "issuer": {"iss": "login"}, "injection": {"email": "syntheticfixture@gmail.com\nBcc: x"},
        }[fault])
    assert founder.registration_status(owner, timezone.now()) is None
    with pytest.raises(PermissionDenied):
        founder.change_registration(owner, {})
    founder.registration(UserFactory(role="student"), "email")
    assert not EmailDelivery.objects.filter(template_key="founder_alert").exists()


def test_incidents_never_redirect_and_old_login_opt_in_does_not_transfer(owner, settings, grant):
    settings.FOUNDER_ALERT_EMAIL, settings.FOUNDER_ALERT_USER_ID = owner.email, str(owner.pk)
    with patch.object(destination.settings, "FOUNDER_REGISTRATION_VERIFY_KEY", ""), \
            patch.object(destination.settings, "FOUNDER_REGISTRATION_GRANT_ID", ""):
        enable(owner)
        founder.registration(UserFactory(role="student"), "Google")
    old = EmailDelivery.objects.get(template_key="founder_alert")
    founder.deliver(old.pk)
    old.refresh_from_db()
    assert old.status == "cancelled" and not mail.outbox
    enable(owner)
    founder.enqueue(owner, "incident:security:test", "Incident", "Synthetic", "/platform/dashboard")
    founder.deliver(EmailDelivery.objects.get(operator_event="incident:security:test").pk)
    assert [m.to for m in mail.outbox] == [[owner.email]]


def test_older_worker_cannot_accept_separate_delivery(owner, settings, grant):
    settings.FOUNDER_ALERT_EMAIL = owner.email
    settings.FOUNDER_ALERT_USER_ID = str(owner.pk)
    enable(owner)
    founder.registration(UserFactory(role="student"), "email")
    item = EmailDelivery.objects.get(template_key="founder_alert")
    assert item.metadata.get("bound_email") != founder.binding(owner)
    settings.FOUNDER_REGISTRATION_VERIFY_KEY = ""
    settings.FOUNDER_REGISTRATION_GRANT_ID = ""
    enable(owner)
    founder.deliver(item.pk)
    item.refresh_from_db()
    assert item.status == "cancelled" and not mail.outbox


def test_renewal_requires_new_opt_ins_even_for_same_mailbox(owner, settings, grant):
    enable(owner)
    founder.registration(UserFactory(role="student"), "email")
    item = EmailDelivery.objects.get(template_key="founder_alert")
    grant["jti"] = settings.FOUNDER_REGISTRATION_GRANT_ID = str(uuid4())
    enable(owner)
    founder.deliver(item.pk)
    item.refresh_from_db()
    assert item.status == "cancelled" and not mail.outbox


@pytest.mark.parametrize("fault", ["withdrawn", "changed", "revoked", "hold", "expired"])
def test_route_rechecked_at_handoff(owner, grant, settings, monkeypatch, fault):
    enable(owner)
    founder.registration(UserFactory(role="student"), "Google")
    item = EmailDelivery.objects.get(template_key="founder_alert")

    def change():
        if fault == "withdrawn":
            status = founder.registration_status(owner, timezone.now())
            choice = next(row for row in status["choices"] if row["role"] == "student")
            founder.change_registration(owner, {**choice, "enabled": False})
        elif fault == "changed":
            grant["email"] = "otherfixture@gmail.com"
        elif fault == "revoked":
            monkeypatch.setattr(destination, "read_receipt", lambda: None)
        elif fault == "hold":
            settings.CORE_PRIVILEGE_HOLD = True
        else:
            grant["exp"] = grant["iat"] - 1

    with patch("django.core.mail.get_connection") as connect, patch("django.core.mail.EmailMessage.send") as send:
        connect.return_value.__enter__.side_effect = change
        founder.deliver(item.pk)
        connect.return_value.__enter__.assert_called_once()
        send.assert_not_called()
    item.refresh_from_db()
    assert item.status == "cancelled"
