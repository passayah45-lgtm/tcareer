"""Additional denials for the opt-in, single-origin free pilot. Never grants a role."""
import base64
import hashlib
import hmac
import time

import jwt
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.core.mail.backends.smtp import EmailBackend
from django.http import JsonResponse
from rest_framework.exceptions import PermissionDenied as ApiDenied


def enabled():
    return getattr(settings, "FREE_PILOT", False)


def enforce_session(request, user, token):
    from apps.users.staff_access import verified

    if not enabled() or request.path == "/api/v1/auth/logout/":
        return
    if not user.is_active or str(user.pk) not in settings.PILOT_ACCOUNTS or user.role == "finance_admin":
        raise ApiDenied("This account is outside the pilot.")
    staff = user.is_staff or user.is_superuser or user.role in {
        "internal", "admin", "platform_admin", "super_admin", "content_moderator",
    } or user.staff_appointments.exists() or user.user_permissions.exists() or user.groups.exists()
    if not staff and user.role not in {"company_admin", "university_admin"} and not getattr(
            getattr(user, "academic_reviewer_profile", None), "is_active", False):
        return
    if staff and not verified(user):
        raise ApiDenied("Verified staff identity required.")
    # The trusted MFA gateway may assert a factor, not permission. Never accept
    # a forwarded boolean, email address, or a token for another login family.
    try:
        proof = jwt.decode(
            request.headers.get("X-Pilot-Assurance", ""), settings.PILOT_MFA_PUBLIC_KEY,
            algorithms=["RS256"], issuer=settings.PILOT_MFA_ISSUER, audience=settings.FRONTEND_URL,
            options={"require": ["exp", "iat", "sub", "sid", "amr", "auth_time"]},
        )
        now = int(time.time())
        times = [proof[k] for k in ("auth_time", "iat", "exp")]
        if (not token.get("sid") or proof["sid"] != token["sid"] or proof["sub"] != str(user.pk)
                or not isinstance(proof["amr"], list) or "mfa" not in proof["amr"]
                or any(type(v) is not int for v in times)
                or not now - 300 <= times[0] <= times[1] <= now < times[2] <= times[1] + 300):
            raise ValueError
    except (jwt.PyJWTError, ValueError, TypeError):
        raise ApiDenied("A current multi-factor verification is required.") from None


class PilotBoundary:
    # Registered only in config.settings.free_pilot. Preserve read-only histories.
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path_info
        write = request.method not in ("GET", "HEAD", "OPTIONS")
        blocked = path.startswith(("/admin/", "/social/", "/api/v1/schema/", "/api/v1/payments/",
                                   "/api/v1/ai/", "/api/v1/certificates/language/"))
        if write:
            blocked |= (request.content_type or "").startswith("multipart/") or path.startswith(
                ("/api/v1/english/messages/", "/api/v1/auth/register/", "/api/v1/auth/google/"))
            blocked |= any(part in path.split("/") for part in (
                "upload-url", "confirm-upload", "uploads", "upload", "conversation", "attachments",
            ))
        if blocked:
            return JsonResponse({"detail":"Unavailable in the controlled pilot."}, status=403)
        return self.get_response(request)


def checked_download(client, bucket, key, expires):
    # A scanner-owned tag on an immutable version is mandatory. Never sign
    # the mutable current key after inspecting an earlier version.
    if (not key or not bucket or bucket not in {settings.AWS_S3_VERIFICATION_BUCKET, settings.AWS_S3_BUCKET_NAME}
            or key.startswith("/") or ".." in key.split("/") or not 0 < expires):
        raise PermissionDenied
    try:
        obj = client.head_object(Bucket=bucket, Key=key)
        version = obj.get("VersionId")
        if not version or version == "null" or not obj.get("ContentLength"):
            raise PermissionDenied
        ref = dict(Bucket=bucket, Key=key, VersionId=version)
        tags = client.get_object_tagging(**ref)["TagSet"]
        if not any(t["Key"] == "pilot-scan" and t["Value"] == "clean" for t in tags):
            raise PermissionDenied
        return client.generate_presigned_url("get_object", Params={
            **ref, "ResponseContentDisposition": "attachment", "ResponseCacheControl": "private, no-store",
        }, ExpiresIn=min(300, expires))
    except Exception:
        raise PermissionDenied("Private file is unavailable.") from None


class PilotMail(EmailBackend):
    def send_messages(self, email_messages):
        from apps.users.models import User
        messages = list(email_messages)
        recipients = {address.strip().lower() for m in messages for address in m.recipients()}
        if not recipients:
            return 0
        approved = User.objects.filter(pk__in=settings.PILOT_ACCOUNTS, is_active=True,
                                      is_email_verified=True, email__in=recipients)
        if recipients != set(approved.values_list("email", flat=True)):
            raise PermissionDenied("Recipient outside verified pilot cohort.")
        return super().send_messages(messages)


def relay_options(lease, until):
    if not enabled():
        return {}
    # coturn REST credentials: each admission gets a separate expiring username.
    name = f"{int(until.timestamp())}:{lease.pk}"
    digest = hmac.new(settings.PILOT_TURN_SECRET.encode(), name.encode(), hashlib.sha1).digest()
    return {"ice_servers": [{"urls": [settings.PILOT_TURN_URL], "username": name,
                             "credential": base64.b64encode(digest).decode()}]}
