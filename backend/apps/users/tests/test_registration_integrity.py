import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.apps import apps
from django.conf import settings
from django.db import close_old_connections, connection, connections
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.notifications.models import Notification
from apps.users.models import EmailVerificationToken, User
from apps.users.serializers import RegisterSerializer
from apps.users.services import AuthService

pytestmark = pytest.mark.django_db(transaction=True)


def register(client, **changes):
    data = {
        "email": "registration@example.test",
        "full_name": "Registration Fixture",
        "password": "Qa-training-782!",
        "password_confirm": "Qa-training-782!",
    }
    return client.post(reverse("users:register"), {**data, **changes}, format="json")


def assert_no_credentials(response):
    assert settings.AUTH_REFRESH_COOKIE_NAME not in response.cookies
    assert settings.AUTH_CSRF_COOKIE_NAME not in response.cookies
    assert b'"access":' not in response.content
    assert b'"refresh":' not in response.content


def test_committed_account_verification_and_rotating_session():
    client = APIClient()
    assert apps.get_model("users", "EmailVerificationToken") is EmailVerificationToken
    assert EmailVerificationToken._meta.db_table in connection.introspection.table_names()
    assert client.get("/api/v1/profiles/me/languages/en/").status_code == 401
    with patch("tasks.email.send_verification_email.delay") as dispatch:
        response = register(client)
    assert response.status_code == 201
    user = User.objects.get(pk=response.json()["data"]["user"]["id"])
    assert user.is_active and user.username and user.check_password("Qa-training-782!")
    assert not user.is_email_verified and not user.is_verified and user.role == "student"
    assert Notification.objects.filter(recipient=user).count() == 1
    assert OutstandingToken.objects.filter(user=user).count() == 1
    dispatch.assert_called_once()
    user_id, token = dispatch.call_args.args
    assert user_id == str(user.pk)
    verification = EmailVerificationToken.objects.get(user=user)
    assert (
        token != verification.token_hash and EmailVerificationToken.validate(token) == verification
    )
    for expected in (200, 400):
        assert (
            client.post(reverse("users:verify-email"), {"token": token}, format="json").status_code
            == expected
        )
    user.refresh_from_db()
    verification.refresh_from_db()
    assert user.is_email_verified and verification.used_at is not None

    client.credentials(HTTP_AUTHORIZATION="Bearer " + response.json()["data"]["access"])
    assert client.get(reverse("users:me")).json()["data"]["id"] == str(user.id)
    old_refresh = client.cookies[settings.AUTH_REFRESH_COOKIE_NAME].value
    refresh_url = "/api/v1/auth/token/refresh/"
    assert client.post(refresh_url, {}, format="json").status_code == 403
    refreshed = client.post(
        refresh_url,
        {},
        format="json",
        HTTP_X_CSRFTOKEN=client.cookies[settings.AUTH_CSRF_COOKIE_NAME].value,
    )
    assert refreshed.status_code == 200
    assert refreshed.cookies[settings.AUTH_REFRESH_COOKIE_NAME].value != old_refresh
    assert APIClient().post(refresh_url, {"refresh": old_refresh}, format="json").status_code == 401


