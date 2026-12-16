"""Session-family revocation using Simple JWT's existing expiring blacklist ledger."""
from django.conf import settings
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken, UntypedToken


def check_family(sid):
    if sid and BlacklistedToken.objects.filter(token__jti=f"session:{sid}").exists():
        raise InvalidToken("Your session has ended. Please sign in again.")


class SessionRefreshToken(RefreshToken):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Seed once, including on the first rotation of an older refresh token.
        self.payload.setdefault("sid", self["jti"])
        if args or kwargs.get("token"):
            check_family(self["sid"])


class SessionRefreshSerializer(TokenRefreshSerializer):
    token_class = SessionRefreshToken


class SessionAuthentication(JWTAuthentication):
    def authenticate(self, request):
        session = super().authenticate(request)
        if session and getattr(settings, "CORE_PRIVILEGE_HOLD", False):
            from common.core_security import limited_session
            session = limited_session(request, session)
        if session and getattr(settings, "FREE_PILOT", False):
            from common.free_pilot import enforce_session
            enforce_session(request, *session)
        if session and session[0].role == "internal":
            from .internal_access import internal_session
            return internal_session(request, session)
        return session

    def get_user(self, validated_token):
        check_family(validated_token.get("sid"))
        return super().get_user(validated_token)


def revoke_family(user, raw_refresh, bearer):
    # Verify signature and expiry even if a concurrent rotation blacklisted this JTI.
    token = UntypedToken(raw_refresh)
    if token.get("token_type") != "refresh" or str(token.get("user_id")) != str(user.pk):
        raise InvalidToken("Your session has changed. Please sign in again.")
    families = {token.get("sid") or token["jti"]}
    if bearer and bearer.get("sid"):
        families.add(bearer["sid"])
    for sid in sorted(families):
        marker, _ = OutstandingToken.objects.get_or_create(
            jti=f"session:{sid}", defaults={"user": user, "token": "", "created_at": timezone.now(),
                "expires_at": timezone.now() + settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"]},
        )
        BlacklistedToken.objects.get_or_create(token=marker)


def private_api_cache_policy(get_response):
    def middleware(request):
        response = get_response(request)
        if request.path.startswith("/api/") and (request.headers.get("Authorization") or request.path.startswith("/api/v1/auth/")):
            add_never_cache_headers(response)
        return response
    return middleware
