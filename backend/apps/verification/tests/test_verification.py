import uuid
from io import BytesIO
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from rest_framework.test import APIClient

from apps.profiles.models import (
    InstructorProfile,
    LearnerProfile,
    Organization,
    OrganizationType,
    RecruiterProfile,
    VerificationStatus,
)
from apps.trust.models import TrustScoreLog
from apps.verification.models import (
    IdentityVerificationDocument,
    VerificationAction,
    VerificationRequest,
    VerificationRequestStatus,
    SubjectType,
    DocumentType,
)
from apps.verification.services import (
    approve_verification,
    DocumentValidationError,
    reject_verification,
    request_more_information,
    reinstate_subject,
    submit_for_review,
    suspend_subject,
    validate_document,
)

User = get_user_model()


def make_user(email, role="student", is_staff=False):
    return User.objects.create_user(
        email=email,
        password="testpass123",
        full_name="Test User",
        role=role,
        is_staff=is_staff,
    )


def make_instructor_profile(user):
    return InstructorProfile.objects.create(user=user)


def make_organization(user):
    return Organization.objects.create(
        name="Test Org",
        slug=f"test-org-{uuid.uuid4().hex[:8]}",
        organization_type=OrganizationType.COMPANY,
        created_by=user,
    )


def make_recruiter_profile(user, org):
    return RecruiterProfile.objects.create(user=user, organization=org)


def make_staff_user():
    staff = make_user("staff@tcareer.com", is_staff=True)
    group, _ = Group.objects.get_or_create(name="verification_staff")
    staff.groups.add(group)
    return staff


def make_fake_file(name="id.pdf", content_type="application/pdf", size=1024):
    f = MagicMock()
    f.name = name
    f.content_type = content_type
    f.size = size
    f.read = lambda: b"x" * size
    return f


class DocumentValidationTests(TestCase):

    def test_valid_pdf_passes(self):
        f = make_fake_file("doc.pdf", "application/pdf", 1024)
        try:
            validate_document(f, DocumentType.PASSPORT)
        except DocumentValidationError:
            self.fail("Valid PDF raised DocumentValidationError unexpectedly.")

    def test_invalid_mime_type_rejected(self):
        f = make_fake_file("script.exe", "application/octet-stream", 1024)
        with self.assertRaises(DocumentValidationError) as ctx:
            validate_document(f, DocumentType.PASSPORT)
        self.assertIn("not accepted", str(ctx.exception))

    def test_file_too_large_rejected(self):
        f = make_fake_file("large.pdf", "application/pdf", 201 * 1024 * 1024)
        with self.assertRaises(DocumentValidationError) as ctx:
            validate_document(f, DocumentType.PASSPORT)
        self.assertIn("exceeds", str(ctx.exception))

    def test_empty_file_rejected(self):
        f = make_fake_file("empty.pdf", "application/pdf", 0)
        with self.assertRaises(DocumentValidationError):
            validate_document(f, DocumentType.PASSPORT)

    def test_invalid_document_type_rejected(self):
        f = make_fake_file("doc.pdf", "application/pdf", 1024)
        with self.assertRaises(DocumentValidationError) as ctx:
            validate_document(f, "unknown_type")
        self.assertIn("not supported", str(ctx.exception))

    def test_mp4_for_teaching_demo_passes(self):
        f = make_fake_file("demo.mp4", "video/mp4", 50 * 1024 * 1024)
        try:
            validate_document(f, DocumentType.TEACHING_DEMO)
        except DocumentValidationError:
            self.fail("Valid MP4 raised DocumentValidationError unexpectedly.")


