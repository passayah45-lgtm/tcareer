import pytest
from django.urls import reverse

from apps.analytics.models import AnalyticsEvent
from apps.audit.models import AuditLog
from apps.jobs.models import JobListing
from apps.organizations.models import (
    Organization,
    OrganizationMembership,
    OrganizationRecruiterEntitlement,
    OrganizationRole,
    OrganizationType,
)
from apps.users.tests.factories import RecruiterFactory, UserFactory


def _job_payload(title="Backend Developer"):
    return {
        "title": title,
        "company_name": "Hiring Co",
        "description": "Build APIs.",
        "requirements": ["Python"],
    }


@pytest.fixture
def recruiter_org(db):
    recruiter = RecruiterFactory()
    organization = Organization.objects.create(name="Hiring Co", organization_type=OrganizationType.COMPANY)
    OrganizationMembership.objects.create(
        organization=organization,
        user=recruiter,
        role=OrganizationRole.RECRUITER,
    )
    OrganizationRecruiterEntitlement.objects.create(
        organization=organization,
        max_recruiter_seats=1,
        can_post_jobs=True,
        can_search_candidates=True,
        can_view_candidate_profiles=True,
    )
    return recruiter, organization


@pytest.mark.django_db
def test_recruiter_can_create_publish_archive_and_list_org_job(api_client, recruiter_org):
    recruiter, organization = recruiter_org
    api_client.force_authenticate(user=recruiter)

    response = api_client.post(
        reverse("jobs:organization-jobs", args=[organization.id]),
        _job_payload(),
        format="json",
    )

    assert response.status_code == 201
    job_id = response.json()["data"]["id"]
    job = JobListing.objects.get(id=job_id)
    assert job.organization == organization
    assert job.posted_by == recruiter
    assert not job.is_active
    assert AuditLog.objects.filter(action="job_created", target_id=str(job.id)).exists()

    response = api_client.post(reverse("jobs:organization-job-publish", args=[organization.id, job.id]))
    assert response.status_code == 200
    job.refresh_from_db()
    assert job.is_active
    assert AuditLog.objects.filter(action="job_published", target_id=str(job.id)).exists()
    assert AnalyticsEvent.objects.filter(name="job_published", target_id=str(job.id)).exists()

    response = api_client.get(reverse("jobs:organization-jobs", args=[organization.id]))
    assert response.status_code == 200
    assert len(response.json()["data"]) == 1

    response = api_client.post(reverse("jobs:organization-job-archive", args=[organization.id, job.id]))
    assert response.status_code == 200
    job.refresh_from_db()
    assert not job.is_active


@pytest.mark.django_db
def test_membership_revocation_removes_job_owner_access(api_client, recruiter_org):
    recruiter, org = recruiter_org
    api_client.force_authenticate(user=recruiter)
    listed = reverse("jobs:organization-jobs", args=[org.pk])
    created = api_client.post(listed, _job_payload(), format="json")
    assert created.status_code == 201
    job = JobListing.objects.get(pk=created.json()["data"]["id"])
    other_org = Organization.objects.create(name="QA second tenant", organization_type=OrganizationType.COMPANY)
    response = api_client.get(reverse("jobs:organization-jobs", args=[other_org.pk]))
    assert response.status_code == 403
    membership = OrganizationMembership.objects.get(organization=org, user=recruiter)
    membership.status = "suspended"
    membership.save(update_fields=["status"])
    assert api_client.get(listed).status_code == 403
    assert api_client.patch(reverse("jobs:organization-job-update", args=[org.pk,job.pk]),
                            {"title":"Not applied"}, format="json").status_code == 403
    assert api_client.post(reverse("jobs:organization-job-publish", args=[org.pk,job.pk])).status_code == 403
    assert api_client.get(reverse("jobs:pipeline-applications", args=[org.pk])).status_code == 403
    job.refresh_from_db()
    assert job.posted_by_id == recruiter.pk and job.title != "Not applied" and not job.is_active


@pytest.mark.django_db
def test_company_admin_can_manage_only_own_tenant(api_client, recruiter_org):
    _, org = recruiter_org
    user = UserFactory()
    OrganizationMembership.objects.create(user=user, organization=org, role=OrganizationRole.COMPANY_ADMIN)
    other = Organization.objects.create(name="Second QA company", organization_type=OrganizationType.COMPANY)
    OrganizationRecruiterEntitlement.objects.create(organization=other, can_post_jobs=True)
    api_client.force_authenticate(user=user)
    own = reverse("jobs:organization-jobs", args=[org.pk])
    foreign = reverse("jobs:organization-jobs", args=[other.pk])
    assert api_client.post(own, _job_payload(), format="json").status_code == 201
    assert api_client.get(own).status_code == 200
    assert api_client.get(foreign).status_code == 403
    assert api_client.post(foreign, _job_payload(), format="json").status_code == 403
    assert not JobListing.objects.filter(organization=other).exists()


@pytest.mark.django_db
def test_admin_job_queryset_honors_membership_even_for_superuser(api_client, client, recruiter_org):
    recruiter, org = recruiter_org
    api_client.force_authenticate(user=recruiter)
    assert api_client.post(reverse("jobs:organization-jobs", args=[org.pk]),
                           _job_payload("QA private draft"), format="json").status_code == 201
    staff = UserFactory(is_staff=True, is_superuser=True)
    client.force_login(staff)
    listing = reverse("admin:jobs_joblisting_changelist")
    assert b"QA private draft" not in client.get(listing).content
    OrganizationMembership.objects.create(user=staff, organization=org, role=OrganizationRole.COMPANY_ADMIN)
    assert b"QA private draft" in client.get(listing).content


@pytest.mark.django_db
def test_generic_staff_cannot_list_or_create_tenant_jobs(api_client, recruiter_org):
    _, organization = recruiter_org
    api_client.force_authenticate(user=UserFactory(is_staff=True, is_superuser=True))
    endpoint = reverse("jobs:organization-jobs", args=[organization.pk])
    assert api_client.get(endpoint).status_code == 403
    assert api_client.post(endpoint, _job_payload(), format="json").status_code == 403
    assert not JobListing.objects.filter(organization=organization).exists()


@pytest.mark.django_db
def test_student_cannot_create_job(api_client, recruiter_org):
    _, organization = recruiter_org
    student = UserFactory()
    api_client.force_authenticate(user=student)

    response = api_client.post(
        reverse("jobs:organization-jobs", args=[organization.id]),
        _job_payload(),
        format="json",
    )

    assert response.status_code == 403


@pytest.mark.django_db
def test_recruiter_without_entitlement_cannot_create_job(api_client):
    recruiter = RecruiterFactory()
    organization = Organization.objects.create(name="No Seats Co", organization_type=OrganizationType.COMPANY)
    OrganizationMembership.objects.create(
        organization=organization,
        user=recruiter,
        role=OrganizationRole.RECRUITER,
    )
    api_client.force_authenticate(user=recruiter)

    response = api_client.post(
        reverse("jobs:organization-jobs", args=[organization.id]),
        _job_payload(),
        format="json",
    )

    assert response.status_code == 403
