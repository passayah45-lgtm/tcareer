from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from django.contrib import admin
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.db import DatabaseError, connections, transaction
from django.urls import reverse

from apps.audit.models import AuditLog
from apps.organizations.models import BulkImportJob, DataExportJob, Organization, OrganizationMembership
from apps.organizations.services import EnterpriseOrganizationService as Enterprise, OrganizationService
from apps.organizations.tasks import process_bulk_import, process_data_export, process_enterprise_report
from apps.users.models import User
from apps.users.staff_models import StaffDepartment, StaffAppointment
from apps.users.tests.factories import AdminFactory, OAuthAccountFactory, UserFactory
from common.audit import AuditService, AuditUnavailable
from common.exceptions import PermissionError
from .test_enterprise_platform import enterprise_org


pytestmark = pytest.mark.django_db
REASON = "Documented security review"


def transition(actor, org, operation):
    return Enterprise.lifecycle_transition(actor=actor, organization=org, action=operation,
                                           metadata={"reason": REASON})


def export(actor, org, key=None):
    return Enterprise.queue_export(actor=actor, organization=org, export_type="students",
                                   file_format="csv", request_key=key)


def test_hold_survives_tenant_actions_and_preserves_pause(enterprise_org, api_client):
    org, manager = enterprise_org["organization"], enterprise_org["admin"]
    platform = UserFactory(role="platform_admin")
    assert transition(manager, org, "suspend").suspension_origin == "voluntary"
    api_client.force_authenticate(platform)
    url = reverse("platform-operation-action", args=["organizations", org.pk, "suspend"])
    for _ in range(2):
        assert api_client.post(url, {"reason": REASON}, format="json").status_code == 200
    org.refresh_from_db()
    assert org.suspension_origin == "platform_paused"
    assert AuditLog.objects.filter(action="organization_suspend", target_id=str(org.pk)).count() == 2
    api_client.force_authenticate(manager)
    for action in ("suspend", "reactivate", "archive", "soft_delete"):
        response = api_client.post(reverse("organizations:enterprise-lifecycle", args=[org.pk]),
                                   {"action": action, "metadata": {"source": "platform_operations"}}, format="json")
        assert response.status_code == 403
    with pytest.raises(PermissionError):
        export(manager, org)
    assert transition(platform, org, "reactivate").suspension_origin == "voluntary"
    assert transition(manager, org, "reactivate").status == "active"
    assert org.memberships.filter(status="active").count() == 2


def test_legacy_suspension_not_classified_by_client_metadata(enterprise_org):
    org = enterprise_org["organization"]
    org.status = "suspended"
    org.lifecycle_metadata = {"source": "voluntary"}
    org.save()
    with pytest.raises(PermissionError):
        transition(enterprise_org["admin"], org, "reactivate")
    assert transition(AdminFactory(), org, "reactivate").status == "active"


@pytest.mark.parametrize("protected", ["superuser", "staff", "appointment", "admin"])
def test_alternate_account_action_denied(protected, api_client):
    actor = UserFactory(role="platform_admin")
    target = UserFactory(is_superuser=protected == "superuser", is_staff=protected == "staff",
                         role="admin" if protected == "admin" else "student")
    if protected == "appointment":
        dept, _ = StaffDepartment.objects.get_or_create(code="academic", defaults={"name":"Academic"})
        StaffAppointment.objects.create(holder=target, department=dept, role="academic_author", state="suspended")
    api_client.force_authenticate(actor)
    url = reverse("platform-operation-action", args=["users", target.pk, "deactivate"])
    assert api_client.post(url, {"reason": REASON}).status_code == 403
    target.refresh_from_db()
    assert target.is_active and not AuditLog.objects.filter(action="platform_user_deactivate").exists()


def test_model_admin_cannot_promote_or_replace_root(rf):
    actor, root = UserFactory(is_staff=True), AdminFactory()
    req = rf.post("/admin/")
    req.user = actor
    assert not admin.site._registry[Group].has_change_permission(req)
    users = admin.site._registry[User]
    actor.is_superuser = True
    with pytest.raises(PermissionDenied):
        users.save_model(req, actor, None, True)
    actor.refresh_from_db()
    assert not actor.is_superuser
    with pytest.raises(PermissionDenied):
        users.delete_model(req, root)


def test_configuration_change_needs_audit(rf):
    from apps.geo.models import Language
    language = Language.objects.create(code="zz-g2", name_en="QA", name_local="QA")
    req = rf.post("/admin/")
    req.user = AdminFactory()
    handler = admin.site._registry[Language]
    language.is_active = False
    with patch.object(AuditService, "record", return_value=None), pytest.raises(AuditUnavailable):
        handler.save_model(req, language, SimpleNamespace(changed_data=["is_active"]), True)
    language.refresh_from_db()
    assert language.is_active


