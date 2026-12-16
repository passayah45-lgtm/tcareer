import logging
import re
from uuid import UUID, uuid4
from contextvars import ContextVar

logger = logging.getLogger(__name__)
security = logging.getLogger("tcareer.security.admin")
correlation = ContextVar("admin_correlation", default=None)


class AuditUnavailable(RuntimeError):
    pass


def security_event(action, actor, outcome, *, target=None, reference=None):
    # Independent of transaction rollback. No URLs, payloads, cookies or exception text.
    security.warning("operation=%s actor=%s target=%s outcome=%s correlation=%s",
                     action, getattr(actor, "pk", None), target, outcome,
                     reference or correlation.get() or uuid4())


class AdministrativeEvents:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        ref = correlation.set(str(uuid4()))
        try:
            response = self.get_response(request)
            if response.status_code >= 400:
                match = request.resolver_match
                if match and (request.path.startswith("/admin/") or request.path.startswith("/api/")):
                    security_event(match.view_name, getattr(request, "user", None),
                                   "denied" if response.status_code < 500 else "failed",
                                   target=next((value for value in match.kwargs.values()
                                                if isinstance(value, UUID)), None))
            return response
        finally:
            correlation.reset(ref)


class AuditService:
    @staticmethod
    def required(*, actor, action, target, organization=None, request=None, metadata=None,
                 source="domain service", outcome="success", previous=None, result=None):
        fields = dict(metadata or {})
        if source == "domain service" and organization is not None:
            from common.permission_service import PermissionService
            source = ("system" if actor is None else "platform administrator" if PermissionService.is_platform_admin(actor)
                      else "organization membership or invitation")
        reason = fields.pop("reason", None) or action
        # Do not copy arbitrary request metadata or account secrets into the ledger.
        fields = {k: v for k, v in fields.items() if k not in {
            "email", "recipient_email", "token", "password", "secret", "credentials", "authorization"
        }}
        if re.search(r"(?i)pass(word|code)|token|secret|bearer|api[_ -]?key|credential", str(reason)):
            reason = action
        fields.setdefault("scope", str(getattr(organization, "pk", None) or fields.get("department") or "platform"))
        fields.update(reason=str(reason)[:240], authority=source, outcome=outcome,
                      security_version=2, actor_id=str(actor.pk) if actor else None,
                      correlation=correlation.get() or str(uuid4()))
        fields.setdefault("previous", fields.get("previous_status", fields.get("previous_role", previous)))
        fields.setdefault("result", result if result is not None else getattr(target, "status", action))
        try:
            row = AuditService.record(actor=actor, action=action, target=target,
                                      organization=organization, metadata=fields)
            if row is None:
                raise AuditUnavailable("Mandatory audit write failed")
            return row
        except Exception as exc:
            security_event(action, actor, "audit_failed", target=target.pk, reference=fields["correlation"])
            raise AuditUnavailable("Mandatory audit write failed") from exc

    @staticmethod
    def record(
        *,
        actor=None,
        action: str,
        target=None,
        target_type: str = "",
        target_id: str = "",
        organization=None,
        request=None,
        metadata: dict | None = None,
    ):
        from apps.audit.models import AuditLog

        if target is not None:
            target_type = target.__class__.__name__
            target_id = str(getattr(target, "pk", getattr(target, "id", "")))

        ip_address = ""
        user_agent = ""
        if request is not None:
            ip_address = request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[0].strip()
            ip_address = ip_address or request.META.get("REMOTE_ADDR", "")
            user_agent = request.META.get("HTTP_USER_AGENT", "")

        try:
            return AuditLog.objects.create(
                actor=actor if getattr(actor, "is_authenticated", False) else None,
                action=action,
                target_type=target_type,
                target_id=target_id,
                organization_id=getattr(organization, "id", None),
                ip_address=ip_address,
                user_agent=user_agent[:500],
                metadata=metadata or {},
            )
        except Exception as exc:
            logger.warning("Audit log write failed: %s", type(exc).__name__)
            return None
