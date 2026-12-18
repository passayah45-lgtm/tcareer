"""Local-only Super Admin enrollment exercise. No routes, grants or persistent writes."""
import hashlib
import hmac
import json
import secrets
from threading import Lock

from django.conf import settings
from django.contrib.auth.hashers import check_password
from django.core.mail.backends.locmem import EmailBackend
from django.core.mail import EmailMessage
from django.db import connection
from rest_framework.exceptions import PermissionDenied

from apps.users.session_security import SessionAuthentication
from apps.users.staff_access import highest, identity
from apps.users.staff_models import StaffIdentityDecision
from founder_mfa_review import Candidate


def unambiguous_approval(holder, decision):
    # UUIDs are random, not evidence that an approval came after a revocation.
    if not (decision and decision.local_qa and decision.status == "verified"
            and decision.holder_id == holder.pk):
        return False
    return not StaffIdentityDecision.objects.filter(
        holder=holder, local_qa=True, created_at__gte=decision.created_at,
    ).exclude(pk=decision.pk).exists()


def context(access, address):
    # Never use the deployed mail backend, a non-test database or a live identity.
    if (not getattr(settings, "CLASSROOM_LOCAL", False) or not connection.settings_dict["NAME"].startswith("test_")
            or connection.settings_dict["HOST"] != "127.0.0.1"
            or getattr(settings, "CORE_PRIVILEGE_HOLD", False)
            or getattr(settings, "FREE_PILOT", False)):
        raise PermissionDenied()
    auth = SessionAuthentication()
    token = auth.get_validated_token(access)
    holder = auth.get_user(token)
    decision = identity(holder)
    if not (highest(holder) and holder.is_email_verified and token.get("sid")
            and holder.email.endswith("@example.invalid")
            and address == "admin@recovery.invalid"
            and unambiguous_approval(holder, decision)
            and decision.verifier_id != holder.pk and highest(decision.verifier)):
        raise PermissionDenied()
    scope = [str(holder.pk), token["sid"], str(decision.pk), address, holder.password]
    return holder, hashlib.sha256(json.dumps(scope).encode()).digest()


class EnrollmentReview:
    def __init__(self, access, address, password, now):
        holder, self._scope = context(access, address)
        if not check_password(password, holder.password):
            raise PermissionDenied()
        self._lock = Lock()
        self._issued = now
        self._remaining = 5
        self._factor = None
        self.events = [(now, "address_challenge")]
        code = secrets.token_urlsafe(24)
        self._digest = hashlib.sha256(code.encode()).digest()
        EmailMessage("Synthetic address challenge", code, "review@example.invalid",
                     [address], connection=EmailBackend()).send()

    def _verify(self, access, address, now):
        if not 0 <= now - self._issued < 300:
            raise PermissionDenied()
        holder, scope = context(access, address)
        if not hmac.compare_digest(self._scope, scope):
            raise PermissionDenied()
        return holder

    def confirm_address(self, access, address, code, key, now):
        with self._lock:
            holder = self._verify(access, address, now)
            if not self._remaining or self._factor:
                raise PermissionDenied()
            self._remaining -= 1
            if not hmac.compare_digest(self._digest, hashlib.sha256(code.encode()).digest()):
                self.events.append((now, "address_locked" if not self._remaining else "address_denied"))
                raise PermissionDenied()
            self._factor, qr = Candidate.enroll(str(holder.pk), key, now)
            self._digest = None
            self.events.append((now, "address_confirmed"))
            return qr

    def confirm_device(self, access, address, key, otp, now):
        with self._lock:
            self._verify(access, address, now)
            if not self._factor or self._factor.state != "pending":
                raise PermissionDenied()
            codes = self._factor.check(key, otp, now)
            if not codes:
                raise PermissionDenied()
            self.events.append((now, "review_completed_no_access_granted"))
            return codes