class DocumentUploadAPITests(TestCase):

    def setUp(self):
        self.client = APIClient()
        self.user = make_user("instructor@test.com", role="instructor")
        self.profile = make_instructor_profile(self.user)
        self.client.force_authenticate(user=self.user)

    @patch("apps.verification.services._get_s3_client")
    def test_upload_document_success(self, mock_s3):
        mock_client = MagicMock()
        mock_client.upload_fileobj = MagicMock()
        mock_s3.return_value = mock_client

        with self.settings(AWS_S3_VERIFICATION_BUCKET="test-bucket"):
            file_data = BytesIO(b"PDF content")
            file_data.name = "passport.pdf"
            response = self.client.post(
                "/api/v1/verification/upload/",
                {
                    "document_type": DocumentType.PASSPORT,
                    "owner_type": SubjectType.INSTRUCTOR,
                    "owner_id": str(self.profile.id),
                    "file": file_data,
                },
                format="multipart",
            )

        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertTrue(data["success"])
        receipt = data["data"]["data"]
        self.assertEqual(set(receipt), {"document_type", "file_name", "created_at", "expires_at"})
        self.assertEqual(receipt["file_name"], "passport.pdf")
        self.assertTrue(IdentityVerificationDocument.objects.filter(owner_id=self.profile.id, is_active=True).exists())

    @patch("apps.verification.services.UploadValidationService.validate_metadata",
           side_effect=RuntimeError("private-storage-marker"))
    def test_unexpected_validation_failure_is_private_and_correlated(self, _validate):
        file = BytesIO(b"synthetic test document")
        file.name = "sample.pdf"
        with self.assertLogs("common.exceptions", level="ERROR") as captured:
            response = self.client.post("/api/v1/verification/upload/", {
                "document_type": DocumentType.PASSPORT, "owner_type": SubjectType.INSTRUCTOR,
                "owner_id": str(self.profile.id), "file": file,
            }, format="multipart")
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json()["errors"], {"detail": "Something went wrong. Please try again later."})
        self.assertNotIn(response["X-Request-ID"].encode(), response.content)
        self.assertIn(response["X-Request-ID"], captured.output[0])
        self.assertIn("RuntimeError", captured.output[0])
        self.assertNotIn("private-storage-marker", str(captured.output))
        self.assertFalse(IdentityVerificationDocument.objects.exists())

    def test_unavailable_storage_does_not_disclose_configuration(self):
        file = BytesIO(b"synthetic test document")
        file.name = "sample.pdf"
        with self.settings(AWS_S3_VERIFICATION_BUCKET=""):
            response = self.client.post("/api/v1/verification/upload/", {
                "document_type": DocumentType.PASSPORT, "owner_type": SubjectType.INSTRUCTOR,
                "owner_id": str(self.profile.id), "file": file,
            }, format="multipart")
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json()["errors"], {"detail": "Something went wrong. Please try again later."})
        self.assertFalse(IdentityVerificationDocument.objects.exists())

    def test_upload_without_file_returns_400(self):
        response = self.client.post(
            "/api/v1/verification/upload/",
            {
                "document_type": DocumentType.PASSPORT,
                "owner_type": SubjectType.INSTRUCTOR,
                "owner_id": str(self.profile.id),
            },
            format="multipart",
        )
        self.assertEqual(response.status_code, 400)

    def test_upload_for_other_user_profile_forbidden(self):
        other_user = make_user("other@test.com", role="instructor")
        other_profile = make_instructor_profile(other_user)

        with self.settings(AWS_S3_VERIFICATION_BUCKET="test-bucket"):
            file_data = BytesIO(b"PDF content")
            file_data.name = "passport.pdf"
            response = self.client.post(
                "/api/v1/verification/upload/",
                {
                    "document_type": DocumentType.PASSPORT,
                    "owner_type": SubjectType.INSTRUCTOR,
                    "owner_id": str(other_profile.id),
                    "file": file_data,
                },
                format="multipart",
            )
        self.assertEqual(response.status_code, 403)

    def test_unauthenticated_upload_forbidden(self):
        self.client.force_authenticate(user=None)
        response = self.client.post(
            "/api/v1/verification/upload/", {}, format="multipart"
        )
        self.assertEqual(response.status_code, 401)


class SubmitVerificationTests(TestCase):

    def setUp(self):
        self.instructor_user = make_user("ins@test.com", role="instructor")
        self.profile = make_instructor_profile(self.instructor_user)

    def test_submit_for_review_creates_request(self):
        req = submit_for_review(
            subject_type=SubjectType.INSTRUCTOR,
            subject_id=self.profile.id,
            submitted_by=self.instructor_user,
            applicant_notes="Please review my profile.",
        )
        self.assertIsNotNone(req.id)
        self.assertEqual(req.status, VerificationRequestStatus.SUBMITTED)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.verification_status, VerificationStatus.SUBMITTED)

    def test_suspended_subject_cannot_submit(self):
        self.profile.verification_status = VerificationStatus.SUSPENDED
        self.profile.save()
        with self.assertRaises(PermissionError):
            submit_for_review(
                subject_type=SubjectType.INSTRUCTOR,
                subject_id=self.profile.id,
                submitted_by=self.instructor_user,
            )

    def test_submit_writes_audit_log(self):
        initial_count = VerificationAction.objects.count()
        submit_for_review(
            subject_type=SubjectType.INSTRUCTOR,
            subject_id=self.profile.id,
            submitted_by=self.instructor_user,
        )
        self.assertEqual(VerificationAction.objects.count(), initial_count + 1)

    def test_submit_updates_trust_score(self):
        initial_score = self.profile.trust_score
        submit_for_review(
            subject_type=SubjectType.INSTRUCTOR,
            subject_id=self.profile.id,
            submitted_by=self.instructor_user,
        )
        self.profile.refresh_from_db()
        self.assertGreater(self.profile.trust_score, initial_score)
        self.assertTrue(
            TrustScoreLog.objects.filter(subject_id=self.profile.id).exists()
        )


