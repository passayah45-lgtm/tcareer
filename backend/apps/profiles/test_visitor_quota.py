import pytest
from rest_framework.test import APIClient
from rest_framework.throttling import AnonRateThrottle


@pytest.mark.django_db
@pytest.mark.parametrize("visit", ["first", "independent"])
def test_full_anonymous_allowance_per_test(visit):
    # Same route and IP in both cases; a second client is not a new identity.
    assert AnonRateThrottle().parse_rate(AnonRateThrottle().rate) == (100, 3600)
    route = "/api/v1/english/messages/availability/"
    client = APIClient()
    for _ in range(100):
        assert client.get(route).status_code == 200
    denied = APIClient().get(route)
    assert denied.status_code == 429 and int(denied["Retry-After"]) > 0

