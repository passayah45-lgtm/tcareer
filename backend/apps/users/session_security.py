"""Session-family revocation using Simple JWT's existing expiring blacklist ledger."""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils.cache import add_never_cache_headers
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken, UntypedToken


def check_family(sid):
    if sid and BlacklistedToken.objects.filter(token__jti=f"session:{sid}").exists():
        raise InvalidToken("Your session has ended. Please sign in again.")


def _privileged(user):
    from common.permission_service import PRIVILEGED_PLATFORM_ROLES

    return user.is_superuser or user.role in PRIVILEGED_PLATFORM_ROLES


def _credential_binding(user, sid):
    # Separate from Django's own session hash and unique to each token family.
    return salted_hmac(
        "tcareer.privileged-session.v1", f"{user.pk}:{sid}:{user.password}", algorithm="sha256"
    ).hexdigest()


def _check_binding(user, token):
    if not _privileged(user) and "pcb" not in token:
        return
    sid, proof = token.get("sid"), token.get("pcb")
    if not (isinstance(sid, str) and sid and isinstance(proof, str)
            and constant_time_compare(proof, _credential_binding(user, sid))):
        raise InvalidToken("Your session has ended. Please sign in again.")


class SessionRefreshToken(RefreshToken):
    @classmethod
    def for_user(cls, user):
        token = super().for_user(user)
        if _privileged(user):
            token["pcb"] = _credential_binding(user, token["sid"])
        return token

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Seed once, including on the first rotation of an older refresh token.
        self.payload.setdefault("sid", self["jti"])
        if args or kwargs.get("token"):
            check_family(self["sid"])
            user = get_user_model().objects.only("is_superuser", "role", "password").filter(
                pk=self.get("user_id")
            ).first()
            if user is None:
                raise InvalidToken("Your session has ended. Please sign in again.")
            _check_binding(user, self)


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
        user = super().get_user(validated_token)
        _check_binding(user, validated_token)
        return user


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
