import json
import os
from pathlib import Path
import subprocess

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from django.urls import reverse
from rest_framework.test import APIClient

from apps.profiles.models import InstructorProfile, RecruiterProfile, VerificationStatus
from apps.users.models import OAuthAccount, User
from apps.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def enter(token, **options):
    return APIClient().post(reverse("users:google-auth"), {"id_token": token, **options}, format="json")


def test_no_role_means_no_registration_or_session(google_token, settings):
    token = google_token()
    for _ in range(2):
        response = enter(token)
        assert response.status_code == 200
        assert response.json()["data"] == {"role_required": True}
        assert settings.AUTH_REFRESH_COOKIE_NAME not in response.cookies
        assert settings.AUTH_CSRF_COOKIE_NAME not in response.cookies
    assert not User.objects.filter(email="google@example.com").exists()
    assert not OAuthAccount.objects.exists()


def test_completion_rechecks_google_and_duplicate_cannot_change_role(google_token):
    token = google_token()
    assert enter(token).json()["data"]["role_required"]
    assert enter(google_token(exp=1), role="student").status_code == 400
    assert not User.objects.filter(email="google@example.com").exists()
    assert enter(token, role="instructor").status_code == 201
    repeated = enter(token, role="recruiter")
    assert repeated.status_code == 200
    assert not repeated.json()["data"]["created"]
    user = User.objects.get(email="google@example.com")
    assert user.role == "instructor" and user.oauth_accounts.count() == 1
    assert not user.organization_memberships.exists()


@pytest.mark.parametrize("role", ["student", "instructor", "recruiter"])
def test_google_public_registration_and_returning_identity(google_token, role):
    token = google_token()
    assert enter(token).json()["data"] == {"role_required": True}
    first = enter(token, role=role, is_staff=True, is_superuser=True, verification_status="verified")
    assert first.status_code == 201
    account = User.objects.get(email="google@example.com")
    assert account.role == role and account.is_email_verified and account.is_verified
    assert not account.has_usable_password() and not account.is_staff and not account.is_superuser
    assert account.full_name == "Google User" and account.avatar_url == "https://lh3.googleusercontent.com/photo"
    assert not account.organization_memberships.exists()
    for profile in (InstructorProfile, RecruiterProfile):
        assert not profile.objects.filter(user=account, verification_status=VerificationStatus.VERIFIED).exists()
    repeat = enter(google_token(email="updated@example.com", name="Changed"))
    assert repeat.status_code == 200 and not repeat.json()["data"]["created"]
    assert repeat.json()["data"]["user"] == first.json()["data"]["user"]
    assert not User.objects.filter(email="updated@example.com").exists()
    assert account.oauth_accounts.count() == 1
    assert enter(google_token(sub="different")).status_code == 400
    assert account.oauth_accounts.count() == 1
    account.is_active = False
    account.save(update_fields=["is_active"])
    assert enter(token).status_code == 400


@pytest.mark.parametrize("role", [None, "", "internal", "company_admin", "finance_admin", "admin",
                                  "super_admin", "platform_admin", "mentor", "teacher"])
def test_not_a_public_google_role(google_token, role):
    assert enter(google_token(), role=role).status_code == 400
    assert not User.objects.filter(email="google@example.com").exists()


@pytest.mark.parametrize("claims", [
    {"iss": "other"}, {"exp": 1}, {"iat": 4102444800}, {"azp": "other"},
    {"hd": None}, {"sub": ""}, {"aud": ["other", "test-google-client-id"]},
])
def test_untrusted_claims(google_token, claims):
    response = enter(google_token(**claims))
    assert response.status_code == 400 and "tcareer_refresh" not in response.cookies
    assert not OAuthAccount.objects.exists()


def test_invalid_signature(google_token):
    claims = jwt.decode(google_token(), options={"verify_signature": False})
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    assert enter(jwt.encode(claims, other, algorithm="RS256")).status_code == 400
    assert not OAuthAccount.objects.exists()


def test_cross_site_form_cannot_start_a_google_session(google_token):
    response = APIClient().post(reverse("users:google-auth"), {"id_token": google_token()},
                                format="multipart", HTTP_ORIGIN="https://other.example.test")
    assert response.status_code == 415
    assert not OAuthAccount.objects.exists()


@pytest.mark.parametrize("flags", [{"is_staff": True}, {"is_email_verified": False}, {"role": "internal"}])
def test_no_implicit_sensitive_or_unverified_link(google_token, flags):
    user = UserFactory(email="google@example.com", **{"is_email_verified": True, **flags})
    assert enter(google_token()).status_code == 400
    assert not user.oauth_accounts.exists()


def test_existing_verified_email_match_without_role_or_password_changes(google_token):
    user = UserFactory(email="Example@gmail.com", is_email_verified=True, role="instructor")
    initial = user.password
    response = enter(google_token(email="example@gmail.com", hd=None), role="recruiter")
    assert response.status_code == 200
    assert response.json()["data"]["user"]["role"] == "instructor"
    user.refresh_from_db()
    assert user.password == initial and user.oauth_accounts.count() == 1
    assert User.objects.filter(email__iexact=user.email).count() == 1


def run_google_browser(live_server, credentials):
    subprocess.run(
        ["node", "tests/google-onboarding.mjs"],
        cwd=Path(__file__).resolve().parents[4] / "frontend", check=True, timeout=140,
        env={**os.environ, "TCAREER_TEST_API": live_server.url},
        input=json.dumps(credentials), text=True,
    )