class StaffApprovalTests(TestCase):

    def setUp(self):
        self.staff = make_staff_user()
        self.instructor_user = make_user("ins2@test.com", role="instructor")
        self.profile = make_instructor_profile(self.instructor_user)
        self.req = submit_for_review(
            subject_type=SubjectType.INSTRUCTOR,
            subject_id=self.profile.id,
            submitted_by=self.instructor_user,
        )

    def test_instructor_cannot_assign_or_decide_own_case_even_as_verification_staff(self):
        from apps.verification.services import assign_reviewer

        self.instructor_user.groups.add(Group.objects.get(name="verification_staff"))
        for operation, fields in ((assign_reviewer, {}), (approve_verification, {}),
                                  (reject_verification, {"reason": "Test"}),
                                  (request_more_information, {"reviewer_notes": "Test"})):
            with self.subTest(operation=operation.__name__), self.assertRaises(PermissionError):
                operation(request_id=self.req.id, staff_user=self.instructor_user, **fields)
        self.req.refresh_from_db()
        self.assertEqual(self.req.status, VerificationRequestStatus.SUBMITTED)
        self.assertIsNone(self.req.assigned_to_id)
        self.profile.refresh_from_db()
        self.assertNotEqual(self.profile.verification_status, VerificationStatus.VERIFIED)

    def test_other_login_of_instructor_cannot_review_but_unrelated_case_can_proceed(self):
        import json
        from apps.verification.services import assign_reviewer

        self.staff.role = "platform_admin"
        self.staff.save(update_fields=["role"])
        root = make_user("controller@example.test", role="super_admin")
        mapping = dict(super_admin=str(root.pk), platform_admin=str(self.staff.pk),
                       instructor=str(self.instructor_user.pk))
        with self.settings(FOUNDER_CONTROLLED_ACCOUNTS=json.dumps(mapping)):
            for operation in (assign_reviewer, approve_verification):
                with self.assertRaises(PermissionError):
                    operation(request_id=self.req.pk, staff_user=self.staff)
            self.req.refresh_from_db()
            self.assertEqual(self.req.status, VerificationRequestStatus.SUBMITTED)
            self.assertIsNone(self.req.assigned_to_id)
            other = make_user("unrelated@example.test", role="instructor")
            profile = make_instructor_profile(other)
            case = submit_for_review(subject_type=SubjectType.INSTRUCTOR, subject_id=profile.pk,
                                     submitted_by=other)
            approve_verification(request_id=case.pk, staff_user=self.staff, reason="Documents reviewed")
            profile.refresh_from_db()
            self.assertEqual(profile.verification_status, VerificationStatus.VERIFIED)

    def test_owner_and_separate_submitter_cannot_approve(self):
        self.instructor_user.groups.add(Group.objects.get(name="verification_staff"))
        self.req.submitted_by = self.staff
        self.req.save(update_fields=["submitted_by"])
        for user in (self.staff, self.instructor_user):
            with self.assertRaises(PermissionError):
                approve_verification(request_id=self.req.id, staff_user=user)

    def test_suspended_instructor_cannot_reinstate_self(self):
        self.instructor_user.groups.add(Group.objects.get(name="verification_staff"))
        self.profile.verification_status = VerificationStatus.SUSPENDED
        self.profile.save(update_fields=["verification_status"])
        with self.assertRaises(PermissionError):
            reinstate_subject(subject_type=SubjectType.INSTRUCTOR,subject_id=self.profile.pk,
                              staff_user=self.instructor_user,reason="Self-review")
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.verification_status, VerificationStatus.SUSPENDED)

    def test_approve_sets_verified_status(self):
        approve_verification(
            request_id=self.req.id,
            staff_user=self.staff,
            reason="All documents verified.",
        )
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.verification_status, VerificationStatus.VERIFIED)
        self.assertIsNotNone(self.profile.verified_at)
        self.assertEqual(self.profile.verified_by, self.staff)

    def test_applicant_and_reviewer_have_distinct_response_contracts(self):
        client = APIClient()
        self.req.internal_notes = "Restricted review evidence"
        self.req.reviewer_notes = "Please upload a clearer copy."
        self.req.save()
        client.force_authenticate(self.instructor_user)
        url = "/api/v1/verification/submit/"
        payload = {"subject_type": "instructor", "subject_id": str(self.profile.id)}
        response = client.post(url, payload, format="json")
        self.assertEqual(response.status_code, 201)
        receipt = response.json()["data"]["data"]
        self.assertEqual(set(receipt), {"status", "submitted_at", "reviewed_at", "reviewer_notes", "applicant_notes"})
        self.assertEqual(receipt["reviewer_notes"], self.req.reviewer_notes)
        self.assertNotIn(self.req.internal_notes.encode(), response.content)

        doc = IdentityVerificationDocument.objects.create(
            owner_type="instructor", owner_id=self.profile.id, document_type=DocumentType.PASSPORT,
            uploaded_by=self.instructor_user, file_name="sample.pdf", file_size=10,
            mime_type="application/pdf", s3_bucket="private", s3_key="protected", staff_notes="Private annotation",
        )
        detail_url = f"/api/v1/verification/staff/queue/{self.req.id}/"
        signed_url = f"/api/v1/verification/staff/documents/{doc.id}/signed-url/"
        other = make_user("unrelated@example.test")
        LearnerProfile.objects.create(user=other, trust_score=73)
        for account in (self.instructor_user, other, None):
            client.force_authenticate(account)
            for path in (detail_url, signed_url):
                denied = client.get(path)
                self.assertEqual(denied.status_code, 403 if account else 401)
                self.assertEqual(denied.json()["errors"], {"detail": (
                    "Access restricted. You do not have permission to do this." if account else "Please sign in to continue."
                )})
                self.assertIsNone(denied.json()["data"])
        client.force_authenticate(other)
        rejected = client.post(url, payload, format="json")
        self.assertEqual(rejected.status_code, 403)
        self.assertIsNone(rejected.json()["data"])
        self.assertEqual(client.get("/api/v1/verification/my-status/").json()["data"]["data"], {})
        reviewer = make_user("reviewer@example.test")
        reviewer.groups.add(Group.objects.get(name="verification_staff"))
        client.force_authenticate(reviewer)
        detail = client.get(detail_url)
        self.assertEqual(detail.status_code, 200)
        info = detail.json()["data"]["data"]
        self.assertEqual(set(info), {"id", "subject_type", "subject_id", "status", "priority", "priority_reason",
                                    "assigned_to", "applicant_notes", "reviewer_notes", "internal_notes",
                                    "submitted_at", "reviewed_at", "documents"})
        self.assertEqual(info["internal_notes"], self.req.internal_notes)
        document, = info["documents"]
        self.assertEqual(set(document), {"id", "owner_type", "owner_id", "document_type", "file_name",
            "file_size", "mime_type", "is_encrypted", "created_at", "expires_at", "verified_until", "is_active", "staff_notes"})
        self.assertEqual(document["staff_notes"], doc.staff_notes)
        self.assertIn("no-store", detail["Cache-Control"])

    def test_status_keeps_progress_not_risk_data(self):
        recruiter = make_recruiter_profile(self.instructor_user, make_organization(self.instructor_user))
        client = APIClient()
        client.force_authenticate(User.objects.get(pk=self.instructor_user.pk))
        response = client.get("/api/v1/verification/my-status/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["data"], {
            "instructor": {"status": "submitted"},
            "recruiter": {"status": recruiter.verification_status, "can_post_jobs": recruiter.can_post_jobs},
        })
        self.assertIn("no-store", response["Cache-Control"])

    def test_approve_updates_trust_score(self):
        initial_score = self.profile.trust_score
        approve_verification(request_id=self.req.id, staff_user=self.staff)
        self.profile.refresh_from_db()
        self.assertGreater(self.profile.trust_score, initial_score)

    def test_approve_writes_audit_log(self):
        before = VerificationAction.objects.count()
        approve_verification(
            request_id=self.req.id,
            staff_user=self.staff,
            reason="Verified.",
        )
        self.assertEqual(VerificationAction.objects.count(), before + 1)
        action = VerificationAction.objects.latest("performed_at")
        self.assertEqual(action.new_status, VerificationStatus.VERIFIED)
        self.assertEqual(action.actor, self.staff)

    def test_audit_log_is_append_only(self):
        approve_verification(request_id=self.req.id, staff_user=self.staff)
        action = VerificationAction.objects.latest("performed_at")
        action.reason = "tampered"
        with self.assertRaises(ValueError):
            action.save()


