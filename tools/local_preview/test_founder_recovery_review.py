"""Synthetic database only. Test addresses, test mail backend, no live keys."""
import secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.core import mail
import pytest
from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.exceptions import InvalidToken

from apps.users.session_security import SessionRefreshToken, revoke_family
from apps.users.staff_models import StaffIdentityDecision
from apps.users.tests.factories import AdminFactory
from founder_mfa_review import generator
from founder_recovery_review import EnrollmentReview

pytestmark = pytest.mark.django_db
ADDRESS = "admin@recovery.invalid"
NOW = 1800000000


@pytest.fixture
def owner(settings):
    settings.CLASSROOM_LOCAL = True
    password = secrets.token_urlsafe()
    user = AdminFactory(role="super_admin", email="owner@example.invalid",
                        password=password, is_email_verified=True)
    refresh = SessionRefreshToken.for_user(user)
    return user, password, refresh, str(refresh.access_token)


def attest(user, status="verified"):
    return StaffIdentityDecision.objects.create(
        holder=user, verifier=AdminFactory(), status=status, method="qa_fixture", local_qa=True)


def test_no_challenge_without_independent_verification_and_password(owner, settings):
    user, password, _, access = owner
    with pytest.raises(PermissionDenied):
        EnrollmentReview(access, ADDRESS, password, NOW)
    attest(user)
    with pytest.raises(PermissionDenied):
        EnrollmentReview(access, ADDRESS, "incorrect", NOW)
    settings.CORE_PRIVILEGE_HOLD = True
    with pytest.raises(PermissionDenied):
        EnrollmentReview(access, ADDRESS, password, NOW)
    assert not mail.outbox


@pytest.mark.parametrize("change", ["session", "address", "password", "revoked", "expired", "logout", "lock"])
def test_stale_or_wrong_proof_never_issues_qr(owner, change):
    user, password, refresh, access = owner
    attest(user)
    review = EnrollmentReview(access, ADDRESS, password, NOW)
    code = mail.outbox[0].body
    key = secrets.token_bytes(32)
    if change == "session":
        access = str(SessionRefreshToken.for_user(user).access_token)
    elif change == "password":
        user.set_password(secrets.token_urlsafe())
        user.save(update_fields=["password"])
    elif change == "revoked":
        attest(user, "revoked")
    elif change == "logout":
        revoke_family(user, str(refresh), None)
    elif change == "lock":
        for _ in range(5):
            with pytest.raises(PermissionDenied):
                review.confirm_address(access, ADDRESS, "invalid", key, NOW)
    with pytest.raises((PermissionDenied, InvalidToken)):
        review.confirm_address(access, "different@recovery.invalid" if change == "address" else ADDRESS,
                               code, key, NOW + (300 if change == "expired" else 1))
    assert review._factor is None


def test_only_fresh_second_factor_completes_review_once(owner):
    user, password, _, access = owner
    attest(user)
    review = EnrollmentReview(access, ADDRESS, password, NOW)
    assert len(mail.outbox) == 1 and mail.outbox[0].to == [ADDRESS]
    code = mail.outbox[0].body
    key = secrets.token_bytes(32)
    qr = review.confirm_address(access, ADDRESS, code, key, NOW)
    assert qr.startswith(b"\x89PNG")
    with pytest.raises(PermissionDenied):
        review.confirm_address(access, ADDRESS, code, key, NOW)
    sealed = review._factor.sealed
    secret = AESGCM(key).decrypt(sealed[:12], sealed[12:], f"tc-mfa-v1:{user.pk}".encode())
    otp = generator(secret).generate(NOW).decode()
    with pytest.raises(PermissionDenied):
        review.confirm_device(access, ADDRESS, key, "invalid", NOW)
    codes = review.confirm_device(access, ADDRESS, key, otp, NOW)
    assert len(set(codes)) == 8
    with pytest.raises(PermissionDenied):
        review.confirm_device(access, ADDRESS, key, otp, NOW)
    user.refresh_from_db()
    assert user.email == "owner@example.invalid" and user.check_password(password)
    assert review.events[-1][1] == "review_completed_no_access_granted"
