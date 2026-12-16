from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.db import transaction
from apps.users.staff_access import highest
from common.audit import AuditService
from common.permission_service import PermissionService

from apps.organizations.models import (
    BulkImportJob,
    CandidateProfileUnlock,
    Cohort,
    CohortMember,
    DataExportJob,
    Department,
    DepartmentMember,
    EnterpriseReportJob,
    EnterpriseWorkerStatus,
    OrganizationProfile,
    OrganizationPolicy,
    OrganizationTeam,
    Organization,
    OrganizationInvitation,
    OrganizationMembership,
    OrganizationRecruiterEntitlement,
    TeamMember,
)


class TenantAdmin(admin.ModelAdmin):
    """Model permissions are necessary but never replace the tenant boundary."""
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if PermissionService.is_platform_admin(request.user):
            return qs
        from common.permission_service import ORGANIZATION_ADMIN_ROLES
        ids = request.user.organization_memberships.filter(
            status="active", role__in=ORGANIZATION_ADMIN_ROLES).values("organization_id")
        key = "pk" if self.model is Organization else "organization_id"
        if self.model in (DepartmentMember, TeamMember, CohortMember):
            key = "membership__organization_id"
        return qs.filter(**{key + "__in": ids})

    def has_delete_permission(self, request, obj=None):
        # Physical deletion bypasses the retained lifecycle and appointment evidence.
        if self.model in (Organization, OrganizationMembership, OrganizationInvitation,
                          BulkImportJob, DataExportJob, EnterpriseReportJob):
            return False
        return super().has_delete_permission(request, obj)

    @transaction.atomic
    def delete_model(self, request, obj):
        if not self.has_delete_permission(request, obj) or not self.get_queryset(request).filter(pk=obj.pk).exists():
            raise PermissionDenied()
        AuditService.required(actor=request.user, target=obj, action="admin.tenant_delete",
                              source="model and organization", result="deleted")
        super().delete_model(request, obj)

    @transaction.atomic
    def delete_queryset(self, request, queryset):
        for obj in queryset.select_for_update().order_by("pk"):
            self.delete_model(request, obj)

    def has_add_permission(self, request):
        if self.model in (OrganizationInvitation, BulkImportJob, DataExportJob, EnterpriseReportJob):
            return False
        return super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        if self.model in (OrganizationInvitation, BulkImportJob, EnterpriseReportJob):
            return False
        return super().has_change_permission(request, obj)

    def get_readonly_fields(self, request, obj=None):
        if self.model is DataExportJob:
            return tuple(f.name for f in self.model._meta.fields if f.name != "legal_hold" and f.name not in self.exclude)
        return super().get_readonly_fields(request, obj)

    @transaction.atomic
    def save_model(self, request, obj, form, change):
        from .services import OrganizationService, _locked_scope
        if self.model in (OrganizationInvitation, BulkImportJob, EnterpriseReportJob):
            raise PermissionDenied()
        if self.model == DataExportJob and (not change or set(form.changed_data) - {"legal_hold"}):
            raise PermissionDenied()
        if self.model is Organization:
            org = obj
            if not change and not PermissionService.is_platform_admin(request.user):
                raise PermissionDenied()
        elif self.model in (DepartmentMember, TeamMember, CohortMember):
            org = obj.membership.organization
            parent = getattr(obj, {DepartmentMember:"department", TeamMember:"team", CohortMember:"cohort"}[self.model])
            if parent.organization_id != org.pk or obj.membership.user_id == request.user.pk:
                raise PermissionDenied()
        else:
            org = obj.organization
        if org and (change or self.model is not Organization):
            request.user, org = _locked_scope(request.user, org)
        if not org or not PermissionService.can_manage_organization(request.user, org):
            raise PermissionDenied()
        if self.model is OrganizationTeam and obj.manager_id and obj.manager.organization_id != org.pk:
            raise PermissionDenied()
        original = None
        if change:
            original = self.get_queryset(request).select_for_update().get(pk=obj.pk)
            if self.model is Organization and any(getattr(obj, k) != getattr(original, k) for k in
                    ("status", "suspension_origin", "owner_id", "lifecycle_metadata", "deleted_at", "archived_at", "suspended_at")):
                raise PermissionDenied()
            if hasattr(original, "organization_id") and original.organization_id != org.pk:
                raise PermissionDenied()
            if self.model is OrganizationMembership and (original.user_id != obj.user_id or
                    original.role in ("platform_admin", "super_admin") and not PermissionService.is_platform_admin(request.user)):
                raise PermissionDenied()
        if self.model is OrganizationMembership:
            if obj.user_id == request.user.pk or obj.role in ("platform_admin", "super_admin") and not highest(request.user):
                raise PermissionDenied()
            OrganizationService._ensure_can_grant_role(actor=request.user, target_user=obj.user,
                                                       organization=org, role=obj.role)
        def state(row):
            return {k: str(getattr(row, k)) for k in ("role", "status", "legal_hold", "manager_id")
                    if hasattr(row, k)}
        super().save_model(request, obj, form, change)
        AuditService.required(actor=request.user, target=obj, organization=org,
                              action="admin.tenant_change", source="model and organization",
                              previous=state(original) if original else None, result=state(obj),
                              metadata={"fields": sorted(form.changed_data)})


@admin.register(Organization)
class OrganizationAdmin(TenantAdmin):
    list_display = ("name", "organization_type", "status", "country_code", "owner", "created_at")
    list_filter = ("organization_type", "status", "country_code")
    search_fields = ("name", "slug", "website_url")
    readonly_fields = ("id", "slug", "created_at", "updated_at", "status", "owner", "lifecycle_metadata",
                       "archived_at", "suspended_at", "deleted_at")


