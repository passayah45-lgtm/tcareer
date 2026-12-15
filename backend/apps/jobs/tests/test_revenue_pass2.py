import pytest
from django.urls import reverse
from django.utils import timezone

from apps.analytics.models import AnalyticsEvent
from apps.audit.models import AuditLog
from apps.careers.models import Portfolio, PortfolioSkill, Resume, VisibilityChoice
from apps.jobs.models import (
    ApplicationStage,
    Interview,
    InterviewStatus,
    JobApplication,
    JobListing,
    SavedCandidate,
)
from apps.notifications.models import Notification
from apps.organizations.models import (
    CandidateProfileUnlock,
    Organization,
    OrganizationMembership,
    OrganizationRecruiterEntitlement,
    OrganizationRole,
    OrganizationType,
)
from apps.users.tests.factories import RecruiterFactory, UserFactory


@pytest.fixture
def recruiting_org(db):
    recruiter = RecruiterFactory()
    organization = Organization.objects.create(name="Hiring Co", organization_type=OrganizationType.COMPANY)
    OrganizationMembership.objects.create(
        organization=organization,
        user=recruiter,
        role=OrganizationRole.RECRUITER,
    )
    OrganizationRecruiterEntitlement.objects.create(
        organization=organization,
        max_recruiter_seats=3,
        can_post_jobs=True,
        can_search_candidates=True,
        can_view_candidate_profiles=True,
    )
    job = JobListing.objects.create(
        organization=organization,
        posted_by=recruiter,
        title="Backend Developer",
        company_name="Hiring Co",
        description="Build APIs.",
        requirements=["Python"],
        required_skills=["Python", "Django"],
        is_active=True,
    )
    return recruiter, organization, job


@pytest.mark.django_db
def test_closed_vacancy_preserves_draft_but_disallows_new_activity(api_client, recruiting_org):
    from apps.jobs.models import JobAlert, SavedJob
    from apps.jobs.services import JobAlertService
    _, org, job = recruiting_org
    candidate = UserFactory()
    draft = JobApplication.objects.create(candidate=candidate, organization=org, job=job, stage=ApplicationStage.DRAFT)
    alert = JobAlert(user=candidate, filters={"search": job.title})
    assert job in JobAlertService.matching_jobs(alert)
    job.expires_at = timezone.now() - timezone.timedelta(minutes=1)
    job.save(update_fields=["expires_at"])
    assert job not in JobAlertService.matching_jobs(alert)
    api_client.force_authenticate(candidate)
    assert not api_client.get(reverse("search:search"), {"q": job.title, "type": "job"}).data["jobs"]
    for name, args, data in (("job-apply", [job.pk], {}), ("student-saved-jobs", [], {"job_id": str(job.pk)}),
                             ("student-application-submit", [draft.pk], {})):
        assert api_client.post(reverse("jobs:" + name, args=args), data, format="json").status_code == 404
    assert api_client.get(reverse("jobs:student-application-detail", args=[draft.pk])).status_code == 200
    draft.refresh_from_db()
    assert draft.stage == ApplicationStage.DRAFT
    assert not SavedJob.objects.filter(job=job).exists()


@pytest.mark.django_db
def test_salary_visibility_across_discovery_and_employer_tools(api_client, recruiting_org):
    recruiter, org, job = recruiting_org
    job.salary_visible, job.salary_min, job.salary_max = False, 20, 45
    job.save()
    public = api_client.get(reverse("jobs:job-list"), {"sort": "salary_min"}).data["results"][0]
    assert (public["salary_min"], public["salary_max"], public["salary_display"]) == (None, None, "Not disclosed")
    assert not api_client.get(reverse("jobs:job-list"), {"salary_min": 1}).data["results"]
    result = api_client.get(reverse("search:search"), {"q": job.title, "type": "job"})
    assert result.data["jobs"][0]["salary_display"] == "Not disclosed"
    api_client.force_authenticate(recruiter)
    own = api_client.get(reverse("jobs:organization-jobs", args=[org.pk])).data[0]
    assert (own["salary_min"], own["salary_max"]) == (20, 45)
    job.salary_visible = True
    job.save(update_fields=["salary_visible"])
    assert api_client.get(reverse("jobs:job-list"), {"salary_min": 1}).data["results"][0]["salary_max"] == 45


