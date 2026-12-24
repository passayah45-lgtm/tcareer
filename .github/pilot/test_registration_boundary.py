"""Combined branch regression: verified identity is not a completed registration."""
import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.users.models import User
from apps.users.tests.test_founder_operations import alerts, founder, roster  # noqa: F401


@pytest.mark.django_db(transaction=True)
def test_no_alert_before_explicit_role(google_token, roster, settings):
    client = APIClient()
    url = reverse("users:google-auth")
    token = google_token()
    before = User.objects.count()
    for _ in range(2):
        pending = client.post(url, {"id_token": token}, format="json")
        assert pending.json()["data"] == {"role_required": True}
        assert settings.AUTH_REFRESH_COOKIE_NAME not in pending.cookies
        assert User.objects.count() == before and not alerts().exists()

    payload = {"id_token": token, "role": "instructor"}
    assert client.post(url, payload, format="json").status_code == 201
    assert client.post(url, payload, format="json").status_code == 200
    assert User.objects.count() == before + 1
    assert alerts().get().status == "sent"
    account = User.objects.get(email="google@example.com")
    assert account.role == "instructor" and not account.is_staff and not account.is_superuser