class StaffRejectionTests(TestCase):

    def setUp(self):
        self.staff = make_staff_user()
        self.instructor_user = make_user("ins3@test.com", role="instructor")
        self.profile = make_instructor_profile(self.instructor_user)
        self.req = submit_for_review(
            subject_type=SubjectType.INSTRUCTOR,
            subject_id=self.profile.id,
            submitted_by=self.instructor_user,
        )

    def test_reject_sets_rejected_status(self):
        reject_verification(
            request_id=self.req.id,
            staff_user=self.staff,
            reason="Identity document is expired.",
        )
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.verification_status, VerificationStatus.REJECTED)
        self.assertEqual(self.profile.rejection_reason, "Identity document is expired.")

    def test_reject_without_reason_raises_error(self):
        with self.assertRaises(ValueError):
            reject_verification(
                request_id=self.req.id,
                staff_user=self.staff,
                reason="",
            )

    def test_reject_writes_audit_log(self):
        before = VerificationAction.objects.count()
        reject_verification(
            request_id=self.req.id,
            staff_user=self.staff,
            reason="Document unreadable.",
        )
        self.assertEqual(VerificationAction.objects.count(), before + 1)


class MoreInfoTests(TestCase):

    def setUp(self):
        self.staff = make_staff_user()
        self.instructor_user = make_user("ins4@test.com", role="instructor")
        self.profile = make_instructor_profile(self.instructor_user)
        self.req = submit_for_review(
            subject_type=SubjectType.INSTRUCTOR,
            subject_id=self.profile.id,
            submitted_by=self.instructor_user,
        )

    def test_more_info_sets_correct_status(self):
        request_more_information(
            request_id=self.req.id,
            staff_user=self.staff,
            reviewer_notes="Please upload a clearer photo of your passport.",
        )
        self.profile.refresh_from_db()
        self.assertEqual(
            self.profile.verification_status, VerificationStatus.MORE_INFO_REQUIRED
        )

    def test_more_info_without_notes_raises_error(self):
        with self.assertRaises(ValueError):
            request_more_information(
                request_id=self.req.id,
                staff_user=self.staff,
                reviewer_notes="",
            )