def test_admin_link_requires_authority_and_mandatory_event(rf):
    link = OAuthAccountFactory()
    handler = admin.site._registry[type(link)]
    req = rf.post("/admin/")
    req.user = UserFactory(is_staff=True)
    with pytest.raises(PermissionDenied):
        handler.delete_model(req, link)
    req.user = AdminFactory()
    with patch.object(AuditService, "record", return_value=None), pytest.raises(AuditUnavailable):
        handler.delete_model(req, link)
    link.refresh_from_db()
    handler.delete_model(req, link)
    event = AuditLog.objects.get(action="admin.link_remove")
    assert event.metadata["previous"] == str(link.user_id)
    assert link.provider_uid not in str(event.metadata)


def test_department_update_is_scoped_and_rolls_back_with_audit(enterprise_org, api_client):
    org = enterprise_org["organization"]
    department = org.departments.create(name="Original")
    url = reverse("organizations:enterprise-department-detail", args=[org.pk, department.pk])
    api_client.force_authenticate(enterprise_org["outsider"])
    assert api_client.patch(url, {"name": "Foreign"}).status_code == 403
    api_client.force_authenticate(enterprise_org["admin"])
    api_client.raise_request_exception = False
    with patch.object(AuditService, "record", return_value=None):
        assert api_client.patch(url, {"name": "Failed"}).status_code == 500
    department.refresh_from_db()
    assert department.name == "Original"
    assert api_client.patch(url, {"name": "Current"}).status_code == 200
    assert AuditLog.objects.filter(action="organization_department_updated",
                                   target_id=str(department.pk), organization_id=org.pk).count() == 1


@pytest.mark.parametrize("withdraw", ["account", "role", "hold"])
def test_worker_rechecks_current_authority_and_retries(enterprise_org, withdraw):
    org, actor = enterprise_org["organization"], enterprise_org["admin"]
    job = export(actor, org)
    job.status = "failed"
    job.save()
    report = Enterprise.queue_report(actor=actor, organization=org, report_type="organization_summary_report")
    upload = BulkImportJob.objects.create(organization=org, created_by=actor, status="queued",
                                         import_type="departments", source_content="name\nResearch")
    if withdraw == "role":
        OrganizationMembership.objects.filter(user=actor).update(status="suspended")
    elif withdraw == "account":
        User.objects.filter(pk=actor.pk).update(is_active=False)
    else:
        transition(AdminFactory(), org, "suspend")
    for task, item in [(process_data_export, job), (process_enterprise_report, report), (process_bulk_import, upload)]:
        task.run(str(item.pk))
        task.run(str(item.pk))
        item.refresh_from_db()
        assert item.status == "cancelled"
        assert AuditLog.objects.filter(target_id=str(item.pk), action="organization_job_rejected").count() == 1
    assert not job.file and not report.export_job_id and not org.departments.exists()
    assert DataExportJob.objects.count() == 1


def test_admin_jobs_never_render_direct_file_controls(rf):
    req = rf.get("/admin/")
    req.user = AdminFactory()
    for model in (DataExportJob, BulkImportJob):
        fields = admin.site._registry[model].get_fields(req)
        assert "status" in fields
        assert not set(fields).intersection({"file", "summary_file", "error_file", "source_content", "preview_rows"})


def test_no_download_after_revocation(enterprise_org, settings, tmp_path, api_client):
    settings.MEDIA_ROOT = tmp_path
    org, actor = enterprise_org["organization"], enterprise_org["admin"]
    job = Enterprise.process_export(export(actor, org))
    assert job.status == "completed"
    url = reverse("organizations:enterprise-export-download", args=[org.pk, job.pk])
    api_client.force_authenticate(actor)
    assert api_client.get(url).status_code == 200
    OrganizationMembership.objects.filter(user=actor).update(status="removed")
    assert api_client.get(url).status_code == 403
    job.refresh_from_db()
    assert job.download_count == 1


def test_audit_is_mandatory_and_immutable(enterprise_org, caplog):
    org, actor = enterprise_org["organization"], enterprise_org["admin"]
    with patch.object(AuditService, "record", return_value=None):
        with pytest.raises(AuditUnavailable):
            transition(actor, org, "suspend")
        with pytest.raises(AuditUnavailable):
            export(actor, org)
        with pytest.raises(AuditUnavailable):
            OrganizationService.change_member_role(actor=actor, membership=enterprise_org["student_membership"],
                                                   role="mentor")
    org.refresh_from_db()
    assert org.status == "active" and not DataExportJob.objects.exists()
    assert org.memberships.filter(role="student").exists()
    assert "audit_failed" in caplog.text
    transition(actor, org, "suspend")
    row = AuditLog.objects.get(action="organization_suspend")
    assert row.metadata["previous"]["status"] == "active"
    assert row.metadata["result"]["origin"] == "voluntary"
    assert row.metadata["correlation"] and row.metadata["authority"] and row.metadata["outcome"] == "success"
    with pytest.raises(DatabaseError), transaction.atomic():
        AuditLog.objects.filter(pk=row.pk).update(metadata={})
    with pytest.raises(DatabaseError), transaction.atomic():
        AuditLog.objects.filter(pk=row.pk).delete()


