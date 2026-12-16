import os
from uuid import uuid4

import pytest
from django.db import connections
from rest_framework.test import APIClient
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle
from apps.users.tests.factories import (
    UserFactory,
    InstructorFactory,
    RecruiterFactory,
    AdminFactory,
)


@pytest.fixture(autouse=True)
def anonymous_throttle_namespace(monkeypatch):
    # Both DRF defaults charge anonymous visitors by IP. Keep the real
    # identity policy and cache lifetime, but separate independent test cases.
    prefix = uuid4().hex + ":"
    identify = AnonRateThrottle.get_ident

    def test_ident(self, request):
        return prefix + str(identify(self, request))

    for throttle in (AnonRateThrottle, UserRateThrottle):
        monkeypatch.setattr(throttle, "get_ident", test_ident)


@pytest.fixture(scope="session")
def django_db_modify_db_settings(django_db_modify_db_settings_parallel_suffix, tmp_path_factory):
    db = connections["default"]
    if os.environ.get("TCAREER_BROWSER_TEST") == "1" and db.vendor == "sqlite":
        # The threaded live_server shares one connection when SQLite is in memory.
        # Give concurrent browser requests independent connections to a disposable DB.
        db.settings_dict["TEST"]["NAME"] = str(tmp_path_factory.mktemp("browser-db") / "test.sqlite3")


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def student_user(db):
    return UserFactory()


@pytest.fixture
def instructor_user(db):
    return InstructorFactory()


@pytest.fixture
def recruiter_user(db):
    return RecruiterFactory()


@pytest.fixture
def admin_user(db):
    return AdminFactory()


@pytest.fixture
def authenticated_client(api_client, student_user):
    """APIClient authenticated as a student."""
    api_client.force_authenticate(user=student_user)
    api_client.user = student_user
    return api_client


@pytest.fixture
def instructor_client(api_client, instructor_user):
    """APIClient authenticated as an instructor."""
    api_client.force_authenticate(user=instructor_user)
    api_client.user = instructor_user
    return api_client


@pytest.fixture
def recruiter_client(api_client, recruiter_user):
    """APIClient authenticated as a recruiter."""
    api_client.force_authenticate(user=recruiter_user)
    api_client.user = recruiter_user
    return api_client


@pytest.fixture
def admin_client(api_client, admin_user):
    """APIClient authenticated as an admin."""
    api_client.force_authenticate(user=admin_user)
    api_client.user = admin_user
    return api_client
