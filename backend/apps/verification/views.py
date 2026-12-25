import logging

from django.shortcuts import get_object_or_404
from django.core.exceptions import ObjectDoesNotExist
from django.views.decorators.cache import never_cache
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, parser_classes, renderer_classes
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from common.renderers import StandardRenderer
from common.permission_service import PermissionService

from .models import (
    IdentityVerificationDocument,
    SubjectType,
    VerificationAction,
    VerificationRequest,
    VerificationRequestStatus,
)
from .permissions import CasePermission, IsVerificationStaff, MayApprove, MayOpenDocument, MayReject, MayRequestInfo, case_rows
from .serializers import (
    DocumentUploadSerializer,
    ApplicantDocumentReceiptSerializer,
    ApplicantVerificationReceiptSerializer,
    StaffApproveSerializer,
    StaffMoreInfoSerializer,
    StaffReinstateSerializer,
    StaffRejectSerializer,
    StaffSuspendSerializer,
    SubmitVerificationSerializer,
    VerificationActionSerializer,
    VerificationRequestDetailSerializer,
    VerificationRequestSerializer,
)
from .services import (
    approve_verification,
    assign_reviewer,
    generate_signed_document_url,
    reject_verification,
    reinstate_subject,
    request_more_information,
    request_instructor_review,
    submit_for_review,
    suspend_subject,
    upload_verification_document,
    DocumentValidationError,
)

logger = logging.getLogger(__name__)


class VerificationRenderer(StandardRenderer):
    """Keep framework diagnostics in the existing exception handler, not in recipient JSON."""

    def render(self, data, accepted_media_type=None, renderer_context=None):
        response = (renderer_context or {}).get("response")
        if response is not None and response.exception:
            message = {
                400: "Please check the information and try again.",
                401: "Please sign in to continue.",
                403: "Access restricted. You do not have permission to do this.",
                404: "We couldn't find what you're looking for.",
                405: "This action isn't available here.",
                415: "Please use the supported file upload form.",
                429: "You've made several attempts. Please wait a moment before trying again.",
            }.get(response.status_code, "Something went wrong. Please try again later.")
            data = {"detail": message}
        return super().render(data, accepted_media_type, renderer_context)


def verification_api(methods):
    def decorate(view):
        return never_cache(api_view(methods)(renderer_classes([VerificationRenderer])(view)))
    return decorate


# ── Document upload ────────────────────────────────────────────────────────────

