"""Negative controls for the opt-in release profile. No provider connections."""
import time
from unittest.mock import Mock, patch

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from django.core.exceptions import PermissionDenied
from django.core.mail import EmailMessage
from django.test import RequestFactory
from rest_framework.test import APIClient

from apps.users.session_security import SessionRefreshToken, revoke_family
from apps.users.staff_models import StaffIdentityDecision
from apps.users.tests.factories import UserFactory
from common.free_pilot import PilotBoundary, PilotMail, checked_download
from common.storage import generate_private_download_url, generate_presigned_upload_url


@pytest.fixture
def pilot(settings):
    settings.FREE_PILOT = True
    settings.CLASSROOM_LOCAL = False
    settings.FRONTEND_URL = "https://pilot.example.test"
    settings.PILOT_MFA_ISSUER = "https://identity.example.test"
    settings.PILOT_ACCOUNTS = frozenset()
    return settings


@pytest.mark.django_db
def test_privileged_session_needs_independent_proof_and_current_attestation(pilot):
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pilot.PILOT_MFA_PUBLIC_KEY = private.public_key()
    user = UserFactory(role="internal", is_email_verified=True)
    verifier = UserFactory()
    pilot.PILOT_ACCOUNTS = {str(user.pk)}
    token = SessionRefreshToken.for_user(user)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token.access_token}")

    def check(**changes):
        now = int(time.time())
        data = dict(iss=pilot.PILOT_MFA_ISSUER, aud=pilot.FRONTEND_URL, sub=str(user.pk),
                    auth_time=now, iat=now, exp=now+60, sid=token["sid"], amr=["mfa"])
        proof = jwt.encode({**data, **changes}, private, algorithm="RS256")
        return client.get("/api/v1/auth/me/", HTTP_X_PILOT_ASSURANCE=proof).status_code

    def decision(status, local=False):
        StaffIdentityDecision.objects.create(holder=user, verifier=verifier, method="interview",
                                             status=status, local_qa=local)

    decision("verified", True)
    assert check() == 403
    decision("verified")
    assert client.get("/api/v1/auth/me/").status_code == 403
    assert check(amr=["pwd"]) == check(sid="unrelated") == check(sub=str(verifier.pk)) == 403
    assert check(auth_time=int(time.time())-3600) == check(aud="https://unrelated.test") == 403
    assert check() == 200
    decision("revoked")
    assert check() == 403
    decision("verified")
    assert check() == 200
    revoke_family(user, str(token), token)
    assert check() == 401


@pytest.mark.django_db
def test_ordinary_learner_and_removed_cohort(pilot):
    user = UserFactory()
    pilot.PILOT_ACCOUNTS = {str(user.pk)}
    client = APIClient()
    token = SessionRefreshToken.for_user(user)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token.access_token}")
    assert client.get("/api/v1/auth/me/").status_code == 200
    pilot.PILOT_ACCOUNTS = set()
    assert client.get("/api/v1/auth/me/").status_code == 403


@pytest.mark.django_db
def test_pilot_rechecks_all_mail_recipients(pilot):
    user = UserFactory(is_email_verified=True, email="pilot@example.test")
    pilot.PILOT_ACCOUNTS = {str(user.pk)}
    mail = EmailMessage(to=[user.email])
    backend = PilotMail()
    with patch("django.core.mail.backends.smtp.EmailBackend.send_messages", return_value=1) as smtp:
        assert backend.send_messages([mail]) == 1
        mail.bcc = ["outsider@example.test"]
        with pytest.raises(PermissionDenied):
            backend.send_messages([mail])
        mail.bcc = []
        user.is_active = False
        user.save(update_fields=["is_active"])
        with pytest.raises(PermissionDenied):
            backend.send_messages([mail])
        assert smtp.call_count == 1


def test_pilot_files_require_clean_immutable_version(pilot):
    pilot.AWS_S3_BUCKET_NAME = "locked"
    pilot.AWS_S3_VERIFICATION_BUCKET = "evidence"
    s3 = Mock()
    s3.head_object.return_value = {"VersionId":"7","ContentLength":100}
    s3.get_object_tagging.return_value = {"TagSet":[]}
    with pytest.raises(PermissionDenied):
        checked_download(s3, "locked", "file", 999)
    s3.generate_presigned_url.assert_not_called()
    s3.get_object_tagging.return_value = {"TagSet":[{"Key":"pilot-scan","Value":"clean"}]}
    checked_download(s3, "locked", "file", 999)
    s3.get_object_tagging.assert_called_with(Bucket="locked", Key="file", VersionId="7")
    args = s3.generate_presigned_url.call_args.kwargs
    assert args["ExpiresIn"] == 300 and args["Params"]["VersionId"] == "7"
    s3.head_object.return_value["VersionId"] = "null"
    for bucket in ("locked", "unknown"):
        with pytest.raises(PermissionDenied):
            checked_download(s3, bucket, "file", 60)
    assert generate_private_download_url(fallback_url="https://public.invalid") == ""
    with pytest.raises(PermissionDenied):
        generate_presigned_upload_url("file.pdf", "private")


@pytest.mark.parametrize("path", ["payments/checkout/", "payments/webhook/", "certificates/language/start/x/",
                                  "ai/chat/", "english/teachers/abc/conversation/", "english/messages/",
                                  "verification/upload/", "courses/resources/upload-url/"])
def test_pilot_holds(path):
    handler = Mock()
    request = RequestFactory().post("/api/v1/"+path, {}, content_type="application/json")
    assert PilotBoundary(handler)(request).status_code == 403
    handler.assert_not_called()
