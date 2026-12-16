from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.db.models import Q

from common.entitlements import EntitlementService
from common.permission_service import ORGANIZATION_ADMIN_ROLES, RECRUITER_ROLES, PermissionService
from .models import (
    ApplicationActivity,
    ApplicationAttachment,
    ApplicationNote,
    ApplicationTimeline,
    Interview,
    InterviewFeedback,
    InterviewParticipant,
    InterviewScorecard,
    JobAlert,
    JobApplication,
    JobListing,
    RecentlyViewedJob,
    RecruiterWaitlist,
    SavedJob,
    SavedJobCollection,
    SavedCandidate,
    TalentPool,
)


@admin.register(JobListing)
class JobListingAdmin(admin.ModelAdmin):
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        organizations = request.user.organization_memberships.filter(
            status="active", role__in=RECRUITER_ROLES | ORGANIZATION_ADMIN_ROLES
        ).values("organization_id")
        return qs.filter(Q(organization__isnull=True) | Q(organization_id__in=organizations))

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        return [*fields, "organization"] if obj else fields

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "organization":
            kwargs["queryset"] = db_field.remote_field.model.objects.filter(
                memberships__user=request.user, memberships__status="active",
                memberships__role__in=RECRUITER_ROLES | ORGANIZATION_ADMIN_ROLES,
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def save_model(self, request, obj, form, change):
        if obj.organization_id:
            if not PermissionService.can_manage_job(request.user, obj):
                raise PermissionDenied
            if (not change or ("is_active" in form.changed_data and obj.is_active)) and not EntitlementService.can_post_job(request.user, obj.organization):
                raise PermissionDenied
        super().save_model(request, obj, form, change)

    list_display = ["title", "company_name", "job_type", "experience_level", "location", "is_active", "created_at"]
    list_filter = ["job_type", "experience_level", "is_active"]
    search_fields = ["title", "company_name", "description"]
    raw_id_fields = ["required_track", "posted_by"]
    readonly_fields = ["id", "views_count", "created_at", "updated_at"]


@admin.register(RecruiterWaitlist)
class RecruiterWaitlistAdmin(admin.ModelAdmin):
    list_display = ["full_name", "company_name", "email", "monthly_hires", "contacted", "created_at"]
    list_filter = ["contacted", "company_size", "monthly_hires"]
    search_fields = ["email", "company_name", "full_name"]
    actions = ["mark_contacted"]

    def mark_contacted(self, request, queryset):
        queryset.update(contacted=True)
    mark_contacted.short_description = "Mark selected as contacted"


@admin.register(JobApplication)
class JobApplicationAdmin(admin.ModelAdmin):
    list_display = ["job", "candidate", "organization", "stage", "is_archived", "created_at"]
    list_filter = ["stage", "is_archived", "organization"]
    search_fields = ["candidate__email", "candidate__full_name", "job__title"]
    raw_id_fields = ["job", "candidate", "organization", "assigned_recruiter", "hiring_manager"]
    readonly_fields = ["id", "created_at", "updated_at", "withdrawn_at", "deleted_at"]


@admin.register(ApplicationTimeline)
class ApplicationTimelineAdmin(admin.ModelAdmin):
    list_display = ["application", "event_type", "from_stage", "to_stage", "actor", "created_at"]
    list_filter = ["event_type", "to_stage"]
    raw_id_fields = ["application", "actor"]
    readonly_fields = ["id", "created_at", "updated_at"]


@admin.register(ApplicationNote)
class ApplicationNoteAdmin(admin.ModelAdmin):
    list_display = ["application", "author", "is_internal", "created_at"]
    list_filter = ["is_internal"]
    raw_id_fields = ["application", "author"]


admin.site.register(ApplicationAttachment)
admin.site.register(ApplicationActivity)
admin.site.register(SavedJobCollection)
admin.site.register(SavedJob)
admin.site.register(RecentlyViewedJob)
admin.site.register(JobAlert)
admin.site.register(TalentPool)
admin.site.register(SavedCandidate)
admin.site.register(Interview)
admin.site.register(InterviewParticipant)
admin.site.register(InterviewFeedback)
admin.site.register(InterviewScorecard)
