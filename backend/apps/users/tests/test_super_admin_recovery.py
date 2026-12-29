"""The public reset flow cannot stand in for privileged account recovery."""
import secrets
from unittest.mock import patch

import pytest
from rest_framework.test import APIClient

from apps.users.password_reset import PasswordResetToken
from apps.users.tests.factories import UserFactory
from tasks.email import send_password_reset_email


@pytest.mark.django_db
@pytest.mark.parametrize("held", [False, True])
@pytest.mark.parametrize("privileges", [
    {"is_superuser": True}, {"role": "super_admin"}, {"role": "platform_admin"}, {"role": "admin"},
])
def test_no_email_reset_even_with_queued_or_previously_issued_token(
    privileges, django_capture_on_commit_callbacks, held, settings
):
    settings.CORE_PRIVILEGE_HOLD = held
    user = UserFactory()
    original = user.password
    token = PasswordResetToken.create_for_user(user)
    assert token
    type(user).objects.filter(pk=user.pk).update(**privileges)
    assert PasswordResetToken.create_for_user(user) is None  # stale user instance
    client = APIClient()
    url = "/api/v1/auth/forgot-password/"
    with patch.object(send_password_reset_email, "delay") as dispatch:
        with django_capture_on_commit_callbacks(execute=True):
            response = client.post(url, {"email": user.email}, format="json")
            unknown = client.post(url, {"email": "unknown@example.invalid"}, format="json")
        assert response.status_code == unknown.status_code == 200
        assert response.data == unknown.data
        dispatch.assert_not_called()
    with patch("tasks.email.send_html_email") as send:
        send_password_reset_email.run(str(user.id), token)
        send.assert_not_called()
    password = secrets.token_urlsafe(32)
    result = client.post("/api/v1/auth/reset-password/", {
        "token": token, "password": password, "password_confirm": password,
    }, format="json")
    assert result.status_code == 400
    assert not PasswordResetToken.validate(token)
    user.refresh_from_db()
    assert user.password == original
    assert user.password_reset_tokens.get().used_at is None


@pytest.mark.django_db
@pytest.mark.parametrize("role", ["student", "instructor", "recruiter"])
def test_ordinary_reset_message_still_goes_to_login_email(django_capture_on_commit_callbacks, role):
    user = UserFactory(role=role)
    with patch.object(send_password_reset_email, "delay") as dispatch:
        with django_capture_on_commit_callbacks(execute=True):
            response = APIClient().post("/api/v1/auth/forgot-password/", {"email": user.email}, format="json")
        assert response.status_code == 200
        dispatch.assert_called_once()
    with patch("tasks.email.send_html_email") as send:
        send_password_reset_email.run(*dispatch.call_args.args)
        send.assert_called_once()
        assert send.call_args.args[-1] == [user.email]
