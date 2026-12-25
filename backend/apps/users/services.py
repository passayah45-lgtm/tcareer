import logging
from typing import Any

import jwt
from django.contrib.auth.hashers import check_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.views.decorators.debug import sensitive_variables
from rest_framework_simplejwt.tokens import RefreshToken, TokenError

from common.exceptions import ServiceError, ConflictError
from .models import User, UserRole, OAuthAccount
from .password_reset import allows_email_reset
from .session_security import SessionRefreshToken

logger = logging.getLogger(__name__)

_google_keys = jwt.PyJWKClient("https://www.googleapis.com/oauth2/v3/certs", timeout=5)
TOKEN_DENYLIST_PREFIX = "revoked_token:"
TOKEN_DENYLIST_TTL = 60 * 60 * 24 * 8  # 8 days, slightly longer than refresh token lifetime


class AuthService:
    """
    Handles all authentication business logic.
    Views call these methods. Services do not import from views.
    """

    @staticmethod
    def register(
        email: str,
        password: str,
        full_name: str,
        role: str = UserRole.STUDENT,
    ) -> User:
        """
        Create a new user account.
        Raises ConflictError if the email is already registered.
        """
        if User.objects.filter(email=email.lower().strip()).exists():
            raise ConflictError("An account with this email already exists.")

        user = User.objects.create_user(
            email=email.lower().strip(),
            password=password,
            full_name=full_name.strip(),
            role=role,
        )
        logger.info("New user registered: %s (role=%s)", user.email, user.role)
        return user

    @staticmethod
    def issue_tokens(user: User, *, remember_me=True) -> dict[str, Any]:
        """
        Issue a JWT access/refresh token pair for the given user.
        The refresh token is rotated on each use (configured in settings).
        """
        refresh = SessionRefreshToken.for_user(user)
        if not remember_me:
            refresh["session_only"] = True
        # Embed claims directly in the token so the frontend
        # does not need a separate /me call after login.
        refresh["email"] = user.email
        refresh["full_name"] = user.full_name
        refresh["role"] = user.role
        refresh["is_verified"] = user.is_verified

        return {
            "access": str(refresh.access_token),
            "refresh": str(refresh),
        }

    @staticmethod
    def set_refresh_cookie(response, refresh_token: str) -> None:
        from django.conf import settings
        from rest_framework_simplejwt.tokens import UntypedToken

        # The signed preference survives refresh rotation, including across tabs.
        session_only = UntypedToken(refresh_token).get("session_only", False)
        max_age = None if session_only else int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds())
        response.set_cookie(
            settings.AUTH_REFRESH_COOKIE_NAME,
            refresh_token,
            max_age=max_age,
            httponly=True,
            secure=settings.AUTH_COOKIE_SECURE,
            samesite=settings.AUTH_COOKIE_SAMESITE,
            domain=settings.AUTH_COOKIE_DOMAIN,
            path="/api/v1/auth/",
        )

    @staticmethod
    def clear_refresh_cookie(response) -> None:
        from django.conf import settings

        response.delete_cookie(
            settings.AUTH_REFRESH_COOKIE_NAME,
            domain=settings.AUTH_COOKIE_DOMAIN,
            path="/api/v1/auth/",
            samesite=settings.AUTH_COOKIE_SAMESITE,
        )

    @staticmethod
    def revoke_refresh_token(refresh_token_str: str) -> None:
        """
        Blacklist a refresh token on logout.
        We use DRF Simple JWT's built-in token blacklist app.
        Additionally store the JTI in Redis for fast lookup during the token lifetime.
        """
        try:
            token = RefreshToken(refresh_token_str)
            jti = token.get("jti", "")
            # Blacklist via the token_blacklist app (persisted in DB)
            token.blacklist()
            # Also set in Redis for fast path checks (avoids DB hit on every request)
            if jti:
                cache.set(
                    f"{TOKEN_DENYLIST_PREFIX}{jti}",
                    True,
                    timeout=TOKEN_DENYLIST_TTL,
                )
            logger.info("Refresh token revoked: jti=%s", jti)
        except TokenError as exc:
            logger.warning("Attempted to revoke invalid token: %s", exc)
            # Do not raise - a token that is already invalid is effectively revoked

    @staticmethod
    def authenticate_google(id_token: str, *, role: str | None = None) -> tuple[User, bool] | None:
        """Return None only when a verified new identity still needs a public role."""
        audience = settings.GOOGLE_OAUTH_CLIENT_ID
        if not audience or role not in (None, UserRole.STUDENT, UserRole.INSTRUCTOR, UserRole.RECRUITER):
            raise ServiceError("Google sign-in is unavailable for this account.")
        try:
            key = _google_keys.get_signing_key_from_jwt(id_token)
            payload = jwt.decode(
                id_token, key.key, algorithms=["RS256"], audience=audience,
                issuer=["https://accounts.google.com", "accounts.google.com"],
                options={"require": ["iss", "sub", "aud", "exp", "iat", "email"], "strict_aud": True},
            )
        except jwt.InvalidAudienceError as exc:
            raise ServiceError("This token was not issued for T-Career.") from exc
        except (jwt.PyJWTError, ValueError, TypeError, OSError) as exc:
            raise ServiceError("Invalid Google token. Please sign in again.") from exc

        if payload.get("azp", audience) != audience:
            raise ServiceError("This token was not issued for T-Career.")
        verified = payload.get("email_verified")
        if verified is not True and verified != "true":
            raise ServiceError("Please verify your Google email before signing in.")

        uid = payload["sub"]
        if not uid or len(uid) > 255 or not isinstance(payload["email"], str):
            raise ServiceError("Invalid Google identity.")
        email = payload["email"].strip().lower()
        try:
            validate_email(email)
        except ValidationError as exc:
            raise ServiceError("Invalid Google email.") from exc

        # A provider subject, not an editable email address, identifies a returning user.
        provider = "google-oauth2"
        conflict = "Sign in with your email and verify it before using Google."
        with transaction.atomic():
            link = OAuthAccount.objects.select_related("user").select_for_update().filter(
                provider=provider, provider_uid=uid,
            ).first()
            if link:
                if not link.user.is_active:
                    raise ServiceError("This account has been deactivated. Please contact support.")
                return link.user, False

            # Google cannot vouch for continued ownership of third-party email addresses.
            if not (email.endswith("@gmail.com") or payload.get("hd")):
                raise ServiceError("Use email sign-in for this address.")
            matches = list(User.objects.select_for_update().filter(email__iexact=email)[:2])
            if len(matches) > 1:
                raise ServiceError(conflict)
            if matches:
                user = matches[0]
                if not user.is_active:
                    raise ServiceError("This account has been deactivated. Please contact support.")
                if (not user.is_email_verified or user.is_staff or user.is_superuser
                        or user.role not in (UserRole.STUDENT, UserRole.INSTRUCTOR, UserRole.RECRUITER, UserRole.MENTOR)
                        or user.oauth_accounts.filter(provider=provider).exists()):
                    raise ServiceError(conflict)
            elif role is None:
                # Continue re-verifies the assertion and repeats all identity checks under lock.
                return None

            try:
                with transaction.atomic():
                    if not matches:
                        user = User.objects.create_user(
                            email=email, full_name=(payload.get("name") or email.split("@")[0])[:255],
                            avatar_url=(payload.get("picture") or "")[:500], role=role,
                            is_email_verified=True, is_verified=True,
                        )
                        user.username = user.generate_username()
                        user.save(update_fields=["username"])
                    OAuthAccount.objects.create(user=user, provider=provider, provider_uid=uid)
                    if not matches:
                        from apps.notifications.founder import registration
                        registration(user, "Google")
            except IntegrityError as exc:
                # A concurrent first sign-in may have completed. Never reassign its identity.
                raise ServiceError("Unable to link this account. Please sign in again.") from exc
            return user, not matches

    @staticmethod
    @sensitive_variables()
    @transaction.atomic
    def change_password(user: User, current_password: str, new_password: str) -> None:
        """Serialize with recovery, including the current credential check."""
        from .held_enrollment import rewrap_after_password_change

        locked = User.objects.select_for_update().filter(pk=user.pk, is_active=True).first()
        if (not locked or not constant_time_compare(locked.password, user.password)
                or not check_password(current_password, locked.password)):
            raise ServiceError("Current password is incorrect.")
        locked.set_password(new_password)
        locked.save(update_fields=["password"])
        rewrap_after_password_change(locked, user.password)
        if not allows_email_reset(locked):
            # A pre-promotion link must stay spent even after privileges end.
            locked.password_reset_tokens.filter(used_at=None).update(used_at=timezone.now())
        logger.info("Password change recorded")