@pytest.mark.django_db
def test_action_responses_respect_candidate_contact_preference(api_client, recruiting_org):
    from apps.users.models import UserPrivacySettings
    from apps.jobs.views import JobApplicationSerializer

    recruiter, organization, job = recruiting_org
    candidate = UserFactory()
    UserPrivacySettings.objects.update_or_create(user=candidate, defaults={"allow_recruiter_contact": False})
    api_client.force_authenticate(candidate)
    own = api_client.post(reverse("jobs:job-apply", args=[job.id]), {}, format="json")
    assert own.status_code == 201
    assert own.json()["data"]["candidate_email"] == candidate.email
    application = JobApplication.objects.get(pk=own.json()["data"]["id"])
    assert JobApplicationSerializer(application).data["candidate_email"] == ""
    api_client.force_authenticate(recruiter)
    action = api_client.post(reverse("jobs:bulk-archive", args=[organization.id]),
                             {"application_ids": [str(application.pk)]}, format="json")
    assert action.status_code == 200
    assert action.json()["data"][0]["candidate_email"] == ""


@pytest.mark.django_db
def test_candidate_can_apply_and_withdraw(api_client, recruiting_org):
    _, _, job = recruiting_org
    candidate = UserFactory()
    api_client.force_authenticate(user=candidate)

    response = api_client.post(
        reverse("jobs:job-apply", args=[job.id]),
        {"cover_letter": "I like APIs."},
        format="json",
    )

    assert response.status_code == 201
    application = JobApplication.objects.get(id=response.json()["data"]["id"])
    assert application.stage == ApplicationStage.APPLIED
    assert application.timeline.filter(event_type="application_created").exists()
    assert AuditLog.objects.filter(action="application_created", target_id=str(application.id)).exists()
    assert AnalyticsEvent.objects.filter(name="application_created", target_id=str(application.id)).exists()
    assert Notification.objects.filter(notification_type="application_received").exists()

    response = api_client.post(reverse("jobs:application-withdraw", args=[application.id]))

    assert response.status_code == 200
    application.refresh_from_db()
    assert application.stage == ApplicationStage.WITHDRAWN
    assert application.withdrawn_at is not None


@pytest.mark.django_db
def test_recruiter_can_move_application_and_add_note(api_client, recruiting_org):
    recruiter, organization, job = recruiting_org
    candidate = UserFactory()
    application = JobApplication.objects.create(job=job, organization=organization, candidate=candidate)
    api_client.force_authenticate(user=recruiter)

    response = api_client.post(
        reverse("jobs:application-stage-update", args=[organization.id, application.id]),
        {"stage": ApplicationStage.SHORTLISTED, "message": "Strong match."},
        format="json",
    )

    assert response.status_code == 200
    application.refresh_from_db()
    assert application.stage == ApplicationStage.SHORTLISTED
    assert application.timeline.filter(event_type="application_stage_changed").exists()
    assert AnalyticsEvent.objects.filter(name="application_stage_changed", target_id=str(application.id)).exists()
    assert Notification.objects.filter(recipient=candidate, notification_type="application_stage_changed").exists()

    response = api_client.post(
        reverse("jobs:application-notes", args=[organization.id, application.id]),
        {"body": "Good portfolio.", "is_internal": True},
        format="json",
    )

    assert response.status_code == 201
    assert application.notes.filter(body="Good portfolio.").exists()


@pytest.mark.django_db
def test_student_cannot_access_pipeline(api_client, recruiting_org):
    _, organization, _ = recruiting_org
    student = UserFactory()
    api_client.force_authenticate(user=student)

    response = api_client.get(reverse("jobs:pipeline-applications", args=[organization.id]))

    assert response.status_code == 403


