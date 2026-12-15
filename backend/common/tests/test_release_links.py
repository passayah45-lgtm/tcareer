"""Single-use public actions must commit once, even across two DB connections."""
import secrets
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.db import connections
from django.test import override_settings
from rest_framework.test import APIClient

from apps.notifications.models import NotificationCategory, NotificationUnsubscribeToken
from apps.users.email_verification import EmailVerificationToken
from apps.users.password_reset import PasswordResetToken
from apps.users.tests.factories import UserFactory


@pytest.mark.django_db
def test_text_false_cannot_publish_or_opt_in():
    user = UserFactory()
    client = APIClient()
    client.force_authenticate(user)
    url = "/api/v1/auth/privacy/"
    assert client.patch(url, {"open_to_work": True}, format="json").status_code == 200
    assert client.patch(url, {"open_to_work": "false"}, format="json").status_code == 200
    assert client.get(url).data["open_to_work"] is False
    assert client.patch(url, {"open_to_work": "unknown"}, format="json").status_code == 400
    assert client.get(url).data["open_to_work"] is False
    for value in (True, "false"):
        assert client.patch("/api/v1/auth/me/update/", {"is_public_profile": value}, format="json").status_code == 200
    user.refresh_from_db()
    assert user.is_public_profile is False
    assert client.get(url).data["public_profile"] is False


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("kind", ["verify-email", "reset-password", "unsubscribe"])
def test_one_transaction_claims_each_link(kind):
    user = UserFactory(is_email_verified=False)
    route = "/api/v1/auth/" + kind + "/"
    if kind == "unsubscribe":
        row, token = NotificationUnsubscribeToken.create_token(user, NotificationCategory.JOB_ALERTS)
        route = f"/api/v1/notifications/unsubscribe/{token}/"
        payload = {}
    else:
        model = EmailVerificationToken if kind == "verify-email" else PasswordResetToken
        payload = {"token": model.create_for_user(user)}
        row = model.objects.get(user=user)
        if kind == "reset-password":
            password = secrets.token_urlsafe(32)
            payload.update(password=password, password_confirm=password)

    start = Barrier(2, timeout=10)

    def submit():
        try:
            start.wait()
            return APIClient().post(route, payload, format="json").status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [pool.submit(submit) for _ in range(2)]
        assert sorted(result.result(timeout=20) for result in results) == [200, 400]
    row.refresh_from_db()
    assert row.used_at
    user.refresh_from_db()
    if kind == "reset-password":
        assert user.check_password(password)
    if kind == "verify-email":
        assert user.is_email_verified


@pytest.mark.django_db
def test_malformed_account_links_do_not_consume_token():
    client = APIClient()
    for action in ("reset-password", "verify-email"):
        for data in ([], {"token": ["invalid"]}):
            assert client.post("/api/v1/auth/"+action+"/", data, format="json").status_code == 400
    assert client.post("/api/v1/auth/forgot-password/", {"email":[]}, format="json").status_code == 200


@pytest.mark.django_db
@override_settings(DEPLOY_ENVIRONMENT="production", DEBUG=False, MEDIACONVERT_WEBHOOK_SECRET="")
def test_callbacks_reject_missing_proof_before_payload_processing():
    client = APIClient()
    for path in ("courses/webhooks/mediaconvert/", "notifications/email/provider-webhook/"):
        assert client.post("/api/v1/"+path, {}, format="json").status_code == 403


@pytest.mark.django_db
@override_settings(MAILGUN_WEBHOOK_SIGNING_KEY="synthetic-only")
def test_malformed_mail_signature_is_rejected():
    for payload in ([], {"signature":"invalid"}, {"signature":{"signature":[]}}):
        result = APIClient().post("/api/v1/notifications/email/provider-webhook/?provider=mailgun",
                                  payload, format="json")
        assert result.status_code == 403


@pytest.mark.django_db
def test_invalid_job_event_does_not_match_an_empty_identifier(settings):
    settings.MEDIACONVERT_WEBHOOK_SECRET = secrets.token_hex()
    response = APIClient().post("/api/v1/courses/webhooks/mediaconvert/",
        {"detail-type":"MediaConvert Job State Change", "detail":{"status":"ERROR"}},
        format="json", HTTP_X_WEBHOOK_SECRET=settings.MEDIACONVERT_WEBHOOK_SECRET)
    assert response.status_code == 400
