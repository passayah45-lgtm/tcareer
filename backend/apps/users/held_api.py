"""Same-origin, held-owner enrollment only. No sign-in grant or factor activation."""
import json
import socket

from django.conf import settings
from django.http import JsonResponse
from django.utils.cache import add_never_cache_headers
from django.utils.decorators import method_decorator
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import JSONParser
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.renderers import JSONRenderer
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError

from common.core_security import held
from common.throttles import LoggingScopedRateThrottle
from .held_enrollment import ACTIONS, require, stage
from .session_security import SessionRefreshToken
from .staff_access import highest


def eligible(user):
    policy = getattr(settings, "HELD_MFA_POLICY", None)
    return bool(held() and not getattr(settings, "FREE_PILOT", False)
                and isinstance(policy, dict) and policy.get("socket")
                and user and user.is_authenticated and highest(user)
                and user.role == "super_admin" and user.is_email_verified
                and str(user.pk) == policy.get("owner")
                and user.created_at.isoformat() == policy.get("created"))


class HeldOwner(BasePermission):
    def has_permission(self, request, view):
        return eligible(request.user)


class EnrollmentRate(LoggingScopedRateThrottle):
    scope = "held_enrollment"
    rate = "20/min"


@sensitive_variables()
def exchange(context):
    """Never forward a browser header, bearer token, password, OTP or WebAuthn reply."""
    path = settings.HELD_MFA_POLICY["socket"]
    require(path == "/run/tcareer-enrollment/issuer.sock")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(3)
        client.connect(path)
        client.sendall(json.dumps(context, separators=(",", ":")).encode() + b"\n")
        with client.makefile("rb") as stream:
            raw = stream.readline(8193)
        require(len(raw) <= 8192 and raw.endswith(b"\n"))
        return raw.strip().decode("ascii")


@method_decorator(sensitive_post_parameters(), name="dispatch")
class EnrollmentView(APIView):
    permission_classes = (IsAuthenticated, HeldOwner)
    parser_classes = (JSONParser,)
    renderer_classes = (JSONRenderer,)
    throttle_classes = (EnrollmentRate,)
    http_method_names = ["post"]

    def finalize_response(self, request, response, *args, **kwargs):
        reply = super().finalize_response(request, response, *args, **kwargs)
        add_never_cache_headers(reply)
        reply["Referrer-Policy"] = "no-referrer"
        reply["X-Frame-Options"] = "DENY"
        return reply

    @extend_schema(summary="Stage held owner factors (no grant)", request=OpenApiTypes.OBJECT,
                   responses={200: OpenApiTypes.OBJECT})
    @sensitive_variables()
    def post(self, request):
        from .views import _require_cookie_csrf

        origin = settings.HELD_MFA_POLICY.get("origin")
        require(request.is_secure() and origin == "https://" + request.get_host()
                and request.headers.get("Origin") == origin
                and request.headers.get("Sec-Fetch-Site") == "same-origin"
                and request.COOKIES.get(settings.AUTH_REFRESH_COOKIE_NAME)
                and request.auth and request.auth.get("sid"))
        _require_cookie_csrf(request)
        try:
            refresh = SessionRefreshToken(request.COOKIES[settings.AUTH_REFRESH_COOKIE_NAME])
        except TokenError:
            raise PermissionDenied("A current session is required.") from None
        require(refresh.get("sid") == request.auth["sid"]
                and str(refresh.get("user_id")) == str(request.user.pk))
        length = request.META.get("CONTENT_LENGTH", "")
        require(isinstance(length, str) and length.isdecimal() and 0 < int(length) <= 32768)
        data = request.data
        require(isinstance(data, dict))
        action = data.get("action")
        require(isinstance(action, str) and (action in ACTIONS or action == "status"))
        names = {
            "status": set(),
            "begin": {"password"}, "register": {"response"}, "prove": {"response"},
            "totp": {"code"}, "confirm_codes": {"code"}, "recheck": {"password"},
            "verify_recovery": {"response", "code"},
        }[action]
        require(set(data) == names | {"action"})
        if "password" in names:
            require(isinstance(data["password"], str) and 1 <= len(data["password"]) <= 1024)
        if "response" in names:
            require(isinstance(data["response"], dict))
        if "code" in names:
            require(isinstance(data["code"], str) and 1 <= len(data["code"]) <= 40)
        try:
            access = request.headers["Authorization"].split()[1]
            result = stage(access, action, issuer=exchange,
                           **{name: data[name] for name in names})
        except PermissionDenied:
            raise PermissionDenied("Enrollment could not be verified.") from None
        except Exception:
            # Do not send key material, JSON bodies or exception locals to telemetry.
            return JsonResponse({"detail": "Enrollment unavailable."}, status=503)
        return JsonResponse({"result": result})