@pytest.mark.django_db
def test_recruiter_dashboard_counts_pipeline(api_client, recruiting_org):
    recruiter, organization, job = recruiting_org
    JobApplication.objects.create(job=job, organization=organization, candidate=UserFactory(), stage=ApplicationStage.APPLIED)
    JobApplication.objects.create(job=job, organization=organization, candidate=UserFactory(), stage=ApplicationStage.SHORTLISTED)
    api_client.force_authenticate(user=recruiter)

    response = api_client.get(reverse("jobs:recruiter-dashboard", args=[organization.id]))

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["total_jobs"] == 1
    assert data["published_jobs"] == 1
    assert data["applications_received"] == 2
    assert data["applications_by_stage"][ApplicationStage.APPLIED] == 1
    assert data["seat_usage"]["max_recruiter_seats"] == 3


@pytest.mark.django_db
def test_candidate_search_and_save_candidate(api_client, recruiting_org):
    recruiter, organization, _ = recruiting_org
    candidate = UserFactory(
        full_name="Ada Candidate",
        is_public_profile=True,
        current_country="US",
        preferred_language="en",
    )
    portfolio = Portfolio.objects.create(
        user=candidate,
        visibility=VisibilityChoice.PUBLIC,
        headline="Backend Developer",
        desired_role="Backend Developer",
        location="New York",
        preferred_work_country="US",
        remote_preference="remote",
    )
    PortfolioSkill.objects.create(portfolio=portfolio, name="Python")
    Resume.objects.create(user=candidate, target_role="Backend Developer")
    CandidateProfileUnlock.objects.create(organization=organization, candidate=candidate, unlocked_by=recruiter)
    api_client.force_authenticate(user=recruiter)

    response = api_client.get(
        reverse("jobs:candidate-search", args=[organization.id]),
        {"skills": "Python", "country": "US", "remote_preference": "remote", "resume_available": "true"},
    )

    assert response.status_code == 200
    assert response.json()["meta"]["count"] == 1
    assert response.json()["data"][0]["full_name"] == "Ada Candidate"

    response = api_client.post(
        reverse("jobs:saved-candidates", args=[organization.id]),
        {"candidate_id": str(candidate.id), "labels": ["backend"], "private_notes": "Strong Django profile."},
        format="json",
    )

    assert response.status_code == 201
    assert SavedCandidate.objects.filter(organization=organization, candidate=candidate).exists()
    assert AnalyticsEvent.objects.filter(name="candidate_saved", target_id=str(candidate.id)).exists()


@pytest.mark.django_db
def test_assignment_is_tenant_bound_and_removed_staff_stop_receiving_interviews(api_client, recruiting_org):
    recruiter, org, job = recruiting_org
    colleague, other = RecruiterFactory(), RecruiterFactory()
    membership = OrganizationMembership.objects.create(organization=org, user=colleague, role="recruiter")
    foreign = Organization.objects.create(name="Other firm", organization_type=OrganizationType.COMPANY)
    OrganizationMembership.objects.create(organization=foreign, user=other, role="recruiter")
    application = JobApplication.objects.create(job=job, organization=org, candidate=UserFactory())
    api_client.force_authenticate(recruiter)
    url = reverse("jobs:application-assign", args=[org.pk, application.pk])
    def assign(person, manager=None):
        return api_client.post(url, {"assigned_recruiter": person and str(person.pk),
                                    "hiring_manager": manager and str(manager.pk)}, format="json")

    assert assign(colleague, other).status_code == 403
    assert assign(other).status_code == 403
    application.refresh_from_db()
    assert not application.assigned_recruiter_id and not application.hiring_manager_id
    assert assign(colleague, recruiter).status_code == 200
    membership.status = "removed"
    membership.save(update_fields=["status"])
    assert assign(colleague).status_code == 403
    response = api_client.post(reverse("jobs:interviews", args=[org.pk]), {
        "application_id": str(application.pk), "interview_type": "online",
        "scheduled_start": (timezone.now() + timezone.timedelta(days=1)).isoformat(),
    }, format="json")
    assert response.status_code == 201
    assert not Notification.objects.filter(recipient=colleague).exists()
    assert assign(None).status_code == 200


