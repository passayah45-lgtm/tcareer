import os
import subprocess
from pathlib import Path

import pytest

from apps.certificates.models import Certificate
from apps.certificates.services import CertificateService
from apps.courses.services import CourseService
from apps.courses.tests.factories import CourseFactory, EnrollmentFactory, LessonFactory, PublishedCourseFactory


def credential(number, revoked=False, course=None):
    enrollment = EnrollmentFactory(course=course or PublishedCourseFactory())
    return Certificate.objects.create(
        user=enrollment.user, course=enrollment.course, enrollment=enrollment, cert_number=number,
        is_revoked=revoked, revoked_reason="private review evidence" if revoked else "",
    )


@pytest.mark.django_db
def test_public_verification_contract(api_client):
    valid = credential("TC-QA-VALID")
    revoked = credential("TC-QA-REVOKED", revoked=True)
    base = "/api/v1/certificates/verify/"
    response = api_client.get(base + valid.cert_number + "/")
    assert response.status_code == 200
    result = response.json()["data"]
    assert result["valid"] is True and result["outcome"] == "valid"
    assert set(result["certificate"]) == {"cert_number", "student_name", "course_title", "issued_at", "pdf_url"}
    for number, outcome in [(revoked.cert_number, "revoked"), ("TC-QA-ABSENT", "unknown")]:
        response = api_client.get(base + number + "/")
        assert response.status_code == 404
        decision = response.json()["errors"]
        assert decision["certificate"] is None and decision["outcome"] == outcome and decision["valid"] is False
        assert b"private review evidence" not in response.content


@pytest.mark.django_db
def test_owned_certificates(api_client, student_user):
    cert = credential("TC-QA-OWNED")
    url = "/api/v1/certificates/"
    denied = api_client.get(url)
    assert denied.status_code in (401, 403)
    assert set(denied.json()["errors"]) == {"detail"}
    api_client.force_authenticate(student_user)
    assert api_client.get(url).json()["data"] == []
    api_client.force_authenticate(cert.user)
    result, = api_client.get(url).json()["data"]
    assert result["cert_number"] == cert.cert_number and "id" not in result


@pytest.mark.parametrize(("url", "service", "method"), [
    ("/api/v1/certificates/verify/TC-QA-VALID/", CertificateService, "verify"),
    ("/api/v1/courses/", CourseService, "get_published_courses"),
])
@pytest.mark.django_db
def test_failure_is_not_a_decision_or_empty_catalog(api_client, monkeypatch, url, service, method):
    def fail(*args):
        raise RuntimeError("private infrastructure detail")
    monkeypatch.setattr(service, method, fail)
    response = api_client.get(url)
    assert response.status_code == 500 and response["X-Request-ID"]
    assert response.json()["errors"] == {"detail": "Something went wrong. Please try again later."}
    assert response.json()["data"] is None


@pytest.mark.django_db
def test_private_courses_and_paid_content(api_client):
    hidden = CourseFactory()
    course = PublishedCourseFactory()
    LessonFactory(course=course, is_free_preview=False, content="protected lesson")
    missing = api_client.get("/api/v1/courses/not-a-real-course/")
    private = api_client.get(f"/api/v1/courses/{hidden.slug}/")
    assert missing.status_code == private.status_code == 404
    assert missing.json() == private.json()
    detail = api_client.get(f"/api/v1/courses/{course.slug}/")
    lesson, = detail.json()["data"]["lessons"]
    assert detail.status_code == 200 and not lesson["is_accessible"]
    assert lesson["content"] == "" and lesson["video"] is None
    assert api_client.get("/api/v1/courses/?search=no-possible-match").json()["data"] == []


@pytest.mark.skipif(os.environ.get("TCAREER_BROWSER_TEST") != "1", reason="requires local Chrome and a built frontend")
@pytest.mark.django_db(transaction=True)
def test_discovery_in_chrome(live_server):
    from apps.tracks.models import CareerTrack
    CareerTrack.objects.create(title="Local QA engineering track", slug="local-qa-engineering", short_description="Test fixture")
    course = PublishedCourseFactory(title="Stage Four Local QA")
    credential("TC-QA-VALID", course=course)
    credential("TC-QA-REVOKED", revoked=True, course=course)
    private = CourseFactory()
    subprocess.run(["node", "tests/public-discovery.mjs"], check=True, timeout=160,
                   cwd=Path(__file__).resolve().parents[4] / "frontend",
                   env={**os.environ, "TEST_DISCOVERY_API": live_server.url,
                        "TEST_COURSE": course.slug, "TEST_PRIVATE_COURSE": private.slug})