def check_trial_booking(live_server, student_token, offer, case):
    from django.contrib.auth.models import Group

    from apps.profiles.booking_models import TrialBooking
    from apps.profiles.teaching_calendar import free_trial_slots
    from apps.profiles.test_teaching_calendar import write
    from apps.profiles.test_trial_booking import client
    from apps.verification.services import approve_verification

    # Only the disposable test database has this availability and these two reviewers.
    write(offer, zone="Asia/Kolkata", weekly={day: [(540, 600)] for day in range(7)})
    teacher = client(offer.instructor.user)
    reviewer = client(UserFactory(role="platform_admin"))
    review = f"/api/v1/english/reviews/offers/{offer.pk}/"
    decision = {"decision": "approve", "revision": offer.revision}
    assert teacher.post(review, decision, format="json").status_code == 403
    assert reviewer.post(review, decision, format="json").status_code == 409
    assert not free_trial_slots(offer.pk)
    verifier = UserFactory(is_staff=True)
    verifier.groups.add(Group.objects.get_or_create(name="verification_staff")[0])
    approve_verification(request_id=case.pk, staff_user=verifier, reason="Synthetic browser rehearsal")
    assert reviewer.post(review, decision, format="json").status_code == 200
    assert not free_trial_slots(offer.pk)
    mine = "/api/v1/english/teaching-offer/"
    token = teacher.get(mine).data["edit_token"]
    assert teacher.post(mine + "publish/", {"edit_token": token}, format="json").status_code == 200
    available = free_trial_slots(offer.pk)
    assert available

    run_google_browser(live_server, {"student": student_token, "offer": str(offer.pk)})
    booking = TrialBooking.objects.get(offer=offer)
    assert booking.learner_id == User.objects.get(email="student@example.com").pk
    assert booking.status == "confirmed" and booking.price == 0 and booking.minutes == 30
    assert booking.teacher_timezone == "Asia/Kolkata"
    assert booking.start in {start for start, _ in available}
    assert booking.start not in {start for start, _ in free_trial_slots(offer.pk)}


@pytest.mark.skipif(os.getenv("TCAREER_GOOGLE_BROWSER") != "1", reason="Requires a built loopback preview with GIS")
@pytest.mark.django_db(transaction=True)
def test_google_callback_journey(google_token, live_server, settings):
    from secrets import token_urlsafe

    from django.core import mail

    from apps.geo.models import Currency, Language
    from apps.notifications.models import EmailDelivery
    from apps.profiles.models import LanguageTeachingOffer
    from apps.verification.models import SubjectType, VerificationRequest

    assert settings.DEPLOY_ENVIRONMENT == "test"
    assert settings.EMAIL_BACKEND == "django.core.mail.backends.locmem.EmailBackend"
    assert settings.CELERY_BROKER_URL == "memory://" and settings.CELERY_TASK_ALWAYS_EAGER
    Language.objects.get_or_create(code="en", defaults={"name_en": "English", "is_content_language": True})
    Currency.objects.get_or_create(code="USD", defaults={"name": "Dollar"})
    settings.AUTH_COOKIE_SECURE = False
    roles = ["student", "instructor", "recruiter"]
    credentials = {role: google_token(email=f"{role}@example.com", sub=str(index))
                   for index, role in enumerate(roles, start=1)}
    credentials["founder"] = {"email": "founder@example.com", "password": token_urlsafe(32)}
    founder = UserFactory(**credentials["founder"], role="super_admin", is_staff=True, is_superuser=True,
                          is_verified=True, is_email_verified=True)
    settings.FOUNDER_ALERT_USER_ID = str(founder.pk)
    settings.FOUNDER_ALERT_EMAIL = founder.email
    settings.FOUNDER_CONTROLLED_ACCOUNTS = json.dumps({
        "super_admin": str(founder.pk), "platform_admin": str(UserFactory(role="platform_admin").pk),
        "instructor": str(UserFactory(role="instructor").pk),
    })
    run_google_browser(live_server, credentials)
    for role in roles:
        user = User.objects.get(email=f"{role}@example.com")
        assert user.role == role and user.oauth_accounts.count() == 1
        assert not user.organization_memberships.exists()
        if role == "instructor":
            profile = user.instructor_profile
            assert profile.verification_status == VerificationStatus.SUBMITTED
            case = VerificationRequest.objects.get(subject_type=SubjectType.INSTRUCTOR, subject_id=profile.pk)
            assert case.submitted_by_id == user.pk
            offer = LanguageTeachingOffer.objects.get(instructor=profile, language_id="en")
            assert offer.state == "draft" and offer.opted_in
            assert offer.trial_minutes == 30 and offer.price == 0
            event = EmailDelivery.objects.get(operator_event__startswith="registration:")
            assert event.operator_event == f"registration:{user.pk}" and event.status == "sent"
            notices = [message for message in mail.outbox if founder.email in message.to]
            assert len(notices) == 1 and "instructor" in notices[0].subject
            assert user.email not in notices[0].body and str(user.pk) not in notices[0].body
            check_trial_booking(live_server, credentials["student"], offer, case)
    assert EmailDelivery.objects.filter(operator_event__startswith="registration:").count() == 1
