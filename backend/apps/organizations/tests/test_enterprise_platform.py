import pytest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from django.db import connections, IntegrityError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.careers.models import Portfolio, PortfolioSkill
from apps.courses.models import Course, Enrollment
from apps.organizations.models import (
    BulkImportJob,
    Cohort,
    CohortMember,
    DataExportJob,
    Department,
    DepartmentMember,
    EnterpriseReportJob,
    EnterpriseWorkerStatus,
    Organization,
    OrganizationMembership,
    OrganizationPolicy,
    OrganizationProfile,
    OrganizationRole,
    OrganizationTeam,
    TeamMember,
    OrganizationType,
)
from common.permission_service import PermissionService
from apps.organizations.services import EnterpriseOrganizationService
from apps.users.tests.factories import UserFactory


pytestmark = pytest.mark.django_db


@pytest.fixture
def enterprise_org():
    admin = UserFactory(role="company_admin")
    student = UserFactory(email="learner@example.com")
    outsider = UserFactory()
    organization = Organization.objects.create(
        name="Enterprise Co",
        organization_type=OrganizationType.ENTERPRISE,
        status="active",
        created_by=admin,
    )
    admin_membership = OrganizationMembership.objects.create(
        organization=organization,
        user=admin,
        role=OrganizationRole.COMPANY_ADMIN,
    )
    student_membership = OrganizationMembership.objects.create(
        organization=organization,
        user=student,
        role=OrganizationRole.STUDENT,
    )
    return {
        "admin": admin,
        "student": student,
        "outsider": outsider,
        "organization": organization,
        "admin_membership": admin_membership,
        "student_membership": student_membership,
    }


def test_summary_projections_respect_tenant_scope_and_preserve_audit_history(api_client, enterprise_org):
    org = enterprise_org["organization"]
    manager = enterprise_org["admin"]
    viewer = enterprise_org["student"]
    membership = enterprise_org["student_membership"]
    membership.role = OrganizationRole.REPORT_VIEWER
    membership.save(update_fields=["role"])
    job = BulkImportJob.objects.create(organization=org, import_type="students", created_by=manager)
    event = AuditLog.objects.create(organization_id=org.id, action="example", metadata={
        "severity": "warning", "internal_remarks": "private synthetic note",
    })
    foreign = Organization.objects.create(name="Separate faculty", organization_type=OrganizationType.ENTERPRISE)
    AuditLog.objects.create(organization_id=foreign.id, action="foreign-event")
    dash = reverse("organizations:enterprise-dashboard", args=[org.id])
    api_client.force_authenticate(viewer)
    data = api_client.get(dash).json()["data"]
    assert data["recent_imports"] == []
    assert [r["action"] for r in data["recent_audit_activity"]] == ["example"]
    assert data["recent_audit_activity"][0]["metadata"] == {"severity": "warning"}
    assert api_client.get(reverse("organizations:enterprise-import-jobs", args=[org.id])).status_code == 403
    assert api_client.get(reverse("organizations:enterprise-dashboard", args=[foreign.id])).status_code == 403
    membership.status = "removed"
    membership.save(update_fields=["status"])
    assert api_client.get(dash).status_code == 403
    api_client.force_authenticate(manager)
    data = api_client.get(dash).json()["data"]
    assert [r["id"] for r in data["recent_imports"]] == [str(job.id)]
    for route, key in [("organization-recruiter-settings", "recent_audit_activity"), ("enterprise-audit-center", "events")]:
        response = api_client.get(reverse("organizations:" + route, args=[org.id]))
        assert response.json()["data"][key][0]["metadata"] == {"severity": "warning"}
    event.refresh_from_db()
    assert event.metadata["internal_remarks"] == "private synthetic note"


def test_enterprise_dashboard_returns_hierarchy_branding_policy(api_client, enterprise_org):
    api_client.force_authenticate(user=enterprise_org["admin"])
    Department.objects.create(organization=enterprise_org["organization"], name="Data")

    response = api_client.get(reverse("organizations:enterprise-dashboard", args=[enterprise_org["organization"].id]))

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["organization"]["id"] == str(enterprise_org["organization"].id)
    assert data["hierarchy"]["departments"] == 1
    assert "analytics" in data
    assert data["can_manage"] is True


