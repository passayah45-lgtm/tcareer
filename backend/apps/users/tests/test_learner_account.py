import io
import json
import os
from pathlib import Path
import secrets
import subprocess
import time
from datetime import timedelta

import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.urls import reverse
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from apps.certificates.models import Certificate
from apps.courses.models import Enrollment
from apps.courses.tests.factories import FreeCourseFactory
from apps.profiles.models import LearnerProfile
from apps.users.models import EmailVerificationToken, OAuthAccount, PasswordResetToken
from apps.users.tests.factories import UserFactory
from apps.users.session_security import SessionRefreshToken

pytestmark = pytest.mark.django_db
PROFILE = reverse("users:learner-profile")
PHOTO = reverse("users:learner-photo")
EMAIL = reverse("users:learner-email-change")


def client(user):
    session = APIClient()
    session.credentials(HTTP_AUTHORIZATION="Bearer " + str(SessionRefreshToken.for_user(user).access_token))
    return session


@pytest.fixture
def learner():
    return UserFactory(role="student", full_name="Sam Learner", is_email_verified=True)


@pytest.mark.parametrize("role", ["mentor", "internal", "admin", "instructor", "recruiter"])
def test_non_students_cannot_use_learner_controls(role):
    session = client(UserFactory(role=role))
    for url, method in [(PROFILE, "get"), (PROFILE, "patch"), (PHOTO, "get"),
                        (PHOTO, "put"), (PHOTO, "delete"), (EMAIL, "post")]:
        assert getattr(session, method)(url).status_code == 403
        assert getattr(APIClient(), method)(url).status_code in (401, 403)


def test_private_fields_and_actual_achievements(learner):
    first = client(learner)
    second = client(UserFactory(role="student"))
    learner.username = "sam-profile"
    learner.is_public_profile = True
    learner.save()
    course = FreeCourseFactory()
    enrol = Enrollment.objects.create(user=learner, course=course, status="completed")
    cert = Certificate.objects.create(user=learner, course=course, enrollment=enrol, cert_number="TC-PRIVATE1")
    original = first.get(PROFILE).data["details"]
    assert original["first_name"] == "Sam"
    changes = dict(first_name="Sam Marie", last_name="de Souza", phone="+224 123456789",
                   city="Private City", date_of_birth="2000-09-09", bio="Only on my page",
                   learning_goals="Learn databases", learning_interests="Ecology")
    result = first.patch(PROFILE, changes, format="json")
    assert result.status_code == 200
    assert result.data["account"]["full_name"] == "Sam Marie de Souza"
    profile = first.get(PROFILE)
    assert "no-store" in profile["Cache-Control"]
    assert profile.data["details"]["first_name"] == "Sam Marie"
    assert profile.data["learning"]["completed"] == profile.data["learning"]["certificates"] == 1
    assert second.get(PROFILE).data["learning"]["certificates"] == 0
    public = APIClient().get("/api/v1/auth/profile/sam-profile/")
    assert public.status_code == 200
    for item in [changes["city"], changes["phone"], changes["date_of_birth"], changes["bio"], changes["learning_goals"]]:
        assert item not in public.content.decode() and item not in second.get(PROFILE).content.decode()
    cert.is_revoked = True
    cert.save()
    assert first.get(PROFILE).data["learning"]["certificates"] == 0
    assert first.patch(PROFILE, {"date_of_birth": None}, format="json").status_code == 200
    assert not LearnerProfile.objects.get(user=learner).date_of_birth


def test_invalid_details_and_forged_identity(learner):
    owner = client(learner)
    for payload in [{"role": "admin"}, {"user": str(UserFactory().pk)}, {"email": "other@example.test"},
                    {"photo_key": "other"}, {"phone": "abc"}, {"country": "ZZZ"}, {"first_name": "  "},
                    {"date_of_birth": "2100-01-01"}, {"profile_visibility": "public"}]:
        assert owner.patch(PROFILE, payload, format="json").status_code == 400
    learner.refresh_from_db()
    assert learner.role == "student" and learner.full_name == "Sam Learner"


def image():
    data = io.BytesIO()
    Image.new("RGB", (32, 24), "blue").save(data, "PNG")
    return SimpleUploadedFile("photo.png", data.getvalue(), content_type="image/png")


