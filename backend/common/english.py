from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.exceptions import APIException, PermissionDenied
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.geo.models import Language
from common.permission_service import PermissionService
from common.recipient_errors import RecipientErrorRenderer


class EnglishView(APIView):
    renderer_classes = [RecipientErrorRenderer]

    def finalize_response(self, *args, **kwargs):
        response = super().finalize_response(*args, **kwargs)
        response["Cache-Control"] = "private, no-store"
        return response


class StrictInput(serializers.Serializer):
    def to_internal_value(self, data):
        if not isinstance(data, dict) or set(data) - self.fields.keys():
            raise serializers.ValidationError({"non_field_errors": ["Check the submitted fields."]})
        return super().to_internal_value(data)


def validated(schema, data):
    serializer = schema(data=data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def english(lock=False):
    qs = Language.objects.select_for_update() if lock else Language.objects.all()
    return get_object_or_404(qs, code="en", is_active=True, is_content_language=True)


def require_role(user, role):
    if not user.is_authenticated or not user.is_active or user.role != role:
        raise PermissionDenied(f"Sign in with an active {role} account.")


def require_permission(user, permission):
    if (
        not user.is_authenticated
        or not user.is_active
        or not (PermissionService.is_platform_admin(user) or user.has_perm(permission))
    ):
        raise PermissionDenied("This action requires an authorized reviewer.")


def conflict(code, message):
    exc = APIException({"code": code, "detail": message})
    exc.status_code = status.HTTP_409_CONFLICT
    raise exc


def page(request, queryset, project):
    paginator = PageNumberPagination()
    paginator.page_size = 12
    rows = paginator.paginate_queryset(queryset, request)
    return paginator.get_paginated_response([project(row) for row in rows])