class SuspensionTests(TestCase):

    def setUp(self):
        self.staff = make_staff_user()
        self.instructor_user = make_user("ins5@test.com", role="instructor")
        self.profile = make_instructor_profile(self.instructor_user)

    def test_suspend_sets_suspended_status(self):
        suspend_subject(
            subject_type=SubjectType.INSTRUCTOR,
            subject_id=self.profile.id,
            staff_user=self.staff,
            reason="Multiple complaints received.",
        )
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.verification_status, VerificationStatus.SUSPENDED)
        self.assertEqual(self.profile.suspension_reason, "Multiple complaints received.")

    def test_suspend_caps_trust_score(self):
        self.profile.trust_score = 80
        self.profile.verification_status = VerificationStatus.PENDING
        self.profile.save()
        suspend_subject(
            subject_type=SubjectType.INSTRUCTOR,
            subject_id=self.profile.id,
            staff_user=self.staff,
            reason="Policy violation.",
        )
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.verification_status, VerificationStatus.SUSPENDED)
        self.assertLessEqual(self.profile.trust_score, 20)

    def test_reinstate_from_suspended(self):
        self.profile.verification_status = VerificationStatus.SUSPENDED
        self.profile.save()
        reinstate_subject(
            subject_type=SubjectType.INSTRUCTOR,
            subject_id=self.profile.id,
            staff_user=self.staff,
            reason="Issue resolved.",
        )
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.verification_status, VerificationStatus.VERIFIED)

    def test_reinstate_non_suspended_raises_error(self):
        with self.assertRaises(ValueError):
            reinstate_subject(
                subject_type=SubjectType.INSTRUCTOR,
                subject_id=self.profile.id,
                staff_user=self.staff,
            )

    def test_suspended_user_cannot_resubmit(self):
        self.profile.verification_status = VerificationStatus.SUSPENDED
        self.profile.save()
        with self.assertRaises(PermissionError):
            submit_for_review(
                subject_type=SubjectType.INSTRUCTOR,
                subject_id=self.profile.id,
                submitted_by=self.instructor_user,
            )


