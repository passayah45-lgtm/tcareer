from unittest.mock import patch

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.users.tests.factories import UserFactory


@pytest.mark.django_db
@pytest.mark.parametrize("google", [False, True])
@pytest.mark.parametrize("remember", [None, True, False])
def test_remember_me_survives_rotation(settings, google, remember):
    user = UserFactory()
    user.set_password("ExampleOnly7!")
    user.save()
    client = APIClient()
    options = {} if remember is None else {"remember_me": remember}
    if google:
        with patch("apps.users.services.AuthService.authenticate_google", return_value=(user, False)):
            login = client.post(reverse("users:google-auth"), {"id_token": "example", **options}, format="json")
    else:
        login = client.post(reverse("users:login"), {
            "email": user.email, "password": "ExampleOnly7!", **options,
        }, format="json")
    assert login.status_code == 200
    endpoint = reverse("users:token-refresh")
    assert client.post(endpoint, {}, format="json").status_code == 403
    rotated = client.post(endpoint, {}, format="json",
                          HTTP_X_CSRFTOKEN=login.cookies[settings.AUTH_CSRF_COOKIE_NAME].value)
    assert rotated.status_code == 200
    for response in [login, rotated]:
        assert "refresh" not in response.json()["data"]
        refresh = response.cookies[settings.AUTH_REFRESH_COOKIE_NAME]
        assert refresh["httponly"] and refresh["path"] == "/api/v1/auth/"
        for cookie in [refresh, response.cookies[settings.AUTH_CSRF_COOKIE_NAME]]:
            assert bool(cookie["secure"]) == settings.AUTH_COOKIE_SECURE
            assert cookie["samesite"] == settings.AUTH_COOKIE_SAMESITE
            if remember is False:
                assert not cookie["max-age"] and not cookie["expires"]
            else:
                assert int(cookie["max-age"]) == settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()
