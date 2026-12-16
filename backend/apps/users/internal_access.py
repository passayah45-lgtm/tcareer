"""Restrict new internal identities on legacy APIs that only require authentication.

This boundary never grants access. Review views still enforce assignment, ownership,
independence and organizational scope using the current database state.
"""
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, SAFE_METHODS

from common.permission_service import PermissionService


PERSONAL = frozenset({
    "account-workspaces", "users:me", "users:update-profile", "users:logout",
    "users:token-refresh", "users:privacy-settings", "users:change-password",
    "notifications:list", "notifications:preferences", "notifications:delivery-history",
    "notifications:read-all", "notifications:read", "notifications:unsubscribe",
    "notifications:resubscribe",
})
LMS_REVIEW = frozenset({
    "courses:reviewer-dashboard", "courses:reviewer-queue",
    "courses:reviewer-lesson-preview",
    "courses:reviewer-assignment-reassign", "courses:reviewer-assignment-response",
    "courses:course-quality", "courses:course-publish-blockers", "courses:review-course",
    "courses:lesson-list", "courses:structured-lesson-review", "courses:structured-course-project-review",
    "assessments:structured-question-review", "courses:resource-review", "courses:resource-download",
})


def internal_session(request, session):
    match = getattr(request, "resolver_match", None)
    name = match.view_name if match else None
    if name in PERSONAL:
        return session
    if name in LMS_REVIEW and internal_reviewer(session[0]):
        return session
    view = request.parser_context.get("view")
    if staff_entry(session[0], view, getattr(match, "kwargs", {})):
        return session
    if request.method in SAFE_METHODS and AllowAny in getattr(view, "permission_classes", ()):
        # Public reading should not acquire extra rights by passing an internal JWT.
        return None
    raise PermissionDenied("Access restricted.")


def staff_entry(user, view, kwargs):
    """Admission only. The domain view still checks the verb, scope and object."""
    if not user.is_active or not getattr(user, "pk", None):
        return False
    from . import governance, staff_views
    from .staff_access import pending_invitations, verified
    from apps.profiles import academics
    if type(view) is staff_views.Invitations:
        return verified(user) and pending_invitations(user).exists()
    if (type(view) is staff_views.Management and kwargs.get("section")=="workspace"
            and view.request.method=="GET" and any(PermissionService.editorial_scopes(user).values())):
        # The workspace projection intersects one current post. No other management entry.
        return True
    if type(view) in (staff_views.Management, staff_views.Change):
        return governance.managers(user).exists()
    if type(view) in (academics.Desk, academics.Edition, academics.Options):
        from apps.profiles.language_access import scopes
        return any(scopes(user, kwargs.get("code", "en")).values())
    return False


def internal_reviewer(user):
    profile = getattr(user, "academic_reviewer_profile", None)
    return bool(profile and profile.is_active and PermissionService.is_academic_reviewer(user))
