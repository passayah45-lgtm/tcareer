"""Core-only release: opt in explicitly; never synthesize a storage success."""
from unittest.mock import patch

import pytest
from django.test import override_settings
from django.urls import reverse
from rest_framework.exceptions import PermissionDenied

from apps.assessments.models import QuizAttempt
from apps.careers.services import ResumeService
from apps.certificates.services import CertificateService
from apps.courses.models import ResourceLibraryItem
from apps.courses.serializers import ResourceLibraryItemSerializer, VideoLessonSerializer
from apps.courses.tests.factories import EnrollmentFactory, LessonFactory, LessonProgressFactory, VideoLessonFactory
from apps.courses.tests.test_excel_certificate_safety import add_questions
from apps.trust.management.commands.validate_production_providers import Command
from apps.users.tests.factories import UserFactory
from apps.verification.services import upload_verification_document
from common import storage
from tasks.video import trigger_transcoding


@override_settings(SETTINGS_MODULE="config.settings.production", DEPLOY_ENVIRONMENT="production",
                   DEBUG=False, AWS_ACCESS_KEY_ID="", AWS_SECRET_ACCESS_KEY="", AWS_S3_CUSTOM_DOMAIN="",
                   AWS_S3_BUCKET_NAME="", AWS_S3_VERIFICATION_BUCKET="")
def test_storage_gate_is_explicit_and_never_reports_s3_ready():
    check = Command().check_storage
    assert check()["status"] == "fail"
    # Each nested UserSettingsHolder has its own SETTINGS_MODULE.
    with override_settings(SETTINGS_MODULE="config.settings.production", OBJECT_STORAGE_PAUSED=True):
        assert check()["status"] == "warn"
        with override_settings(SETTINGS_MODULE="config.settings.production", AWS_S3_BUCKET_NAME="unexpected"):
            assert check()["status"] == "fail"
        with override_settings(SETTINGS_MODULE="config.settings.production", FREE_PILOT=True):
            assert check()["status"] == "fail"
        with override_settings(SETTINGS_MODULE="config.settings.free_pilot"):
            assert check()["status"] == "fail"
    assert check()["status"] == "fail"


@override_settings(OBJECT_STORAGE_PAUSED=True)
def test_no_signing_upload_fallback_or_transcode():
    with patch("boto3.client") as client, patch("tasks.video._submit") as submit:
        for operation in (
            lambda: storage.generate_presigned_upload_url("file.pdf", "test"),
            lambda: storage.generate_presigned_download_url("test"),
            lambda: storage.generate_private_download_url(fallback_url="https://example.test/private"),
            lambda: storage.upload_to_s3(None, "test"),
            lambda: ResumeService.generate_pdf(None),
            lambda: upload_verification_document(owner_type="instructor", owner_id=None,
                                                document_type="passport", file=None, uploaded_by=None),
        ):
            with pytest.raises(PermissionDenied):
                operation()
        trigger_transcoding.run("test", "lesson")
        submit.assert_not_called()
        client.assert_not_called()
    with override_settings(OBJECT_STORAGE_PAUSED=False):
        assert storage.generate_private_download_url(fallback_url="https://example.test/private")


@pytest.mark.django_db
@override_settings(OBJECT_STORAGE_PAUSED=True)
def test_resource_download_deny_before_mutation(api_client):
    owner = UserFactory()
    item = ResourceLibraryItem.objects.create(owner=owner, title="QA", visibility="private",
        storage_key="private/key", file_url="https://example.test/file", malware_scan_status="clean")
    path = reverse("courses:resource-download", args=[item.pk])
    api_client.force_authenticate(user=owner)
    assert api_client.get(path).status_code == 403
    data = ResourceLibraryItemSerializer(item).data
    assert not data["storage_key"] and not data["file_url"]
    item.refresh_from_db()
    assert item.download_count == 0 and item.storage_key == "private/key"
    item.storage_key = ""
    item.save()
    assert api_client.get(path).status_code == 200
    api_client.force_authenticate(user=UserFactory())
    assert api_client.get(path).status_code == 403


@pytest.mark.django_db
@override_settings(OBJECT_STORAGE_PAUSED=True)
def test_lessons_remain_scoped_and_only_managed_video_is_hidden(api_client):
    enrollment = EnrollmentFactory()
    lesson = LessonFactory(course=enrollment.course, lesson_type="text", content="Reading practice")
    path = reverse("courses:lesson-detail", args=[enrollment.course.pk, lesson.pk])
    api_client.force_authenticate(user=enrollment.user)
    response = api_client.get(path)
    assert response.status_code == 200 and b"Reading practice" in response.content
    api_client.force_authenticate(user=UserFactory())
    assert b"Reading practice" not in api_client.get(path).content
    video = VideoLessonFactory()
    assert VideoLessonSerializer(video).data["hls_url"] == video.hls_url
    video.original_s3_key = "private/key"
    assert VideoLessonSerializer(video).data["hls_url"] == ""


@pytest.mark.django_db
@override_settings(OBJECT_STORAGE_PAUSED=True)
def test_eligible_certificate_keeps_verification_without_pdf():
    from django.utils import timezone

    enrollment = EnrollmentFactory(status="completed", completed_at=timezone.now())
    lesson = LessonFactory(course=enrollment.course)
    add_questions(enrollment.course, 5, approved=True)
    LessonProgressFactory(enrollment=enrollment, lesson=lesson, is_completed=True, watch_percentage=100)
    QuizAttempt.objects.create(enrollment=enrollment, answers={}, score=5, total_questions=5,
                              percentage=100, passed=True)
    with patch.object(CertificateService, "_render_and_upload") as render, patch("tasks.email.send_certificate_email.delay"):
        cert = CertificateService.generate(enrollment)
        render.assert_not_called()
    assert not cert.pdf_url and cert.cert_number in cert.verify_url
    enrollment.refresh_from_db()
    assert enrollment.status == "completed"