@pytest.mark.django_db
def test_interview_extra_participants_must_still_belong_to_hiring_org(api_client, recruiting_org):
    recruiter, org, job = recruiting_org
    candidate, colleague, other = UserFactory(), UserFactory(), UserFactory()
    membership = OrganizationMembership.objects.create(organization=org, user=colleague, role="recruiter")
    foreign = Organization.objects.create(name="Other firm", organization_type=OrganizationType.COMPANY)
    OrganizationMembership.objects.create(organization=foreign, user=other, role="recruiter")
    application = JobApplication.objects.create(job=job, organization=org, candidate=candidate)
    api_client.force_authenticate(recruiter)
    url = reverse("jobs:interviews", args=[org.pk])
    payload = {"application_id": str(application.pk), "interview_type": "online",
               "scheduled_start": (timezone.now() + timezone.timedelta(days=1)).isoformat()}
    def schedule(*people):
        return api_client.post(url, {**payload, "participant_ids": [str(p.pk) for p in people]}, format="json")

    assert schedule(colleague, other).status_code == 403
    assert not Interview.objects.filter(application=application).exists()
    assert not Notification.objects.filter(recipient=candidate).exists()
    assert schedule(candidate, recruiter, colleague).status_code == 201
    assert Interview.objects.get(application=application).participants.count() == 3
    membership.status = "removed"
    membership.save(update_fields=["status"])
    assert schedule(colleague).status_code == 403
    assert Interview.objects.filter(application=application).count() == 1


@pytest.mark.django_db
def test_interview_schedule_and_complete(api_client, recruiting_org):
    recruiter, organization, job = recruiting_org
    candidate = UserFactory()
    application = JobApplication.objects.create(job=job, organization=organization, candidate=candidate)
    api_client.force_authenticate(user=recruiter)

    response = api_client.post(
        reverse("jobs:interviews", args=[organization.id]),
        {
            "application_id": str(application.id),
            "interview_type": "online",
            "scheduled_start": (timezone.now() + timezone.timedelta(days=1)).isoformat(),
            "timezone": "UTC",
            "meeting_link": "https://meet.example.com/abc",
        },
        format="json",
    )

    assert response.status_code == 201
    interview = Interview.objects.get(id=response.json()["data"]["id"])
    application.refresh_from_db()
    assert application.stage == ApplicationStage.INTERVIEW_SCHEDULED
    assert interview.participants.filter(user=candidate).exists()
    from apps.jobs.views import InterviewSerializer
    assert InterviewSerializer(interview).fields["application"].read_only
    assert Notification.objects.filter(recipient=candidate, notification_type="interview_scheduled").exists()
    assert AnalyticsEvent.objects.filter(name="interview_scheduled", target_id=str(interview.id)).exists()

    response = api_client.patch(
        reverse("jobs:interview-update", args=[organization.id, interview.id]),
        {"status": InterviewStatus.COMPLETED},
        format="json",
    )

    assert response.status_code == 200
    application.refresh_from_db()
    assert application.stage == ApplicationStage.INTERVIEW_COMPLETED
    assert AnalyticsEvent.objects.filter(name="interview_completed", target_id=str(interview.id)).exists()


@pytest.mark.django_db
def test_recruiter_application_detail_returns_aggregate(api_client, recruiting_org):
    recruiter, organization, job = recruiting_org
    candidate = UserFactory()
    application = JobApplication.objects.create(job=job, organization=organization, candidate=candidate)
    api_client.force_authenticate(user=recruiter)

    response = api_client.get(reverse("jobs:application-detail", args=[organization.id, application.id]))

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["application"]["id"] == str(application.id)
    assert data["candidate"]["id"] == str(candidate.id)
    assert data["job"]["id"] == str(job.id)
    assert "timeline" in data
    assert "activity" in data
    assert "audit_history" in data


@pytest.mark.django_db
def test_recruiter_can_unlock_candidate(api_client, recruiting_org):
    recruiter, organization, _ = recruiting_org
    candidate = UserFactory(is_public_profile=True)
    api_client.force_authenticate(user=recruiter)

    response = api_client.post(reverse("jobs:candidate-unlock", args=[organization.id, candidate.id]))

    assert response.status_code == 201
    assert CandidateProfileUnlock.objects.filter(organization=organization, candidate=candidate).exists()
    assert AnalyticsEvent.objects.filter(name="candidate_unlocked", target_id=str(candidate.id)).exists()