def test_historical_import_public_contract_and_download(api_client, enterprise_org, tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    org = enterprise_org["organization"]
    marker = "private-operation-marker"
    job = BulkImportJob.objects.create(
        organization=org, import_type="departments", status="completed", success_count=1, error_count=2,
        source_filename=marker, failure_reason=marker, preview_rows=[{"private": marker}],
        partial_success_report=[{"private": marker, "created_count": 1}],
        error_report=[{"row": 2, "field": "name", "message": "name is required."},
                      {"row": 3, "field": marker, "message": marker}],
    )
    job.error_file.save("old.csv", ContentFile(marker.encode()))
    job.summary_file.save("old-summary.csv", ContentFile(marker.encode()))
    api_client.force_authenticate(enterprise_org["admin"])
    history = reverse("organizations:enterprise-import-jobs", args=[org.pk])
    response = api_client.get(history)
    assert response.status_code == 200 and marker.encode() not in response.content
    entry, = response.json()["data"]
    assert entry["outcome_message"].startswith("Some rows were imported")
    assert entry["partial_success_report"] == [{"created_count": 1, "success_count": 1, "error_count": 2}]
    assert entry["error_report"][0] == {"row": 2, "field": "name", "message": "Enter a value for name."}
    assert entry["error_report"][1]["field"] == "row"
    for key in ("error_file_url", "summary_file_url"):
        download = api_client.get(entry[key])
        assert download.status_code == 200 and marker.encode() not in download.content
        assert "no-store" in download["Cache-Control"]
    assert b"Enter a value for name." in api_client.get(entry["error_file_url"]).content
    job.refresh_from_db()
    assert job.failure_reason == marker
    BulkImportJob.objects.filter(pk=job.pk).update(validation_errors=job.error_report, error_report=[])
    historical = api_client.get(history)
    assert historical.json()["data"][0]["error_report"] == entry["error_report"]
    assert marker.encode() not in historical.content
    api_client.force_authenticate(enterprise_org["student"])
    for url in (history, entry["error_file_url"], entry["summary_file_url"]):
        denied = api_client.get(url)
        assert denied.status_code == 403 and set(denied.json()["errors"]) == {"detail"}


@pytest.mark.parametrize(("csv_text", "row", "correction"), [
    ('name\n"unfinished', 2, "quotation marks"),
    ("name,name\nFirst,Second", 1, "distinct"),
    ("name\nFirst,Second", 2, "number of values"),
    ("name", 2, "at least one row"),
])
def test_invalid_csv_never_imports_rows(api_client, enterprise_org, settings, tmp_path, csv_text, row, correction):
    settings.MEDIA_ROOT = tmp_path
    org = enterprise_org["organization"]
    api_client.force_authenticate(enterprise_org["admin"])
    response = api_client.post(reverse("organizations:enterprise-bulk-import", args=[org.pk]),
                               {"import_type": "departments", "csv_content": csv_text, "commit": True}, format="json")
    assert response.status_code == 201  # A validation-result job was created, not a department.
    entry = response.json()["data"]
    assert entry["status"] == "failed_validation" and entry["success_count"] == 0
    assert entry["error_report"][0]["row"] == row and correction in entry["error_report"][0]["message"]
    assert correction.encode() in api_client.get(entry["error_file_url"]).content
    assert not Department.objects.filter(organization=org).exists()


def test_export_download_auth_expiry_and_cache_headers(api_client, enterprise_org, settings, tmp_path):
    from uuid import uuid4
    settings.MEDIA_ROOT = tmp_path
    org = enterprise_org["organization"]
    job = DataExportJob.objects.create(organization=org, export_type="students", status="completed",
                                       metadata={"recipient_format": 1})
    job.file.save("fixture.csv", ContentFile(b"local-fixture-content"))
    route = lambda pk: reverse("organizations:enterprise-export-download", args=[org.pk, pk])

    def check(pk, status):
        response = api_client.get(route(pk))
        assert response.status_code == status
        for directive in ("private", "no-store"):
            assert directive in response["Cache-Control"]
        assert (b"local-fixture-content" in response.content) == (status == 200)
        if status != 200:
            assert b"trace_id" not in response.content and b"exception" not in response.content.lower()
        return response

    check(job.pk, 401)
    api_client.force_authenticate(enterprise_org["student"])
    check(job.pk, 403)
    api_client.force_authenticate(enterprise_org["admin"])
    assert "attachment;" in check(job.pk, 200)["Content-Disposition"]
    check(uuid4(), 404)
    job.expires_at = timezone.now() - timezone.timedelta(minutes=1)
    job.save(update_fields=["expires_at"])
    assert b"generate a new copy" in check(job.pk, 409).content


def test_legacy_export_must_be_regenerated(api_client, enterprise_org, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    org = enterprise_org["organization"]
    job = DataExportJob.objects.create(organization=org, export_type="students", file_format="csv",
        status="completed", last_error="protected-marker", metadata={"error": "protected-marker"})
    job.file.save("old.csv", ContentFile(b"protected-marker"))
    api_client.force_authenticate(enterprise_org["admin"])
    resp = api_client.get(reverse("organizations:enterprise-exports", args=[org.pk]))
    assert b"protected-marker" not in resp.content
    assert not resp.json()["data"][0]["file_url"]
    url = reverse("organizations:enterprise-export-download", args=[org.pk, job.pk])
    assert api_client.get(url).status_code == 409
    current = EnterpriseOrganizationService.queue_export(actor=enterprise_org["admin"], organization=org,
                                                          export_type="students", file_format="csv")
    EnterpriseOrganizationService.process_export(current)
    url = reverse("organizations:enterprise-export-download", args=[org.pk, current.pk])
    assert api_client.get(url).status_code == 200
    viewer = UserFactory()
    OrganizationMembership.objects.create(organization=org, user=viewer, role=OrganizationRole.REPORT_VIEWER)
    api_client.force_authenticate(viewer)
    assert api_client.get(url).status_code == 403


def test_failed_export_keeps_diagnostics_protected(api_client, enterprise_org, monkeypatch):
    org = enterprise_org["organization"]
    actor = enterprise_org["admin"]
    service = EnterpriseOrganizationService
    export = service.queue_export(actor=actor, organization=org, export_type="students", file_format="csv", correlation="private-trace")
    def unavailable(*args):
        raise OSError("private-storage-detail")
    monkeypatch.setattr(service, "export_rows", unavailable)
    service.process_export(export)
    export.refresh_from_db()
    assert export.status == "failed" and export.last_error == "OSError"
    report = service.queue_report(actor=actor, organization=org, report_type="organization_summary_report", correlation="private-trace")
    service.process_report(report)
    report.refresh_from_db()
    assert report.status == "failed"
    api_client.force_authenticate(actor)
    for name in ("enterprise-exports", "enterprise-reports", "enterprise-worker-jobs"):
        response = api_client.get(reverse("organizations:" + name, args=[org.pk]))
        assert response.status_code == 200
        for private in (b"private-storage-detail", b"private-trace", b"OSError", b"failure_reason", b"last_error"):
            assert private not in response.content


def test_partial_row_rollback_and_safe_feedback(api_client, enterprise_org, monkeypatch):
    org = enterprise_org["organization"]
    original = Department.objects.update_or_create
    def write(**kwargs):
        result = original(**kwargs)
        if kwargs["name"] == "Unavailable":
            raise IntegrityError("private-operation-marker")
        return result
    monkeypatch.setattr(Department.objects, "update_or_create", write)
    api_client.force_authenticate(enterprise_org["admin"])
    args = {"import_type":"departments","csv_content":"name\nReady\nUnavailable","commit":True}
    url = reverse("organizations:enterprise-bulk-import", args=[org.pk])
    response = api_client.post(url, args, format="json")
    assert response.status_code == 201 and b"private-operation-marker" not in response.content
    result = response.json()["data"]
    assert (result["success_count"], result["error_count"]) == (1, 1)
    assert result["error_report"][0]["row"] == 3
    assert result["outcome_message"].startswith("Some rows were imported")
    assert list(org.departments.values_list("name", flat=True)) == ["Ready"]
    assert api_client.post(url, args, format="json").json()["data"]["id"] == result["id"]


@pytest.mark.django_db(transaction=True)
def test_concurrent_commits_process_one_import(enterprise_org, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    barrier = Barrier(2)
    def submit():
        try:
            barrier.wait(timeout=10)
            return EnterpriseOrganizationService.bulk_import(actor=enterprise_org["admin"],
                organization=enterprise_org["organization"], csv_content="name\nDuplicate check", import_type="departments", commit=True).pk
        finally:
            connections.close_all()
    with ThreadPoolExecutor(max_workers=2) as workers:
        jobs = [workers.submit(submit) for _ in range(2)]
        assert jobs[0].result(timeout=15) == jobs[1].result(timeout=15)
    assert enterprise_org["organization"].bulk_imports.count() == 1


def test_enterprise_dashboard_denies_non_admin_member(api_client, enterprise_org):
    api_client.force_authenticate(user=enterprise_org["student"])

    response = api_client.get(reverse("organizations:enterprise-dashboard", args=[enterprise_org["organization"].id]))

    assert response.status_code == 403


def test_report_viewer_can_view_dashboard_but_cannot_update_branding(api_client, enterprise_org):
    viewer = UserFactory(role="student")
    OrganizationMembership.objects.create(
        organization=enterprise_org["organization"],
        user=viewer,
        role=OrganizationRole.REPORT_VIEWER,
    )
    api_client.force_authenticate(user=viewer)

    dashboard = api_client.get(reverse("organizations:enterprise-dashboard", args=[enterprise_org["organization"].id]))
    update = api_client.patch(
        reverse("organizations:enterprise-branding", args=[enterprise_org["organization"].id]),
        {"primary_color": "#111111"},
        format="json",
    )

    assert dashboard.status_code == 200
    assert update.status_code == 403


def test_enterprise_branding_update_requires_org_admin(api_client, enterprise_org):
    url = reverse("organizations:enterprise-branding", args=[enterprise_org["organization"].id])
    api_client.force_authenticate(user=enterprise_org["student"])

    denied = api_client.patch(url, {"primary_color": "#2255aa"}, format="json")

    assert denied.status_code == 403

    api_client.force_authenticate(user=enterprise_org["admin"])
    allowed = api_client.patch(
        url,
        {"primary_color": "#2255aa", "support_email": "support@example.com"},
        format="json",
    )

    assert allowed.status_code == 200
    profile = OrganizationProfile.objects.get(organization=enterprise_org["organization"])
    assert profile.primary_color == "#2255aa"
    assert AuditLog.objects.filter(action="organization_profile_updated", organization_id=enterprise_org["organization"].id).exists()


def test_enterprise_policy_update_is_scoped(api_client, enterprise_org):
    api_client.force_authenticate(user=enterprise_org["admin"])

    response = api_client.patch(
        reverse("organizations:enterprise-policies", args=[enterprise_org["organization"].id]),
        {"mfa_required": True, "allowed_email_domains": ["example.com"]},
        format="json",
    )

    assert response.status_code == 200
    policy = OrganizationPolicy.objects.get(organization=enterprise_org["organization"])
    assert policy.mfa_required is True
    assert policy.allowed_email_domains == ["example.com"]


def test_department_crud_and_member_assignment_are_tenant_scoped(api_client, enterprise_org):
    api_client.force_authenticate(user=enterprise_org["admin"])

    created = api_client.post(
        reverse("organizations:enterprise-departments", args=[enterprise_org["organization"].id]),
        {"name": "Career Services", "description": "Placement operations"},
        format="json",
    )

    assert created.status_code == 201
    department_id = created.json()["data"]["id"]

    assigned = api_client.post(
        reverse("organizations:enterprise-department-members", args=[enterprise_org["organization"].id, department_id]),
        {"membership_id": str(enterprise_org["student_membership"].id), "role": "member"},
        format="json",
    )

    assert assigned.status_code == 200
    assert DepartmentMember.objects.filter(department_id=department_id, membership=enterprise_org["student_membership"]).exists()

    other_org = Organization.objects.create(name="Other Org", organization_type=OrganizationType.COMPANY)
    other_member = OrganizationMembership.objects.create(
        organization=other_org,
        user=enterprise_org["outsider"],
        role=OrganizationRole.STUDENT,
    )
    denied = api_client.post(
        reverse("organizations:enterprise-department-members", args=[enterprise_org["organization"].id, department_id]),
        {"membership_id": str(other_member.id), "role": "member"},
        format="json",
    )

    assert denied.status_code == 404


def test_scoped_managers_can_manage_only_assigned_hierarchy_records(api_client, enterprise_org):
    dept_manager_user = UserFactory(role="student")
    team_manager_user = UserFactory(role="student")
    cohort_manager_user = UserFactory(role="student")
    dept_membership = OrganizationMembership.objects.create(
        organization=enterprise_org["organization"],
        user=dept_manager_user,
        role=OrganizationRole.DEPARTMENT_MANAGER,
    )
    team_membership = OrganizationMembership.objects.create(
        organization=enterprise_org["organization"],
        user=team_manager_user,
        role=OrganizationRole.TEAM_MANAGER,
    )
    cohort_membership = OrganizationMembership.objects.create(
        organization=enterprise_org["organization"],
        user=cohort_manager_user,
        role=OrganizationRole.COHORT_MANAGER,
    )
    department = Department.objects.create(organization=enterprise_org["organization"], name="Managed Department")
    other_department = Department.objects.create(organization=enterprise_org["organization"], name="Other Department")
    team = OrganizationTeam.objects.create(organization=enterprise_org["organization"], name="Managed Team")
    cohort = Cohort.objects.create(organization=enterprise_org["organization"], name="Managed Cohort")
    DepartmentMember.objects.create(department=department, membership=dept_membership, role="manager")
    TeamMember.objects.create(team=team, membership=team_membership, role="manager")
    CohortMember.objects.create(cohort=cohort, membership=cohort_membership, role="manager")

    api_client.force_authenticate(user=dept_manager_user)
    allowed = api_client.patch(
        reverse("organizations:enterprise-department-detail", args=[enterprise_org["organization"].id, department.id]),
        {"description": "Updated by scoped manager"},
        format="json",
    )
    denied = api_client.patch(
        reverse("organizations:enterprise-department-detail", args=[enterprise_org["organization"].id, other_department.id]),
        {"description": "Denied"},
        format="json",
    )

    assert allowed.status_code == 200
    assert denied.status_code == 403
    assert PermissionService.can_manage_team(team_manager_user, team)
    assert PermissionService.can_manage_cohort(cohort_manager_user, cohort)


def test_team_and_cohort_endpoints(api_client, enterprise_org):
    api_client.force_authenticate(user=enterprise_org["admin"])

    team = api_client.post(
        reverse("organizations:enterprise-teams", args=[enterprise_org["organization"].id]),
        {"name": "Recruiting Ops", "team_type": "recruiting", "manager": str(enterprise_org["admin_membership"].id)},
        format="json",
    )
    cohort = api_client.post(
        reverse("organizations:enterprise-cohorts", args=[enterprise_org["organization"].id]),
        {"name": "Data Analyst 2026", "program": "Data Analytics", "graduation_year": 2026},
        format="json",
    )

    assert team.status_code == 201
    assert cohort.status_code == 201

    team_member = api_client.post(
        reverse("organizations:enterprise-team-members", args=[enterprise_org["organization"].id, team.json()["data"]["id"]]),
        {"membership_id": str(enterprise_org["student_membership"].id), "role": "member"},
        format="json",
    )
    cohort_member = api_client.post(
        reverse("organizations:enterprise-cohort-members", args=[enterprise_org["organization"].id, cohort.json()["data"]["id"]]),
        {"membership_id": str(enterprise_org["student_membership"].id), "role": "member"},
        format="json",
    )

    assert team_member.status_code == 200
    assert cohort_member.status_code == 200
    assert OrganizationTeam.objects.filter(name="Recruiting Ops").exists()
    assert Cohort.objects.filter(name="Data Analyst 2026").exists()


def test_bulk_import_preview_commit_and_export(api_client, enterprise_org):
    api_client.force_authenticate(user=enterprise_org["admin"])
    csv_content = "email,full_name\nbulk@example.com,Bulk Learner\n"

    preview = api_client.post(
        reverse("organizations:enterprise-bulk-import", args=[enterprise_org["organization"].id]),
        {"import_type": "students", "csv_content": csv_content, "source_filename": "students.csv", "commit": False},
        format="json",
    )

    assert preview.status_code == 201
    assert preview.json()["data"]["status"] == "previewed"
    assert not OrganizationMembership.objects.filter(user__email="bulk@example.com").exists()

    committed = api_client.post(
        reverse("organizations:enterprise-bulk-import", args=[enterprise_org["organization"].id]),
        {"import_type": "students", "csv_content": csv_content, "source_filename": "students.csv", "commit": True},
        format="json",
    )

    assert committed.status_code == 201
    assert BulkImportJob.objects.filter(status="completed", success_count=1).exists()
    assert OrganizationMembership.objects.filter(
        organization=enterprise_org["organization"],
        user__email="bulk@example.com",
        role=OrganizationRole.STUDENT,
    ).exists()

    export = api_client.post(
        reverse("organizations:enterprise-exports", args=[enterprise_org["organization"].id]),
        {"export_type": "students", "file_format": "csv"},
        format="json",
    )

    assert export.status_code == 202
    export_id = export.json()["data"]["id"]
    call_command("process_data_exports", limit=10)
    export_job = DataExportJob.objects.get(id=export_id)
    assert export_job.status == DataExportJob.Status.COMPLETED
    assert export_job.file
    assert "bulk@example.com" in export_job.file.open("rb").read().decode("utf-8")


def test_branding_upload_validation(api_client, enterprise_org):
    api_client.force_authenticate(user=enterprise_org["admin"])
    image = SimpleUploadedFile(
        "logo.png",
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82",
        content_type="image/png",
    )

    response = api_client.post(
        reverse("organizations:enterprise-branding-upload", args=[enterprise_org["organization"].id]),
        {"asset_type": "logo", "file": image},
        format="multipart",
    )

    assert response.status_code == 200
    assert OrganizationProfile.objects.get(organization=enterprise_org["organization"]).logo


def test_export_manager_can_export_but_not_change_policies(api_client, enterprise_org):
    export_user = UserFactory(role="student")
    OrganizationMembership.objects.create(
        organization=enterprise_org["organization"],
        user=export_user,
        role=OrganizationRole.EXPORT_MANAGER,
    )
    api_client.force_authenticate(user=export_user)

    export = api_client.post(
        reverse("organizations:enterprise-exports", args=[enterprise_org["organization"].id]),
        {"export_type": "students", "file_format": "xlsx"},
        format="json",
    )
    policy = api_client.patch(
        reverse("organizations:enterprise-policies", args=[enterprise_org["organization"].id]),
        {"mfa_required": True},
        format="json",
    )

    assert export.status_code == 202
    assert policy.status_code == 403
    call_command("process_data_exports", limit=10)
    export_job = DataExportJob.objects.get(id=export.json()["data"]["id"])
    assert export_job.file_name.endswith(".xlsx")
    assert export_job.content_type == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def test_audit_log_export_requires_export_manager_or_platform_admin(api_client, enterprise_org):
    report_user = UserFactory(role="student")
    OrganizationMembership.objects.create(
        organization=enterprise_org["organization"],
        user=report_user,
        role=OrganizationRole.REPORT_VIEWER,
    )
    api_client.force_authenticate(user=report_user)

    response = api_client.post(
        reverse("organizations:enterprise-exports", args=[enterprise_org["organization"].id]),
        {"export_type": "audit_logs", "file_format": "csv"},
        format="json",
    )

    assert response.status_code == 403


def test_bulk_import_template_endpoint(api_client, enterprise_org):
    api_client.force_authenticate(user=enterprise_org["admin"])

    response = api_client.get(
        reverse("organizations:enterprise-import-template", args=[enterprise_org["organization"].id]),
        {"import_type": "cohorts"},
    )

    assert response.status_code == 200
    assert response.json()["data"]["required_columns"] == ["name"]


def test_enterprise_role_management_endpoint(api_client, enterprise_org):
    api_client.force_authenticate(user=enterprise_org["admin"])

    response = api_client.post(
        reverse("organizations:enterprise-roles", args=[enterprise_org["organization"].id]),
        {"membership_id": str(enterprise_org["student_membership"].id), "role": OrganizationRole.REPORT_VIEWER},
        format="json",
    )

    assert response.status_code == 200
    enterprise_org["student_membership"].refresh_from_db()
    assert enterprise_org["student_membership"].role == OrganizationRole.REPORT_VIEWER


def test_enterprise_audit_center_filters_events(api_client, enterprise_org):
    api_client.force_authenticate(user=enterprise_org["admin"])
    AuditLog.objects.create(
        actor=enterprise_org["admin"],
        action="organization_test_event",
        target_type="Organization",
        target_id=str(enterprise_org["organization"].id),
        organization_id=enterprise_org["organization"].id,
    )

    response = api_client.get(
        reverse("organizations:enterprise-audit-center", args=[enterprise_org["organization"].id]),
        {"action": "test_event"},
    )

    assert response.status_code == 200
    assert response.json()["data"]["total"] == 1


def test_enterprise_report_generation(api_client, enterprise_org):
    api_client.force_authenticate(user=enterprise_org["admin"])

    response = api_client.post(
        reverse("organizations:enterprise-reports", args=[enterprise_org["organization"].id]),
        {"report_type": EnterpriseReportJob.ReportType.ORGANIZATION_SUMMARY},
        format="json",
    )

    assert response.status_code == 202
    report = EnterpriseReportJob.objects.get(id=response.json()["data"]["id"])
    assert report.status == EnterpriseReportJob.Status.COMPLETED
    assert report.export_job is not None


def test_export_retention_marks_expired(api_client, enterprise_org):
    export_job = DataExportJob.objects.create(
        organization=enterprise_org["organization"],
        export_type="students",
        file_format="csv",
        status=DataExportJob.Status.COMPLETED,
        expires_at=timezone.now() - timezone.timedelta(days=1),
        created_by=enterprise_org["admin"],
    )

    expired = EnterpriseOrganizationService.expire_exports(organization=enterprise_org["organization"])

    export_job.refresh_from_db()
    assert expired == 1
    assert export_job.status == DataExportJob.Status.EXPIRED


def test_organization_lifecycle_suspend_and_reactivate(api_client, enterprise_org):
    api_client.force_authenticate(user=enterprise_org["admin"])

    suspend = api_client.post(
        reverse("organizations:enterprise-lifecycle", args=[enterprise_org["organization"].id]),
        {"action": "suspend"},
        format="json",
    )
    reactivate = api_client.post(
        reverse("organizations:enterprise-lifecycle", args=[enterprise_org["organization"].id]),
        {"action": "reactivate"},
        format="json",
    )

    assert suspend.status_code == 200
    assert reactivate.status_code == 200
    enterprise_org["organization"].refresh_from_db()
    assert enterprise_org["organization"].status == "active"


@pytest.mark.parametrize("report_type", [
    "enrollment_report",
    "placement_report",
    "hiring_report",
    "recruiter_activity_report",
    "certificate_completion_report",
    "course_completion_report",
    "department_summary_report",
    "cohort_summary_report",
    "organization_summary_report",
    "engagement_summary_report",
    "export_summary_report",
])
def test_enterprise_report_types_generate_real_export_rows(api_client, enterprise_org, report_type):
    course = Course.objects.create(instructor=enterprise_org["admin"], title=f"Course {report_type}", status="published")
    Enrollment.objects.create(user=enterprise_org["student"], course=course)
    DataExportJob.objects.create(organization=enterprise_org["organization"], export_type="students", file_format="csv")
    api_client.force_authenticate(user=enterprise_org["admin"])

    response = api_client.post(
        reverse("organizations:enterprise-reports", args=[enterprise_org["organization"].id]),
        {"report_type": report_type, "file_format": "csv"},
        format="json",
    )

    assert response.status_code == 202
    report = EnterpriseReportJob.objects.get(id=response.json()["data"]["id"])
    assert report.status == EnterpriseReportJob.Status.COMPLETED
    assert report.export_job.row_count >= 0
    assert report.export_job.file_name.endswith(".csv")


def test_import_materializes_skills_courses_assignments_and_files(api_client, enterprise_org):
    instructor = UserFactory(email="teacher@example.com")
    OrganizationMembership.objects.create(organization=enterprise_org["organization"], user=instructor, role=OrganizationRole.INSTRUCTOR)
    api_client.force_authenticate(user=enterprise_org["admin"])

    skill_response = api_client.post(
        reverse("organizations:enterprise-bulk-import", args=[enterprise_org["organization"].id]),
        {"import_type": "skills", "csv_content": "email,skill\nlearner@example.com,Django\n", "commit": True},
        format="json",
    )
    course_response = api_client.post(
        reverse("organizations:enterprise-bulk-import", args=[enterprise_org["organization"].id]),
        {"import_type": "courses", "csv_content": "title,instructor_email\nEnterprise Django,teacher@example.com\n", "commit": True},
        format="json",
    )
    course = Course.objects.get(title="Enterprise Django")
    assignment_response = api_client.post(
        reverse("organizations:enterprise-bulk-import", args=[enterprise_org["organization"].id]),
        {"import_type": "course_assignments", "csv_content": f"email,course_id\nlearner@example.com,{course.id}\n", "commit": True},
        format="json",
    )

    assert skill_response.status_code == 201
    assert course_response.status_code == 201
    assert assignment_response.status_code == 201
    assert PortfolioSkill.objects.filter(portfolio__user=enterprise_org["student"], name="Django").exists()
    assert Enrollment.objects.filter(user=enterprise_org["student"], course=course).exists()
    job = BulkImportJob.objects.get(id=assignment_response.json()["data"]["id"])
    assert job.summary_file
    assert job.error_file


def test_import_error_file_download_is_tenant_scoped(api_client, enterprise_org):
    job = BulkImportJob.objects.create(
        organization=enterprise_org["organization"],
        import_type="students",
        status=BulkImportJob.Status.FAILED_VALIDATION,
        created_by=enterprise_org["admin"],
    )
    job.error_file.save("errors.csv", ContentFile(b"row,field,message\n1,email,Missing\n"), save=True)
    other_admin = UserFactory(role="company_admin")
    other_org = Organization.objects.create(name="Other Enterprise", organization_type=OrganizationType.ENTERPRISE)
    OrganizationMembership.objects.create(organization=other_org, user=other_admin, role=OrganizationRole.COMPANY_ADMIN)

    api_client.force_authenticate(user=other_admin)
    response = api_client.get(reverse("organizations:enterprise-import-file-download", args=[other_org.id, job.id, "errors"]))

    assert response.status_code == 404


def test_tenant_isolation_denies_cross_org_reports_and_exports(api_client, enterprise_org):
    other_admin = UserFactory(role="company_admin")
    other_org = Organization.objects.create(name="Tenant B", organization_type=OrganizationType.ENTERPRISE)
    OrganizationMembership.objects.create(organization=other_org, user=other_admin, role=OrganizationRole.COMPANY_ADMIN)
    export = DataExportJob.objects.create(
        organization=enterprise_org["organization"],
        export_type="students",
        file_format="csv",
        status=DataExportJob.Status.COMPLETED,
        created_by=enterprise_org["admin"],
    )
    export.file.save("students.csv", ContentFile(b"email\nlearner@example.com\n"), save=True)
    api_client.force_authenticate(user=other_admin)

    reports = api_client.get(reverse("organizations:enterprise-reports", args=[enterprise_org["organization"].id]))
    download = api_client.get(reverse("organizations:enterprise-export-download", args=[other_org.id, export.id]))

    assert reports.status_code == 403
    assert download.status_code == 404


def test_audit_center_filters_severity_prefix_and_target(api_client, enterprise_org):
    api_client.force_authenticate(user=enterprise_org["admin"])
    AuditLog.objects.create(
        actor=enterprise_org["admin"],
        action="organization_export_deleted",
        target_type="DataExportJob",
        target_id="abc",
        organization_id=enterprise_org["organization"].id,
        metadata={"severity": "critical"},
    )
    AuditLog.objects.create(
        actor=enterprise_org["admin"],
        action="organization_member_added",
        target_type="OrganizationMembership",
        target_id="def",
        organization_id=enterprise_org["organization"].id,
        metadata={"severity": "info"},
    )

    response = api_client.get(
        reverse("organizations:enterprise-audit-center", args=[enterprise_org["organization"].id]),
        {"action_prefix": "organization_export", "severity": "critical", "target_type": "DataExportJob", "target_id": "abc"},
    )

    assert response.status_code == 200
    assert response.json()["data"]["total"] == 1


def test_worker_status_and_stuck_job_detection(api_client, enterprise_org):
    report = EnterpriseReportJob.objects.create(
        organization=enterprise_org["organization"],
        report_type="organization_summary_report",
        status=EnterpriseReportJob.Status.PROCESSING,
        created_by=enterprise_org["admin"],
    )
    EnterpriseReportJob.objects.filter(id=report.id).update(updated_at=timezone.now() - timezone.timedelta(hours=2))
    api_client.force_authenticate(user=enterprise_org["admin"])

    response = api_client.get(reverse("organizations:enterprise-worker-jobs", args=[enterprise_org["organization"].id]))

    assert response.status_code == 200
    assert response.json()["data"]["stuck_counts"]["reports"] == 1
    assert EnterpriseWorkerStatus.objects.filter(organization=enterprise_org["organization"]).exists()


def test_retention_cleanup_respects_legal_hold(enterprise_org):
    held = DataExportJob.objects.create(
        organization=enterprise_org["organization"],
        export_type="students",
        file_format="csv",
        status=DataExportJob.Status.COMPLETED,
        expires_at=timezone.now() - timezone.timedelta(days=1),
        legal_hold=True,
        created_by=enterprise_org["admin"],
    )
    expired = EnterpriseOrganizationService.expire_exports(organization=enterprise_org["organization"], delete_files=True)

    held.refresh_from_db()
    assert expired == 0
    assert held.status == DataExportJob.Status.COMPLETED