@verification_api(["POST"])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def upload_document(request):
    # Users upload their own verification documents.
    # They cannot upload documents for other users.
    # Staff can upload on behalf of any subject.

    serializer = DocumentUploadSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {"success": False, "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )

    file = request.FILES.get("file")
    if not file:
        return Response(
            {"success": False, "errors": {"file": ["No file was uploaded."]}},
            status=status.HTTP_400_BAD_REQUEST,
        )

    data = serializer.validated_data
    owner_id = data["owner_id"]
    owner_type = data["owner_type"]

    # Verify ownership unless staff
    is_staff = PermissionService.can_manage_verification(request.user)
    if not is_staff:
        if not _owns_subject(request.user, owner_type, owner_id):
            return Response(
                {"success": False, "errors": {"detail": "You can only upload documents for your own profile."}},
                status=status.HTTP_403_FORBIDDEN,
            )

    try:
        doc = upload_verification_document(
            owner_type=owner_type,
            owner_id=owner_id,
            document_type=data["document_type"],
            file=file,
            uploaded_by=request.user,
            expires_at=data.get("expires_at"),
        )
    except DocumentValidationError as exc:
        return Response(
            {"success": False, "errors": {"file": [str(exc)]}},
            status=status.HTTP_400_BAD_REQUEST,
        )

    return Response(
        {"success": True, "data": ApplicantDocumentReceiptSerializer(doc).data},
        status=status.HTTP_201_CREATED,
    )


# ── Submit verification request ────────────────────────────────────────────────

@verification_api(["POST"])
@permission_classes([IsAuthenticated])
def submit_verification(request):
    serializer = SubmitVerificationSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {"success": False, "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )

    data = serializer.validated_data
    if "english_offer_id" in data:
        try:
            case = request_instructor_review(request.user, data["english_offer_id"], request)
        except PermissionError:
            return Response(
                {"success": False, "errors": {"detail": "Check your current instructor verification status."}},
                status=status.HTTP_403_FORBIDDEN,
            )
        return Response({"success": True, "data": ApplicantVerificationReceiptSerializer(case).data},
                        status=status.HTTP_201_CREATED)
    is_staff = PermissionService.can_manage_verification(request.user)

    if not is_staff:
        if not _owns_subject(request.user, data["subject_type"], data["subject_id"]):
            return Response(
                {"success": False, "errors": {"detail": "You can only submit verification for your own profile."}},
                status=status.HTTP_403_FORBIDDEN,
            )

    try:
        req = submit_for_review(
            subject_type=data["subject_type"],
            subject_id=data["subject_id"],
            submitted_by=request.user,
            applicant_notes=data.get("applicant_notes", ""),
            request=request,
        )
    except PermissionError:
        return Response(
            {"success": False, "errors": {"detail": "You cannot submit this profile for review. Contact T-Career support for help."}},
            status=status.HTTP_403_FORBIDDEN,
        )

    return Response(
        {"success": True, "data": ApplicantVerificationReceiptSerializer(req).data},
        status=status.HTTP_201_CREATED,
    )


# ── My verification status ─────────────────────────────────────────────────────

@verification_api(["GET"])
@permission_classes([IsAuthenticated])
def my_verification_status(request):
    from apps.profiles.models import InstructorProfile

    result = {}

    # Submission and staff review update a separate instance from the cached user relation.
    instructor_status = InstructorProfile.objects.filter(user_id=request.user.pk).values_list(
        "verification_status", flat=True,
    ).first()
    if instructor_status is not None:
        result["instructor"] = {"status": instructor_status}

    try:
        recruiter = request.user.recruiter_profile
        result["recruiter"] = {
            "status": recruiter.verification_status,
            "can_post_jobs": recruiter.can_post_jobs,
        }
    except ObjectDoesNotExist:
        pass

    return Response({"success": True, "data": result})


# ── Staff: verification queue ──────────────────────────────────────────────────

@verification_api(["GET"])
@permission_classes([CasePermission])
def staff_verification_queue(request):
    # Returns verification requests filtered by status and priority.
    # Supports ?status=submitted&priority=high&subject_type=instructor

    qs = case_rows(request.user).select_related("submitted_by", "assigned_to")

    status_filter = request.query_params.get("status")
    if status_filter:
        qs = qs.filter(status=status_filter)
    else:
        qs = qs.exclude(status__in=[
            VerificationRequestStatus.APPROVED,
            VerificationRequestStatus.REJECTED,
        ])

    priority_filter = request.query_params.get("priority")
    if priority_filter:
        qs = qs.filter(priority=priority_filter)

    subject_type_filter = request.query_params.get("subject_type")
    if subject_type_filter:
        qs = qs.filter(subject_type=subject_type_filter)

    assigned_to_me = request.query_params.get("assigned_to_me")
    if assigned_to_me == "true":
        qs = qs.filter(assigned_to=request.user)

    qs = qs.order_by("-priority", "submitted_at")

    serializer = VerificationRequestSerializer(qs, many=True)
    return Response({"success": True, "data": serializer.data})


# ── Staff: verification detail ─────────────────────────────────────────────────

@verification_api(["GET"])
@permission_classes([CasePermission])
def staff_verification_detail(request, request_id):
    req = get_object_or_404(case_rows(request.user), id=request_id)
    serializer = VerificationRequestDetailSerializer(req)
    return Response({"success": True, "data": serializer.data})


# ── Staff: assign reviewer ─────────────────────────────────────────────────────

@verification_api(["POST"])
@permission_classes([IsVerificationStaff])
def staff_assign(request, request_id):
    try:
        req = assign_reviewer(
            request_id=request_id,
            staff_user=request.user,
            request=request,
        )
    except Exception as exc:
        return Response(
            {"success": False, "errors": {"detail": str(exc)}},
            status=status.HTTP_400_BAD_REQUEST,
        )

    return Response({"success": True, "data": VerificationRequestSerializer(req).data})


# ── Staff: approve ─────────────────────────────────────────────────────────────

@verification_api(["POST"])
@permission_classes([MayApprove])
def staff_approve(request, request_id):
    get_object_or_404(case_rows(request.user), id=request_id)
    serializer = StaffApproveSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {"success": False, "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        req = approve_verification(
            request_id=request_id,
            staff_user=request.user,
            request=request,
            **serializer.validated_data,
        )
    except Exception as exc:
        logger.error("Approve error: %s", exc)
        return Response(
            {"success": False, "errors": {"detail": str(exc)}},
            status=status.HTTP_400_BAD_REQUEST,
        )

    return Response({"success": True, "data": VerificationRequestSerializer(req).data})


# ── Staff: reject ──────────────────────────────────────────────────────────────

@verification_api(["POST"])
@permission_classes([MayReject])
def staff_reject(request, request_id):
    get_object_or_404(case_rows(request.user), id=request_id)
    serializer = StaffRejectSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {"success": False, "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        req = reject_verification(
            request_id=request_id,
            staff_user=request.user,
            request=request,
            **serializer.validated_data,
        )
    except Exception as exc:
        return Response(
            {"success": False, "errors": {"detail": str(exc)}},
            status=status.HTTP_400_BAD_REQUEST,
        )

    return Response({"success": True, "data": VerificationRequestSerializer(req).data})


# ── Staff: request more info ───────────────────────────────────────────────────

@verification_api(["POST"])
@permission_classes([MayRequestInfo])
def staff_more_info(request, request_id):
    get_object_or_404(case_rows(request.user), id=request_id)
    serializer = StaffMoreInfoSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {"success": False, "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        req = request_more_information(
            request_id=request_id,
            staff_user=request.user,
            request=request,
            **serializer.validated_data,
        )
    except Exception as exc:
        return Response(
            {"success": False, "errors": {"detail": str(exc)}},
            status=status.HTTP_400_BAD_REQUEST,
        )

    return Response({"success": True, "data": VerificationRequestSerializer(req).data})


# ── Staff: suspend ─────────────────────────────────────────────────────────────

@verification_api(["POST"])
@permission_classes([IsVerificationStaff])
def staff_suspend(request, subject_type, subject_id):
    serializer = StaffSuspendSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {"success": False, "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        suspend_subject(
            subject_type=subject_type,
            subject_id=subject_id,
            staff_user=request.user,
            request=request,
            **serializer.validated_data,
        )
    except ValueError as exc:
        return Response(
            {"success": False, "errors": {"detail": str(exc)}},
            status=status.HTTP_400_BAD_REQUEST,
        )

    return Response({"success": True, "data": {"message": "Subject suspended."}})


# ── Staff: reinstate ───────────────────────────────────────────────────────────

@verification_api(["POST"])
@permission_classes([IsVerificationStaff])
def staff_reinstate(request, subject_type, subject_id):
    serializer = StaffReinstateSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {"success": False, "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        reinstate_subject(
            subject_type=subject_type,
            subject_id=subject_id,
            staff_user=request.user,
            request=request,
            **serializer.validated_data,
        )
    except ValueError as exc:
        return Response(
            {"success": False, "errors": {"detail": str(exc)}},
            status=status.HTTP_400_BAD_REQUEST,
        )

    return Response({"success": True, "data": {"message": "Subject reinstated."}})


# ── Staff: signed document URL ─────────────────────────────────────────────────

@verification_api(["GET"])
@permission_classes([MayOpenDocument])
def staff_signed_document_url(request, document_id):
    try:
        url = generate_signed_document_url(
            document_id=document_id,
            requesting_user=request.user,
            request=request,
        )
    except IdentityVerificationDocument.DoesNotExist:
        return Response(
            {"success": False, "errors": {"detail": "Document not found."}},
            status=status.HTTP_404_NOT_FOUND,
        )
    except PermissionError:
        return Response(
            {"success": False, "errors": {"detail": "You do not have permission to open this document."}},
            status=status.HTTP_403_FORBIDDEN,
        )

    return Response({
        "url": url,
        "expires_in_seconds": 900,
        "warning": "This URL expires in 15 minutes. Do not share it.",
    })


# ── Staff: audit log 

@verification_api(["GET"])
@permission_classes([IsVerificationStaff])
def staff_audit_log(request):
    qs = VerificationAction.objects.select_related("actor").order_by("-performed_at")

    target_type = request.query_params.get("target_type")
    if target_type:
        qs = qs.filter(target_type=target_type)

    target_id = request.query_params.get("target_id")
    if target_id:
        qs = qs.filter(target_id=target_id)

    action_filter = request.query_params.get("action")
    if action_filter:
        qs = qs.filter(action=action_filter)

    qs = qs[:200]
    serializer = VerificationActionSerializer(qs, many=True)
    return Response({"success": True, "data": serializer.data})


#  Helper 

def _owns_subject(user, subject_type: str, subject_id) -> bool:
    # Checks if the user owns the given subject profile.
    try:
        if subject_type == SubjectType.INSTRUCTOR:
            return str(user.instructor_profile.id) == str(subject_id)
        if subject_type == SubjectType.RECRUITER:
            return str(user.recruiter_profile.id) == str(subject_id)
        if subject_type == SubjectType.ORGANIZATION:
            from apps.profiles.models import Organization
            return Organization.objects.filter(id=subject_id, created_by=user).exists()
    except ObjectDoesNotExist:
        return False
    return False