def test_photos_fail_closed_and_are_private(learner, settings, tmp_path, django_capture_on_commit_callbacks):
    owner = client(learner)
    settings.LEARNER_PHOTO_TEST_ROOT = tmp_path
    settings.OBJECT_STORAGE_PAUSED = True
    assert owner.put(PHOTO, {"photo": image()}).status_code == 503
    settings.OBJECT_STORAGE_PAUSED = False
    for invalid in [b"not a photo", b"<svg/>", b"a"*(5*1024*1024+1)]:
        assert owner.put(PHOTO, {"photo": SimpleUploadedFile("x.png", invalid, content_type="image/png")}).status_code == 400
    result = owner.put(PHOTO, {"photo": image()})
    assert result.status_code == 200 and result.data["photo_version"]
    assert owner.get(PHOTO)["Content-Type"] == "image/jpeg"
    assert client(UserFactory(role="student")).get(PHOTO).status_code == 404
    with django_capture_on_commit_callbacks(execute=True):
        assert owner.put(PHOTO, {"photo": image()}).status_code == 200
    assert len(list(tmp_path.rglob("*.jpg"))) == 1
    with django_capture_on_commit_callbacks(execute=True):
        assert owner.delete(PHOTO).status_code == 200
    assert owner.get(PHOTO).status_code == 404 and not list(tmp_path.rglob("*.jpg"))


def test_vps_requires_separate_mounts_and_preserves_other_storage(learner, settings, monkeypatch):
    from apps.profiles import learner_photos as photos
    settings.LEARNER_PHOTO_VPS = True
    settings.OBJECT_STORAGE_PAUSED = True
    monkeypatch.setattr(photos.vps, "mounted", lambda: False)
    owner = client(learner)
    assert not owner.get(PROFILE).data["photo_available"]
    assert owner.put(PHOTO, {"photo": image()}).status_code == 503
    monkeypatch.setattr(photos.vps, "ready", lambda: True)
    assert photos.available()
    settings.LEARNER_PHOTO_STORAGE_VERIFIED = True
    assert not photos.available()
    settings.LEARNER_PHOTO_STORAGE_VERIFIED = False
    settings.OBJECT_STORAGE_PAUSED = False
    assert not photos.available()
    settings.LEARNER_PHOTO_VPS = False
    settings.LEARNER_PHOTO_STORAGE_VERIFIED = True
    settings.AWS_S3_BUCKET_NAME = "media"
    settings.AWS_S3_VERIFICATION_BUCKET = "private"
    assert photos.available()
    with pytest.raises(photos.PermissionDenied):
        photos.storage("read", learner.pk, f"vps-learner-photos/{learner.pk}/{'a'*32}.jpg")


@pytest.mark.skipif(os.name != "posix", reason="Linux private mount permissions")
def test_encrypted_vps_lifecycle(learner, settings, tmp_path, monkeypatch, django_capture_on_commit_callbacks):
    from apps.profiles import learner_photos as photos
    files = photos.vps
    settings.LEARNER_PHOTO_VPS = True
    settings.OBJECT_STORAGE_PAUSED = True
    root, key = tmp_path/"objects", tmp_path/"key"
    root.mkdir(mode=0o700)
    key.write_bytes(secrets.token_bytes(32))
    key.chmod(0o400)
    monkeypatch.setattr(files, "ROOT", root)
    monkeypatch.setattr(files, "KEY", key)
    monkeypatch.setattr(files, "mounted", lambda: True)
    monkeypatch.setattr(files, "RESERVE", 0)
    owner = client(learner)
    other = client(UserFactory(role="student"))
    assert owner.get(PROFILE).data["photo_available"]
    assert owner.put(PHOTO, {"photo": [image(),image()]}).status_code == 400
    assert owner.put(PHOTO, {"photo": image()}).status_code == 200
    first, = root.iterdir()
    ciphertext = first.read_bytes()
    response = owner.get(PHOTO)
    assert response.status_code == 200 and response["X-Content-Type-Options"] == "nosniff"
    assert {directive.strip() for directive in response["Cache-Control"].split(",")} == {
        "private", "no-store", "max-age=0", "no-cache", "must-revalidate",
    }
    assert response.content.startswith(b"\xff\xd8") and response.content not in ciphertext
    assert first.stat().st_mode & 0o777 == 0o600
    assert other.get(PHOTO).status_code == 404
    assert other.put(PHOTO, {"photo": image()}).status_code == 200
    second, = [path for path in root.iterdir() if path != first]
    first.write_bytes(second.read_bytes())
    assert owner.get(PHOTO).status_code == 503
    first.write_bytes(ciphertext)
    root.chmod(0o755)
    assert owner.get(PHOTO).status_code == 503
    root.chmod(0o700)
    with monkeypatch.context() as low:
        low.setattr(files, "RESERVE", 2**60)
        assert owner.put(PHOTO, {"photo": image()}).status_code == 503
        assert owner.get(PHOTO).content == response.content
    with django_capture_on_commit_callbacks(execute=True):
        assert owner.put(PHOTO, {"photo": image()}).status_code == 200
    assert not first.exists() and len(list(root.iterdir())) == 2
    with django_capture_on_commit_callbacks(execute=True):
        assert owner.delete(PHOTO).status_code == 200
    assert list(root.iterdir()) == [second] and other.get(PHOTO).status_code == 200
    assert owner.get(PHOTO).status_code == 404


