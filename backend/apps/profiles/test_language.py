import json
import logging
from datetime import datetime, timezone
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from rest_framework.test import APIClient
from apps.geo.models import Language
from apps.profiles.models import LearnerLanguageProfile
from apps.users.tests.factories import UserFactory
from apps.courses.tests.factories import PublishedCourseFactory, LessonFactory, VideoLessonFactory, EnrollmentFactory
from apps.payments.services import PaymentService
from apps.payments.models import Subscription

pytestmark = pytest.mark.django_db
PATH = "/api/v1/profiles/me/languages/en/"
FORM = dict(current_level=None, target_level="B2", goal="interviews", skills=["reading"],
            preferences=["individual"], timezone="Asia/Kolkata", schedule="Monday evenings")


@pytest.fixture(autouse=True)
def english_catalogue(db):
    # Transactional test flushes do not replay data migrations on --reuse-db.
    Language.objects.get_or_create(code="en", defaults={
        "name_en": "English", "name_local": "English", "is_content_language": True,
    })


def test_profile_survives_signout_and_new_login(api_client):
    from django.urls import reverse

    user = UserFactory()
    credentials = {"email": user.email, "password": "TestPass123!"}

    def sign_in(client):
        result = client.post(reverse("users:login"), credentials, format="json")
        assert result.status_code == 200
        client.credentials(HTTP_AUTHORIZATION="Bearer " + result.data["access"])
        return result.cookies["tcareer_csrf"].value

    csrf = sign_in(api_client)
    assert api_client.put(PATH, FORM, format="json").status_code == 200
    assert api_client.post(reverse("users:logout"), {}, HTTP_X_CSRFTOKEN=csrf, format="json").status_code == 204
    fresh = APIClient()
    assert fresh.get(PATH).status_code == 401
    sign_in(fresh)
    assert fresh.get(PATH).data["profile"] == FORM


def test_profile_private_and_idempotent(api_client, student_user):
    assert api_client.get(PATH).status_code == 401
    api_client.force_authenticate(student_user)
    assert api_client.get(PATH).data["profile"] is None
    for _ in range(2):
        assert api_client.put(PATH, FORM, format="json").status_code == 200
    assert LearnerLanguageProfile.objects.count() == 1
    other = APIClient()
    other.force_authenticate(UserFactory())
    assert other.get(PATH).data["profile"] is None
    assert other.put(PATH, {**FORM, "user": str(student_user.pk)}, format="json").status_code == 400
    assert api_client.get(PATH).data["profile"] == FORM
    assert api_client.get(PATH.replace("/en/", "/zz/")).status_code == 404


@pytest.mark.parametrize("field,value", [("target_level", "C4"), ("timezone", "Fake/City"), ("skills", ["private-input"]), ("assessed_level", "C2")])
def test_invalid_profile(authenticated_client, field, value):
    response = authenticated_client.put(PATH, {**FORM, field: value}, format="json")
    assert response.status_code == 400
    assert response.data["code"] == "validation_error"
    assert "private-input" not in response.content.decode()
    assert response["X-Request-ID"] == response.data["request_id"]
    assert response["X-Request-ID"].encode() not in response.content
    assert not LearnerLanguageProfile.objects.exists()


@pytest.mark.parametrize("zone", ["Africa/Conakry", "Asia/Kolkata", "America/New_York", "Asia/Calcutta", "UTC"])
def test_study_timezone_round_trip(authenticated_client, zone):
    payload = {**FORM, "timezone": zone}
    assert authenticated_client.put(PATH, payload, format="json").status_code == 200
    assert authenticated_client.put(PATH, {**payload, "timezone": "Africa/Guinea"}, format="json").status_code == 400
    assert authenticated_client.get(PATH).data["profile"] == payload
    assert LearnerLanguageProfile.objects.get().timezone == zone
    if zone == "America/New_York":
        saved_zone = ZoneInfo(LearnerLanguageProfile.objects.get().timezone)
        assert datetime(2026, 1, 1, tzinfo=saved_zone).utcoffset().total_seconds() == -5 * 3600
        assert datetime(2026, 7, 1, tzinfo=saved_zone).utcoffset().total_seconds() == -4 * 3600


def test_safe_error_and_diagnostics(authenticated_client, caplog):
    logger = logging.getLogger("common.exceptions")
    with patch.object(logger, "disabled", False), caplog.at_level(logging.ERROR), patch.object(
        LearnerLanguageProfile.objects, "update_or_create", side_effect=RuntimeError("secret-record")
    ):
        response = authenticated_client.put(PATH, FORM, format="json")
    assert response.status_code == 500
    assert response.json()["errors"] == {"detail": "Something went wrong. Please try again later."}
    assert "secret-record" not in response.content.decode() + caplog.text
    record = next(json.loads(r.message) for r in caplog.records if r.name == logger.name)
    assert record["request_id"] == response.data["request_id"] == response["X-Request-ID"]
    assert record["operation"] and record["exceptions"][0]["type"] == "RuntimeError"
    assert record["exceptions"][0]["frames"] and not LearnerLanguageProfile.objects.exists()


def test_course_access(api_client, student_user):
    course = PublishedCourseFactory()
    locked = LessonFactory(course=course)
    VideoLessonFactory(lesson=locked)
    preview = LessonFactory(course=course, is_free_preview=True)
    detail = f"/api/v1/courses/{course.slug}/"
    listing = f"/api/v1/courses/{course.pk}/lessons/"
    for client_user in (None, UserFactory(role="instructor")):
        api_client.force_authenticate(client_user)
        data = api_client.get(detail).data
        assert "email" not in data["instructor"]
        for rows in (data["lessons"], api_client.get(listing).data):
            by_id = {str(row["id"]): row for row in rows}
            assert by_id[str(locked.pk)]["content"] == "" and by_id[str(locked.pk)]["video"] is None
            assert by_id[str(preview.pk)]["content"] == preview.content
    EnrollmentFactory(user=student_user, course=course)
    api_client.force_authenticate(student_user)
    assert api_client.get(listing + f"{locked.pk}/").data["content"] == locked.content
    course.status = "draft"
    course.save()
    assert api_client.get(listing).status_code == 404
    assert api_client.get(listing + f"{preview.pk}/").status_code in (403, 404)
    api_client.force_authenticate(course.instructor)
    assert api_client.get(listing).status_code == 200


def test_subscription_callbacks_utc(student_user):
    sub = dict(id="sub_local", current_period_end=1800000000, status="active")
    with patch("apps.payments.services.get_stripe") as provider:
        provider.return_value.Subscription.retrieve.return_value = sub
        PaymentService.handle_checkout_complete(dict(metadata={"user_id": str(student_user.pk)}, subscription=sub["id"], customer="cus_local"))
    for stamp in (1800000000, 1801000000):
        if stamp != sub["current_period_end"]:
            PaymentService.handle_subscription_updated({**sub, "current_period_end": stamp})
        assert Subscription.objects.get(user=student_user).current_period_end == datetime.fromtimestamp(stamp, timezone.utc)
