"""Cross-workspace read model: totals are not preview lengths."""
from datetime import timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from apps.careers.models import CareerResume, Portfolio, PortfolioSkill, Resume
from apps.courses.tests.factories import EnrollmentFactory, FreeCourseFactory, LessonFactory, LessonProgressFactory
from apps.jobs.models import Interview, JobApplication, JobListing
from apps.jobs.tests.test_student_career_pass2 import student_job_context
from apps.users.models import UserPrivacySettings
from apps.profiles.test_lesson_management import (
    booked_lesson_fixture, calendar_offer_fixture, payload, post, proposal, START, LATER,
)
from apps.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def summary(client, user, **params):
    client.force_authenticate(user=user)
    response = client.get(reverse("jobs:student-dashboard"), {"summary_only": 1, **params})
    assert response.status_code == 200, response.content[:250]
    assert "no-store" in response["Cache-Control"]
    return response.json()["data"]


def test_interviews_and_stages_are_counts_not_preview_lengths(api_client, student_job_context):
    user, org, job = student_job_context
    now = timezone.now()
    for i in range(10):
        listing = JobListing.objects.create(organization=org, title=f"Analyst {i}", company_name="Hiring")
        app = JobApplication.objects.create(candidate=user, job=listing, organization=org,
            stage="draft" if i == 9 else "interview_scheduled", is_archived=i == 8)
        if i < 8:
            Interview.objects.create(application=app, organization=org, interview_type="online",
                                     scheduled_start=now + timedelta(days=i or -1))
    data = summary(api_client, user)
    assert data["applications_submitted"] == 8
    assert data["student_analytics"]["applications_by_status"] == {"draft": 1, "interview_scheduled": 8}
    assert len(data["applications"]) == 5
    assert data["upcoming_interviews_total"] == 7
    events = data["schedule"]["events"]
    assert [e["at"] for e in events] == sorted(e["at"] for e in events)
    assert all("meeting_url" not in e and e["href"].startswith("/applications?") for e in events)
    default = api_client.get(reverse("jobs:student-dashboard")).json()["data"]
    assert len(default["upcoming_interviews"]) == 5 and default["upcoming_interviews_total"] == 7
    foreign = summary(api_client, UserFactory())
    assert not foreign["applications"] and not foreign["schedule"]["events"]


@pytest.mark.parametrize("visible,open_status", [(True, False), (False, True)])
def test_privacy_independent_and_resume_precedence(api_client, visible, open_status):
    user = UserFactory(is_public_profile=visible)
    UserPrivacySettings.objects.create(user=user, public_profile=visible, open_to_work=open_status)
    Resume.objects.create(user=user, title="Legacy")
    original = summary(api_client, user)
    assert original["resume_source"] == "original"
    assert original["career_goals"]["open_to_work"] is open_status
    assert original["career_goals"]["public_profile"] is visible
    selected = CareerResume.objects.create(user=user, title="Preferred", summary="Summary", is_default=True)
    CareerResume.objects.create(user=user, title="Other")
    CareerResume.objects.create(user=user, title="Past", is_archived=True)
    data = summary(api_client, user)
    assert data["resume_count"] == 2 and data["resume_id"] == str(selected.pk)
    assert data["resume_completion"] == 35 and data["has_original"]
    assert summary(api_client, UserFactory())["resume_source"] == "none"


def test_lms_scope_exact_progress_pagination_and_no_side_effects(api_client, settings):
    settings.AI_AUTHORIZED_PROVIDER_TYPES = ()
    user = UserFactory()
    course = FreeCourseFactory()
    row = EnrollmentFactory(user=user, course=course, last_accessed_at=timezone.now())
    item = LessonFactory(course=course)
    for published in (True, False):
        LessonProgressFactory(enrollment=row, lesson=LessonFactory(course=course, is_published=published),
                              is_completed=True)
    EnrollmentFactory(user=user, course=FreeCourseFactory(status="draft"))
    for status in ("expired", "refunded"):
        EnrollmentFactory(user=user, course=FreeCourseFactory(), status=status)
    EnrollmentFactory(course=FreeCourseFactory())
    for i in range(6):
        EnrollmentFactory(user=user, course=FreeCourseFactory(), status="completed")
    data = summary(api_client, user)
    assert data["ai_usage_summary"]["tutor"] == "disabled"
    courses = data["courses"]
    assert (courses["active"], courses["completed"], len(courses["items"])) == (1, 6, 6)
    current = courses["items"][0]
    assert current["percentage"] == 50 and current["next"]["id"] == str(item.pk)
    second = summary(api_client, user, course_page=2)["courses"]["items"]
    assert len(second) == 1 and second[0]["next"] is None and second[0] not in courses["items"]
    assert api_client.get(reverse("jobs:student-dashboard"), {"summary_only": 1, "course_page": -1}).status_code == 400