def test_email_requires_both_inboxes_and_preserves_google(learner):
    owner = client(learner)
    previous = learner.email
    link = OAuthAccount.objects.create(user=learner, provider="google-oauth2", provider_uid="original")
    reset = PasswordResetToken.create_for_user(learner)
    new = "confirmed@example.test"
    assert owner.post(EMAIL, {"email": new}, format="json").status_code == 200
    assert mail.outbox[-1].to == [previous]
    first = mail.outbox[-1].body.split("\n\n")[1]
    assert not EmailVerificationToken.validate(first)
    assert client(UserFactory(role="student", is_email_verified=True)).post(EMAIL, {"token": first}).status_code == 400
    assert owner.post(EMAIL, {"token": first}).status_code == 200
    assert mail.outbox[-1].to == [new]
    second = mail.outbox[-1].body.split("\n\n")[1]
    learner.refresh_from_db()
    assert learner.email == previous
    assert owner.post(EMAIL, {"token": first}).status_code == 400
    assert owner.post(EMAIL, {"token": second}).status_code == 200
    assert owner.post(EMAIL, {"token": second}).status_code == 400
    learner.refresh_from_db()
    link.refresh_from_db()
    assert learner.email == new and learner.role == "student" and link.user_id == learner.pk
    assert link.provider_uid == "original" and learner.is_email_verified
    assert not PasswordResetToken.validate(reset)


def test_unverified_expired_and_duplicate_email_denied(learner):
    owner = client(learner)
    other = UserFactory(role="student", is_email_verified=False)
    assert client(other).post(EMAIL, {"email": learner.email}).status_code == 403
    token = EmailVerificationToken.create_for_user(learner, next_email=other.email, current_confirmed=True)
    assert owner.post(EMAIL, {"token": token}).status_code == 400
    token = EmailVerificationToken.create_for_user(learner, next_email="unused@example.test", current_confirmed=True)
    learner.email_verification_tokens.update(expires_at=timezone.now()-timedelta(minutes=1))
    assert owner.post(EMAIL, {"token": token}).status_code == 400


@pytest.mark.skipif(os.getenv("TCAREER_PROFILE_BROWSER") != "1", reason="Needs compiled loopback preview")
@pytest.mark.django_db(transaction=True)
def test_learner_profile_browser(live_server, learner, settings, tmp_path):
    settings.AUTH_COOKIE_SECURE = False
    settings.LEARNER_PHOTO_TEST_ROOT = tmp_path
    password = secrets.token_urlsafe(32)
    learner.email = f"learner-{secrets.token_hex(3)}@profile.example.test"
    learner.set_password(password)
    learner.save()
    course = FreeCourseFactory(title="Foundations of communication")
    enrol = Enrollment.objects.create(user=learner, course=course, status="completed", completed_at=timezone.now())
    Certificate.objects.create(user=learner, course=course, enrollment=enrol, cert_number="TC-"+secrets.token_hex(6))
    subprocess.run(["node", "tests/learner-profile.mjs"], check=True, timeout=180, text=True,
                   cwd=Path(__file__).resolve().parents[4]/"frontend",
                   env={**os.environ, "TCAREER_TEST_API": live_server.url},
                   input=json.dumps({"email": learner.email, "password": password}))
    # A browser cancellation can outlive the tab in Django's threaded test server.
    # Do not race these requests with TransactionTestCase's exclusive table locks.
    if connection.vendor == "postgresql":
        deadline = time.monotonic() + 30
        quiet = 0
        while quiet < 5:
            with connection.cursor() as cursor:
                cursor.execute("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() "
                               "AND pid<>pg_backend_pid() AND xact_start IS NOT NULL")
                quiet = 0 if cursor.fetchone()[0] else quiet + 1
            assert time.monotonic() < deadline, "Outstanding transactions on the browser test database"
            time.sleep(0.2)