class SignedUrlPermissionTests(TestCase):

    def setUp(self):
        self.client = APIClient()
        self.normal_user = make_user("normal@test.com")
        self.staff = make_staff_user()
        self.doc = IdentityVerificationDocument.objects.create(
            owner_type=SubjectType.INSTRUCTOR,
            owner_id=uuid.uuid4(),
            document_type=DocumentType.PASSPORT,
            s3_bucket="test-bucket",
            s3_key="verification/instructor/test/passport/abc.pdf",
            file_name="passport.pdf",
            file_size=1024,
            mime_type="application/pdf",
            is_encrypted=True,
            uploaded_by=self.normal_user,
        )

    def test_normal_user_cannot_get_signed_url(self):
        self.client.force_authenticate(user=self.normal_user)
        response = self.client.get(
            f"/api/v1/verification/staff/documents/{self.doc.id}/signed-url/"
        )
        self.assertEqual(response.status_code, 403)

    @patch("apps.verification.services._get_s3_client")
    def test_inactive_document_is_not_signed_for_staff(self, storage):
        self.doc.is_active = False
        self.doc.save(update_fields=["is_active"])
        self.client.force_authenticate(self.staff)
        response = self.client.get(f"/api/v1/verification/staff/documents/{self.doc.id}/signed-url/")
        self.assertEqual(response.status_code, 404)
        self.assertNotIn(b"s3_key", response.content)
        self.assertIn("no-store", response["Cache-Control"])
        storage.assert_not_called()
        self.assertFalse(VerificationAction.objects.exists())

    @patch("apps.verification.services._get_s3_client")
    def test_staff_can_get_signed_url(self, mock_s3):
        mock_client = MagicMock()
        mock_client.generate_presigned_url.return_value = "https://s3.example.com/signed?token=abc"
        mock_s3.return_value = mock_client
        self.client.force_authenticate(user=self.staff)
        response = self.client.get(
            f"/api/v1/verification/staff/documents/{self.doc.id}/signed-url/"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["url"], "https://s3.example.com/signed?token=abc")
        self.assertEqual(set(response.json()["data"]), {"url", "expires_in_seconds", "warning"})
        self.assertIn("no-store", response["Cache-Control"])
        mock_client.generate_presigned_url.assert_called_once_with(
            "get_object", Params={"Bucket": self.doc.s3_bucket, "Key": self.doc.s3_key},
            ExpiresIn=response.json()["data"]["expires_in_seconds"],
        )
    @patch("apps.verification.services._get_s3_client")
    def test_signed_url_access_is_logged(self, mock_s3):
        mock_client = MagicMock()
        mock_client.generate_presigned_url.return_value = "https://s3.example.com/signed?token=abc"
        mock_s3.return_value = mock_client
        before = VerificationAction.objects.count()
        self.client.force_authenticate(user=self.staff)
        self.client.get(
            f"/api/v1/verification/staff/documents/{self.doc.id}/signed-url/"
        )
        self.assertEqual(VerificationAction.objects.count(), before + 1)


class UnauthorizedAccessTests(TestCase):

    def setUp(self):
        self.client = APIClient()
        self.normal_user = make_user("user@test.com")

    def test_normal_user_cannot_access_staff_queue(self):
        self.client.force_authenticate(user=self.normal_user)
        response = self.client.get("/api/v1/verification/staff/queue/")
        self.assertEqual(response.status_code, 403)

    def test_normal_user_cannot_approve(self):
        self.client.force_authenticate(user=self.normal_user)
        response = self.client.post(
            f"/api/v1/verification/staff/queue/{uuid.uuid4()}/approve/",
            {"reason": "approved"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_normal_user_cannot_reject(self):
        self.client.force_authenticate(user=self.normal_user)
        response = self.client.post(
            f"/api/v1/verification/staff/queue/{uuid.uuid4()}/reject/",
            {"reason": "rejected"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_unauthenticated_user_cannot_access_any_endpoint(self):
        response = self.client.get("/api/v1/verification/my-status/")
        self.assertEqual(response.status_code, 401)

    def test_normal_user_cannot_access_audit_log(self):
        self.client.force_authenticate(user=self.normal_user)
        response = self.client.get("/api/v1/verification/staff/audit-log/")
        self.assertEqual(response.status_code, 403)