@admin.register(OrganizationMembership)
class OrganizationMembershipAdmin(TenantAdmin):
    list_display = ("organization", "user", "role", "status", "created_at")
    list_filter = ("role", "status")
    search_fields = ("organization__name", "user__email", "user__full_name")
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(OrganizationInvitation)
class OrganizationInvitationAdmin(TenantAdmin):
    exclude = ("token_hash",)
    list_display = ("organization", "email", "role", "invited_by", "expires_at", "accepted_at", "revoked_at")
    list_filter = ("role", "expires_at", "accepted_at", "revoked_at")
    search_fields = ("organization__name", "email")
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(OrganizationRecruiterEntitlement)
class OrganizationRecruiterEntitlementAdmin(TenantAdmin):
    list_display = (
        "organization",
        "max_recruiter_seats",
        "can_post_jobs",
        "can_search_candidates",
        "can_view_candidate_profiles",
        "ends_at",
    )
    list_filter = ("can_post_jobs", "can_search_candidates", "can_view_candidate_profiles")
    search_fields = ("organization__name",)
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(CandidateProfileUnlock)
class CandidateProfileUnlockAdmin(TenantAdmin):
    list_display = ("organization", "candidate", "unlocked_by", "created_at")
    search_fields = ("organization__name", "candidate__email", "candidate__full_name")
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(OrganizationProfile)
class OrganizationProfileAdmin(TenantAdmin):
    list_display = ("organization", "support_email", "time_zone", "default_language", "updated_at")
    search_fields = ("organization__name", "support_email")
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(OrganizationPolicy)
class OrganizationPolicyAdmin(TenantAdmin):
    list_display = ("organization", "mfa_required", "password_min_length", "digest_frequency", "updated_at")
    list_filter = ("mfa_required", "digest_frequency")
    search_fields = ("organization__name",)
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(Department)
class DepartmentAdmin(TenantAdmin):
    list_display = ("organization", "name", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("organization__name", "name")
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(DepartmentMember)
class DepartmentMemberAdmin(TenantAdmin):
    list_display = ("department", "membership", "role", "created_at")
    list_filter = ("role",)
    search_fields = ("department__name", "membership__user__email", "membership__organization__name")
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(OrganizationTeam)
class OrganizationTeamAdmin(TenantAdmin):
    list_display = ("organization", "name", "team_type", "status", "manager", "created_at")
    list_filter = ("team_type", "status")
    search_fields = ("organization__name", "name", "manager__user__email")
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(TeamMember)
class TeamMemberAdmin(TenantAdmin):
    list_display = ("team", "membership", "role", "created_at")
    list_filter = ("role",)
    search_fields = ("team__name", "membership__user__email", "membership__organization__name")
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(Cohort)
class CohortAdmin(TenantAdmin):
    list_display = ("organization", "name", "program", "graduation_year", "status", "created_at")
    list_filter = ("status", "graduation_year")
    search_fields = ("organization__name", "name", "program", "batch")
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(CohortMember)
class CohortMemberAdmin(TenantAdmin):
    list_display = ("cohort", "membership", "role", "created_at")
    list_filter = ("role",)
    search_fields = ("cohort__name", "membership__user__email", "membership__organization__name")
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(BulkImportJob)
class BulkImportJobAdmin(TenantAdmin):
    # Files and row data must go through the current-authority, redacted API.
    exclude = ("source_content", "summary_file", "error_file", "preview_rows",
               "validation_errors", "error_report", "partial_success_report", "failure_reason")
    list_display = ("organization", "import_type", "status", "progress_percentage", "success_count", "error_count", "created_by", "created_at")
    list_filter = ("import_type", "status")
    search_fields = ("organization__name", "source_filename", "created_by__email")
    readonly_fields = ("id", "required_columns", "created_at", "updated_at", "started_at", "completed_at", "failed_at")


@admin.register(DataExportJob)
class DataExportJobAdmin(TenantAdmin):
    exclude = ("file", "metadata", "last_error", "failure_reason")
    list_display = ("organization", "export_type", "file_format", "row_count", "status", "progress_percentage", "download_count", "legal_hold", "created_by", "created_at", "completed_at", "expires_at")
    list_filter = ("export_type", "file_format", "status", "legal_hold")
    search_fields = ("organization__name", "created_by__email")
    readonly_fields = ("id", "file_name", "content_type", "file_size", "last_error", "created_at", "updated_at", "completed_at", "failed_at", "file_deleted_at")


@admin.register(EnterpriseReportJob)
class EnterpriseReportJobAdmin(TenantAdmin):
    list_display = ("organization", "report_type", "status", "progress_percentage", "created_by", "created_at", "completed_at")
    list_filter = ("report_type", "status")
    search_fields = ("organization__name", "created_by__email")
    readonly_fields = ("id", "failure_reason", "created_at", "updated_at", "started_at", "completed_at", "failed_at")


@admin.register(EnterpriseWorkerStatus)
class EnterpriseWorkerStatusAdmin(TenantAdmin):
    list_display = ("worker_key", "organization", "last_heartbeat_at", "last_successful_run_at", "last_failed_run_at", "failure_count", "stuck_job_count")
    list_filter = ("worker_key",)
    search_fields = ("worker_key", "organization__name")
    readonly_fields = ("id", "created_at", "updated_at")