def test_skill_totals_and_bounded_jobs_queries(api_client, student_job_context):
    user, org, _ = student_job_context
    profile = Portfolio.objects.create(user=user)
    for i in range(15):
        PortfolioSkill.objects.create(portfolio=profile, name=f"Skill {i}")
    with CaptureQueriesContext(connection) as few:
        data = summary(api_client, user)
    assert data["skills_total"] == 15 and len(data["skills_summary"]) == 12
    for i in range(35):
        JobListing.objects.create(title=f"Role {i}", company_name="Hiring", organization=org, is_active=True)
    with CaptureQueriesContext(connection) as many:
        summary(api_client, type(user).objects.get(pk=user.pk))
    assert len(many) <= len(few) + 2
    assert not any(q["sql"].startswith(("INSERT", "UPDATE", "DELETE")) for q in many)


@pytest.mark.parametrize("role", ["internal", "instructor", "recruiter"])
def test_no_unrelated_workspace(api_client, role):
    api_client.force_authenticate(user=UserFactory(role=role))
    assert api_client.get(reverse("jobs:student-dashboard"), {"summary_only": 1}).status_code == 403


def test_scheduled_lesson_rechecks_reschedule_and_cancellation(api_client, setup):
    from apps.notifications.models import Notification
    booking, learner, teacher, _ = setup
    notices = Notification.objects.values_list("pk", "is_read")
    before = list(notices)
    def upcoming():
        return summary(api_client, learner)["schedule"]["events"]
    assert upcoming()[0]["at"] == START.isoformat().replace("+00:00", "Z")
    assert list(notices.all()) == before
    assert not summary(api_client, UserFactory())["schedule"]["events"]
    pid = proposal(booking, teacher)
    assert post(booking, learner, payload(booking, learner, "accept", proposal=pid)).status_code == 200
    assert upcoming()[0]["at"] == LATER.isoformat().replace("+00:00", "Z")
    assert post(booking, teacher, payload(booking, teacher, "cancel", reason="Private")).status_code == 200
    assert not upcoming()


def test_public_portfolio_never_infers_or_reveals_recruiter_preference(api_client):
    user = UserFactory(username="public-learner")
    prefs = UserPrivacySettings.objects.create(user=user, public_profile=True, open_to_work=True)
    Portfolio.objects.create(user=user, visibility="public")
    path = reverse("careers:portfolio-public", args=[user.username])
    assert not api_client.get(path).json()["data"]["open_to_work"]
    api_client.force_authenticate(user=user)
    assert api_client.get(path).json()["data"]["open_to_work"]
    prefs.public_profile = False
    prefs.save()
    api_client.force_authenticate(user=UserFactory())
    assert api_client.get(path).status_code == 404


def test_only_the_current_learners_saved_plan_is_projected(api_client):
    from apps.ai_platform.models import AICareerGoal, AICareerRoadmap
    user = UserFactory()
    goal = AICareerGoal.objects.create(user=user, title="Research", target_role="Analyst")
    AICareerRoadmap.objects.create(user=user, goal=goal, title="Explore", milestones=[
        {"status":"completed","title":"Past"}, {"status":"planned","title":"First project","private":"hidden"},
    ])
    AICareerRoadmap.objects.create(user=UserFactory(), title="Foreign")
    AICareerRoadmap.objects.create(user=user, title="Other goal")
    current = summary(api_client, user)["development"]["roadmap"]
    assert current["title"] == "Explore" and current["next_step"] == "First project"
    assert not {"estimated_cost","model_name","milestones","request"} & current.keys()
    user.is_active = False
    user.save(update_fields=["is_active"])
    assert api_client.get(reverse("jobs:student-dashboard"), {"summary_only":1}).status_code in (401,403)


@pytest.mark.parametrize("count", [0, 1, 13])
def test_portfolio_skill_preview_boundaries(api_client, count):
    user = UserFactory()
    profile = Portfolio.objects.create(user=user)
    for i in range(count):
        PortfolioSkill.objects.create(portfolio=profile, name=f"Knowledge {i}")
    result = summary(api_client, user)
    assert result["skills_total"] == count
    assert len(result["skills_summary"]) == min(count, 12)
    assert result["credits"] is None


def test_revoked_awards_and_expired_saved_jobs(api_client, student_job_context):
    from apps.certificates.models import Certificate
    from apps.jobs.models import SavedJob
    user, _, job = student_job_context
    course = FreeCourseFactory()
    enrollment = EnrollmentFactory(user=user, course=course, status="completed")
    award = Certificate.objects.create(user=user, course=course, enrollment=enrollment, cert_number="TC-CDTEST1234")
    job.expires_at = timezone.now() - timedelta(hours=1)
    job.save(update_fields=["expires_at"])
    SavedJob.objects.create(user=user, job=job)
    first = summary(api_client, user)
    assert first["certificates_earned"] == 1
    assert not first["saved_jobs"][0]["available"] and not first["recommended_jobs"]
    award.is_revoked = True
    award.save(update_fields=["is_revoked"])
    later = summary(api_client, user)
    assert not later["awards"] and later["certificates_earned"] == 0
    assert later["courses"]["completed"] == 1
    assert Certificate.objects.filter(pk=award.pk).exists()