@pytest.mark.parametrize("failure", ["verification_write", "commit"])
def test_db_failure_rolls_back_all_rows_and_sends_nothing(failure):
    if connection.vendor != "postgresql":
        pytest.skip("Exercises PostgreSQL statements and deferred FK checks")

    def fail_write(*args):
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1 FROM nonexistent_registration_fixture")

    original_issue = AuthService.issue_tokens

    def fail_commit(user):
        tokens = original_issue(user)
        EmailVerificationToken.objects.filter(user=user).update(user_id=uuid4())
        return tokens

    hook = (
        patch.object(EmailVerificationToken, "create_for_user", fail_write)
        if failure == "verification_write"
        else patch.object(AuthService, "issue_tokens", fail_commit)
    )
    before = [
        m.objects.count() for m in (User, EmailVerificationToken, OutstandingToken, Notification)
    ]
    with (
        hook,
        patch("tasks.email.send_verification_email.delay") as dispatch,
        patch("common.exceptions.logger.log") as log,
    ):
        response = register(APIClient())
    assert response.status_code == 500
    assert_no_credentials(response)
    errors = response.json()["errors"]
    assert errors["code"] == "internal_error" and errors["request_id"] == response["X-Request-ID"]
    evidence = str(log.call_args)
    assert (
        errors["request_id"] in evidence
        and ("IntegrityError" if failure == "commit" else "ProgrammingError") in evidence
    )
    for sensitive in (
        "registration@example.test",
        "nonexistent_registration_fixture",
        "Qa-training-782!",
    ):
        assert sensitive not in response.content.decode() and sensitive not in evidence
    assert before == [
        m.objects.count() for m in (User, EmailVerificationToken, OutstandingToken, Notification)
    ]
    dispatch.assert_not_called()


def test_broker_failure_after_commit_preserves_account_and_safe_diagnostics():
    def unavailable(*args):
        assert not connection.in_atomic_block
        raise ConnectionError("private-broker-marker")

    with (
        patch("tasks.email.send_verification_email.delay", side_effect=unavailable),
        patch("apps.users.views.logger.error") as log,
    ):
        response = register(APIClient())
    assert response.status_code == 201
    metadata = json.loads(log.call_args.args[1])
    assert (
        metadata["error_code"] == "registration_verification_dispatch_failed"
        and metadata["error_type"] == "ConnectionError"
    )
    assert metadata["request_id"] == response[
        "X-Request-ID"
    ] and "private-broker-marker" not in str(log.call_args)
    assert (
        EmailVerificationToken.objects.filter(user__email="registration@example.test").count() == 1
    )


def test_invalid_or_duplicate_registration_has_no_side_effects():
    with patch("tasks.email.send_verification_email.delay") as dispatch:
        assert register(APIClient()).status_code == 201
        before = [
            m.objects.count()
            for m in (User, EmailVerificationToken, OutstandingToken, Notification)
        ]
        for changes in ({}, {"email": "invalid"}, {"role": "super_admin"}):
            response = register(APIClient(), **changes)
            assert response.status_code == 400
            assert_no_credentials(response)
        assert before == [
            m.objects.count()
            for m in (User, EmailVerificationToken, OutstandingToken, Notification)
        ]
        dispatch.assert_called_once()


def test_refresh_for_missing_user_is_unauthorized():
    token = RefreshToken()
    token["user_id"] = str(uuid4())
    response = APIClient().post(
        "/api/v1/auth/token/refresh/", {"refresh": str(token)}, format="json"
    )
    assert response.status_code == 401
    assert_no_credentials(response)


def test_simultaneous_duplicate_registration_has_one_committed_winner():
    if connection.vendor != "postgresql":
        pytest.skip("Requires PostgreSQL unique index contention")
    barrier = Barrier(2)
    create = RegisterSerializer.create

    def synchronized_create(serializer, data):
        barrier.wait(timeout=10)
        return create(serializer, data)

    def worker():
        close_old_connections()
        try:
            return register(APIClient())
        finally:
            connections.close_all()

    with (
        patch.object(RegisterSerializer, "create", synchronized_create),
        # shared_task resolves per Celery app/thread. Replace the imported binding
        # so neither registration thread can publish to a real broker.
        patch("tasks.email.send_verification_email", spec=["delay"]) as task,
    ):
        dispatch = task.delay
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(lambda _: worker(), range(2)))
    assert sorted(r.status_code for r in responses) == [201, 400]
    assert_no_credentials(next(r for r in responses if r.status_code == 400))
    user = User.objects.get(email="registration@example.test")
    assert EmailVerificationToken.objects.filter(user=user).count() == 1
    assert OutstandingToken.objects.filter(user=user).count() == 1
    dispatch.assert_called_once()
    assert str(dispatch.call_args.args[0]) == str(user.pk)
