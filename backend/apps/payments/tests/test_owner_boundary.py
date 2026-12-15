from datetime import timedelta
from unittest.mock import patch

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient, APIRequestFactory

from apps.payments.models import Subscription
from apps.users.tests.factories import UserFactory
from apps.users.services import AuthService


def test_anonymous_billing_and_unverified_events_do_not_dispatch(settings):
    from apps.payments import views

    settings.DEBUG = False
    factory = APIRequestFactory()
    with patch.object(views, "PaymentService") as service:
        for view in (views.create_checkout_session, views.create_billing_portal):
            assert view(factory.post("/", {}, format="json")).status_code == 401
        settings.STRIPE_WEBHOOK_SECRET = ""
        assert views.stripe_webhook(factory.post("/", {}, format="json")).status_code == 403
        settings.STRIPE_WEBHOOK_SECRET = "offline-test-only"
        assert views.stripe_webhook(factory.post("/", {}, format="json")).status_code == 400
        assert not service.mock_calls


@pytest.mark.django_db
def test_existing_session_reads_only_own_subscription_without_provider_calls():
    owner, other, internal = (UserFactory(role=role) for role in ("student", "student", "internal"))
    row = Subscription.objects.create(user=owner, stripe_customer_id="synthetic-customer",
                                      stripe_subscription_id="synthetic-subscription",
                                      current_period_end=timezone.now() + timedelta(days=2))
    url = reverse("payments:subscription-status")
    client = APIClient()
    assert client.get(url).status_code == 401
    with patch("apps.payments.views.PaymentService") as provider:
        for user in (owner, other, internal):
            client.credentials(HTTP_AUTHORIZATION="Bearer " + AuthService.issue_tokens(user)["access"])
            response = client.get(url, {"user": str(owner.pk)})
            if user == internal:
                assert response.status_code == 403
                for route in ("checkout", "billing-portal"):
                    assert client.post(reverse("payments:" + route)).status_code == 403
            else:
                assert response.status_code == 200
                assert response.data["has_subscription"] is (user == owner)
                assert not {"user", "stripe_subscription_id", "stripe_customer_id"}.intersection(response.data)
        assert not provider.mock_calls
    row.refresh_from_db()
    assert row.user_id == owner.pk