def test_self_promotion_via_member_invitation_is_denied(enterprise_org):
    actor, org = enterprise_org["admin"], enterprise_org["organization"]
    with pytest.raises(PermissionError):
        OrganizationService.change_member_role(actor=actor, membership=enterprise_org["admin_membership"], role="super_admin")
    _, token = OrganizationService.invite_member(actor=actor, organization=org, role="export_manager", email=actor.email)
    with pytest.raises(PermissionError):
        OrganizationService.accept_invitation(actor=actor, token=token)


@pytest.mark.django_db(transaction=True)
def test_concurrent_hold_and_submission_replays(enterprise_org):
    org, manager = enterprise_org["organization"], enterprise_org["admin"]
    platform = UserFactory(role="admin")
    barrier = Barrier(2)

    def run(fn):
        try:
            barrier.wait(timeout=10)
            return fn().pk
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        for fn in (lambda: export(manager, org, "same"), lambda: transition(platform, org, "suspend")):
            results = [pool.submit(run, fn) for _ in range(2)]
            assert results[0].result(timeout=20) == results[1].result(timeout=20)
    assert DataExportJob.objects.count() == 1
    assert AuditLog.objects.filter(action="organization_suspend").count() == 1


def test_account_status_replay_and_audit_failure(api_client):
    actor, target = UserFactory(role="admin"), UserFactory()
    api_client.force_authenticate(actor)
    url = reverse("platform-operation-action", args=["users", target.pk, "deactivate"])
    api_client.raise_request_exception = False
    with patch.object(AuditService, "record", return_value=None):
        assert api_client.post(url, {"reason": REASON}).status_code == 500
    target.refresh_from_db()
    assert target.is_active
    for _ in range(2):
        assert api_client.post(url, {"reason": REASON}).status_code == 200
    assert AuditLog.objects.filter(target_id=str(target.pk), action="platform_user_deactivate").count() == 1


def test_export_completion_fails_closed_before_storage(enterprise_org, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    job = export(enterprise_org["admin"], enterprise_org["organization"])
    original = AuditService.record
    def audit(**kwargs):
        return None if kwargs["action"] == "organization_export_completed" else original(**kwargs)
    with patch.object(AuditService, "record", side_effect=audit), pytest.raises(AuditUnavailable):
        Enterprise.process_export(job)
    job.refresh_from_db()
    assert job.status == "queued" and not job.file and not list(tmp_path.rglob("*.csv"))


def test_import_download_and_invitation_require_current_authority(enterprise_org, api_client, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    actor, org = enterprise_org["admin"], enterprise_org["organization"]
    recipient = UserFactory()
    _, token = OrganizationService.invite_member(actor=actor, organization=org, email=recipient.email, role="student")
    job = Enterprise.bulk_import(actor=actor, organization=org, import_type="departments",
                                 csv_content="name\nExample", commit=True)
    url = reverse("organizations:enterprise-import-file-download", args=[org.pk, job.pk, "summary"])
    api_client.force_authenticate(actor)
    assert api_client.get(url).status_code == 200
    org.memberships.filter(user=actor).update(status="suspended")
    assert api_client.get(url).status_code == 403
    with pytest.raises(PermissionError):
        OrganizationService.accept_invitation(actor=recipient, token=token)
    assert not org.memberships.filter(user=recipient).exists()


def test_stale_background_inputs_do_not_reach_provider():
    from apps.courses.services import LessonService
    from tasks.email import send_password_reset_email, send_verification_email
    from tasks.video import trigger_transcoding
    from apps.courses.tests.factories import LessonFactory
    from apps.courses.models import VideoLesson, TranscodingStatus
    actor = UserFactory(role="instructor")
    lesson = LessonFactory(course__instructor=actor)
    video, _ = VideoLesson.objects.update_or_create(lesson=lesson, defaults={
        "original_s3_key":"current", "transcoding_status":TranscodingStatus.PROCESSING})
    submit = Mock(return_value="local-transcode")
    provider = {"services.aws.mediaconvert": SimpleNamespace(submit_transcoding_job=submit)}
    with patch("tasks.email.send_html_email") as mail, patch.dict("sys.modules", provider):
        for invalid_actor in (None, UserFactory(role="instructor")):
            with pytest.raises(PermissionError):
                LessonService.confirm_upload(lesson, "current", actor=invalid_actor)
        send_password_reset_email.run(str(actor.pk), "invalid")
        send_verification_email.run(str(actor.pk), "invalid")
        trigger_transcoding.run("old", str(lesson.pk), str(video.pk), str(actor.pk))
        actor.is_active = False
        actor.save()
        trigger_transcoding.run("current", str(lesson.pk), str(video.pk), str(actor.pk))
        mail.assert_not_called()
        submit.assert_not_called()
        actor.is_active = True
        actor.save()
        for _ in range(2):
            trigger_transcoding.run("current", str(lesson.pk), str(video.pk), str(actor.pk))
        submit.assert_called_once_with(s3_key="current", lesson_id=str(lesson.pk), video_lesson_id=str(video.pk))
        VideoLesson.objects.filter(pk=video.pk).update(transcoding_status=TranscodingStatus.COMPLETE)
        assert LessonService.confirm_upload(lesson, "current", actor=actor).transcoding_status == TranscodingStatus.COMPLETE
