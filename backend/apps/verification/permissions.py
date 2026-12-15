from rest_framework.permissions import BasePermission
from common.permission_service import PermissionService
from apps.profiles.models import VerificationStatus
from .models import VerificationRequest


def case_rows(user):
    if PermissionService.can_manage_verification(user):
        return VerificationRequest.objects.all()
    return VerificationRequest.objects.filter(assigned_to=user, status__in=("submitted","under_review","more_info_required"))


def assigned_grant(user, code):
    return PermissionService.explicitly_granted(user, "verification." + code)


def may_open_document(user, doc):
    return PermissionService.can_manage_verification(user) or (
        assigned_grant(user, "view_identityverificationdocument") and
        case_rows(user).filter(subject_type=doc.owner_type, subject_id=doc.owner_id).exists()
    )


class CasePermission(BasePermission):
    code = "view_verificationrequest"

    def has_permission(self, request, view):
        return PermissionService.can_manage_verification(request.user) or assigned_grant(request.user, self.code)


class MayApprove(CasePermission):
    code = "approve_assigned_case"


class MayReject(CasePermission):
    code = "reject_assigned_case"


class MayRequestInfo(CasePermission):
    code = "request_assigned_information"


class MayOpenDocument(CasePermission):
    code = "view_identityverificationdocument"


class IsVerificationStaff(BasePermission):
    def has_permission(self, request, view):
        return PermissionService.can_manage_verification(request.user)


class IsProfileOwner(BasePermission):
    # Used on document upload endpoints.
    # The view must set self.get_owner_user() or pass owner in context.
    # Checked at the object level by has_object_permission.

    def has_permission(self, request, view):
        return request.user and request.user.is_authenticated

    def has_object_permission(self, request, view, obj):
        return obj == request.user


class CanSubmitVerification(BasePermission):
    # Prevents suspended subjects from submitting new verification requests.
    # The view resolves the subject and calls this check.

    message = "Your account is suspended. Contact support to reinstate verification access."

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        return True

    def is_subject_suspended(self, subject) -> bool:
        return (
            hasattr(subject, "verification_status")
            and subject.verification_status == VerificationStatus.SUSPENDED
        )
