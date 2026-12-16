from apps.users.models import UserRole
from common.core_security import held

PRIVILEGED_PLATFORM_ROLES = {
    UserRole.ADMIN,
    UserRole.PLATFORM_ADMIN,
    UserRole.SUPER_ADMIN,
}

ORGANIZATION_ADMIN_ROLES = {"company_admin", "university_admin", "platform_admin", "super_admin"}
RECRUITER_ROLES = {"recruiter", "company_admin"}
ENTERPRISE_REPORT_ROLES = ORGANIZATION_ADMIN_ROLES | {"report_viewer", "export_manager"}
ENTERPRISE_EXPORT_ROLES = ORGANIZATION_ADMIN_ROLES | {"export_manager"}


class PermissionService:
    @staticmethod
    def explicitly_granted(user, permission):
        """Check actual Django grants, not a generic superuser shortcut or cached grant."""
        if not user or not user.is_authenticated or not user.is_active:
            return False
        app, code = permission.split(".", 1)
        lookup = {"content_type__app_label": app, "codename": code}
        return (user.user_permissions.filter(**lookup).exists() or
                user.groups.filter(permissions__content_type__app_label=app,
                                   permissions__codename=code).exists())

    @staticmethod
    def can_participate_as_learner(user):
        return bool(user and user.is_authenticated and user.is_active and (
            user.role == UserRole.STUDENT or
            PermissionService.explicitly_granted(user, "courses.participate_as_learner")
        ))

    @staticmethod
    def editorial_scopes(user, *, legacy_only=False):
        from apps.users.staff_access import editorial_scopes
        return editorial_scopes(user, legacy_only=legacy_only)

    @staticmethod
    def is_platform_admin(user) -> bool:
        return bool(
            not held()
            and user
            and user.is_authenticated
            and (user.is_superuser or user.role in PRIVILEGED_PLATFORM_ROLES)
        )

    @staticmethod
    def has_org_role(user, organization, roles: set[str]) -> bool:
        if not user or not user.is_authenticated or organization is None:
            return False
        return user.organization_memberships.filter(
            organization=organization,
            role__in=roles,
            status="active",
        ).exists()

    @staticmethod
    def can_manage_organization(user, organization) -> bool:
        if PermissionService.is_platform_admin(user):
            return True
        return PermissionService.has_org_role(
            user,
            organization,
            ORGANIZATION_ADMIN_ROLES,
        )

    @staticmethod
    def can_view_enterprise_reports(user, organization) -> bool:
        if PermissionService.is_platform_admin(user):
            return True
        return PermissionService.has_org_role(user, organization, ENTERPRISE_REPORT_ROLES)

    @staticmethod
    def can_create_enterprise_export(user, organization, export_type: str = "") -> bool:
        if PermissionService.is_platform_admin(user):
            return True
        if export_type == "audit_logs":
            return PermissionService.has_org_role(
                user, organization, {"export_manager", "platform_admin", "super_admin"}
            )
        return PermissionService.has_org_role(user, organization, ENTERPRISE_EXPORT_ROLES)

    @staticmethod
    def _assigned_manager(user, target, role):
        if not user or not user.is_authenticated or not user.is_active:
            return False
        # The role and object assignment must belong to the same active membership.
        return target.members.filter(
            membership__user=user, membership__organization=target.organization,
            membership__status="active", membership__role=role, role__in={"manager", "admin"},
        ).exists()

    @staticmethod
    def can_manage_department(user, department) -> bool:
        if PermissionService.can_manage_organization(user, department.organization):
            return True
        return PermissionService._assigned_manager(user, department, "department_manager")

    @staticmethod
    def can_manage_team(user, team) -> bool:
        if PermissionService.can_manage_organization(user, team.organization):
            return True
        return PermissionService._assigned_manager(user, team, "team_manager")

    @staticmethod
    def can_manage_cohort(user, cohort) -> bool:
        if PermissionService.can_manage_organization(user, cohort.organization):
            return True
        return PermissionService._assigned_manager(user, cohort, "cohort_manager")

    @staticmethod
    def can_view_organization(user, organization) -> bool:
        if (
            bool(user and user.is_authenticated)
            and getattr(organization, "created_by_id", None) == user.id
        ):
            return True
        if PermissionService.can_manage_organization(user, organization):
            return True
        return PermissionService.has_org_role(
            user,
            organization,
            {
                "student",
                "instructor",
                "mentor",
                "recruiter",
                "content_moderator",
                "finance_admin",
            },
        )

    @staticmethod
    def can_invite_organization_member(user, organization, role: str) -> bool:
        if PermissionService.is_platform_admin(user):
            return True
        if role in {"platform_admin", "super_admin"}:
            return False
        return PermissionService.can_manage_organization(user, organization)

    @staticmethod
    def can_manage_organization_membership(user, membership) -> bool:
        return PermissionService.can_manage_organization(user, membership.organization)

    @staticmethod
    def can_publish_course(user, course) -> bool:
        return PermissionService.is_platform_admin(user) or course.instructor_id == user.id

    @staticmethod
    def is_academic_admin(user) -> bool:
        return bool(
            user
            and user.is_authenticated
            and (
                user.is_superuser
                or user.role in {UserRole.ADMIN, UserRole.PLATFORM_ADMIN, UserRole.SUPER_ADMIN}
            )
        )

    @staticmethod
    def is_academic_reviewer(user) -> bool:
        if not user or not user.is_authenticated or not user.is_active:
            return False
        if PermissionService.is_academic_admin(user):
            return True
        profile = getattr(user, "academic_reviewer_profile", None)
        if not profile or not profile.is_active:
            return False
        if profile.organization_id:
            return user.organization_memberships.filter(
                organization_id=profile.organization_id, status="active"
            ).exists()
        return profile.reviewer_role != "organization_academic_reviewer"

    @staticmethod
    def can_assign_academic_review(user, course=None, organization=None) -> bool:
        if not user or not user.is_authenticated or not user.is_active:
            return False
        if PermissionService.is_academic_admin(user):
            return True
        if not user or not user.is_authenticated:
            return False
        from apps.courses.models import AcademicReviewerProfile
        profile = AcademicReviewerProfile.objects.filter(user=user, is_active=True, user__is_active=True).first()
        if not profile:
            return False
        if profile.reviewer_role == "lead_reviewer":
            if profile.organization_id:
                return profile.organization_id == getattr(organization, "id", None) and user.organization_memberships.filter(
                    organization=organization, status="active"
                ).exists()
            return True
        return False

    @staticmethod
    def can_view_academic_assignment(user, assignment) -> bool:
        if PermissionService.is_academic_admin(user):
            return True
        if not user or not user.is_authenticated:
            return False
        if assignment.assigned_reviewer_id == user.id:
            return True
        if assignment.course_id and assignment.course.instructor_id == user.id:
            return True
        profile = getattr(user, "academic_reviewer_profile", None)
        if not profile or not profile.is_active:
            return False
        if profile.reviewer_role in {"lead_reviewer", "platform_academic_reviewer"}:
            if profile.organization_id and assignment.organization_id:
                return profile.organization_id == assignment.organization_id
            return profile.reviewer_role == "platform_academic_reviewer"
        return False

    @staticmethod
    def can_decide_academic_review(user, assignment) -> bool:
        from apps.courses.models import AcademicReviewerProfile, ContentReviewStatus

        if not user or not user.is_authenticated or not user.is_active or assignment.assigned_reviewer_id != user.pk:
            return False
        if assignment.completed_at or assignment.review_status not in {
            ContentReviewStatus.NEEDS_REVIEW, ContentReviewStatus.UNDER_REVIEW, ContentReviewStatus.CHANGES_REQUESTED
        }:
            return False
        if assignment.course_id and (assignment.course.instructor_id == user.pk or assignment.course.deleted_at):
            return False
        profile = AcademicReviewerProfile.objects.filter(user=user, is_active=True, user__is_active=True).first()
        if not profile or (profile.organization_id and profile.organization_id != assignment.organization_id):
            return False
        if profile.reviewer_role == "organization_academic_reviewer" and not profile.organization_id:
            return False
        if assignment.organization_id and not user.organization_memberships.filter(
            organization_id=assignment.organization_id, status="active"
        ).exists():
            return False
        return not profile.subject_tags or assignment.subject.strip().casefold() in {
            str(tag).strip().casefold() for tag in profile.subject_tags
        }

    @staticmethod
    def can_access_lesson(user, lesson) -> bool:
        if PermissionService.is_platform_admin(user):
            return True
        course = lesson.course
        authenticated = bool(user and user.is_authenticated)
        if authenticated and course.instructor_id == user.id:
            return True
        if course.status != "published" or not lesson.is_published or course.deleted_at or lesson.deleted_at:
            return False
        if lesson.is_free_preview:
            return True
        return authenticated and course.enrollments.filter(user=user, status__in=("active", "completed")).exists()

    @staticmethod
    def can_manage_job(user, job) -> bool:
        if not user or not user.is_authenticated or not user.is_active:
            return False
        organization = getattr(job, "organization", None)
        if organization is not None:
            return PermissionService.has_org_role(user, organization, RECRUITER_ROLES | ORGANIZATION_ADMIN_ROLES)
        if PermissionService.is_platform_admin(user):
            return True
        if job.posted_by_id == user.id:
            return True
        return False

    @staticmethod
    def can_publish_job(user, job) -> bool:
        return PermissionService.can_manage_job(user, job)

    @staticmethod
    def can_manage_application(user, application) -> bool:
        if not user or not user.is_authenticated or not user.is_active:
            return False
        job_org = application.job.organization if application.job_id else None
        org = application.organization or job_org
        if org is not None:
            if job_org is not None and job_org.pk != org.pk:
                return False
            if user.pk in (application.assigned_recruiter_id, application.hiring_manager_id):
                return user.organization_memberships.filter(organization=org, status="active").exists()
            return PermissionService.has_org_role(user, org, RECRUITER_ROLES | ORGANIZATION_ADMIN_ROLES)
        if PermissionService.is_platform_admin(user):
            return True
        if not user or not user.is_authenticated:
            return False
        if application.assigned_recruiter_id == user.id or application.hiring_manager_id == user.id:
            return True
        return PermissionService.has_org_role(user, application.organization, RECRUITER_ROLES)

    @staticmethod
    def can_view_application(user, application) -> bool:
        if PermissionService.can_manage_application(user, application):
            return True
        return bool(user and user.is_authenticated and application.candidate_id == user.id)

    @staticmethod
    def can_manage_interview(user, interview) -> bool:
        return PermissionService.can_manage_application(user, interview.application)

    @staticmethod
    def can_manage_company_profile(user, organization) -> bool:
        return PermissionService.can_manage_organization(user, organization)

    @staticmethod
    def can_view_private_user_asset(user, owner) -> bool:
        return bool(user and user.is_authenticated) and (
            PermissionService.is_platform_admin(user) or user.id == owner.id
        )

    @staticmethod
    def can_manage_portfolio(user, portfolio) -> bool:
        return PermissionService.can_view_private_user_asset(user, portfolio.user)

    @staticmethod
    def can_view_portfolio(user, portfolio) -> bool:
        if getattr(portfolio, "is_visible_publicly", False):
            return True
        return PermissionService.can_manage_portfolio(user, portfolio)

    @staticmethod
    def can_manage_resume(user, resume) -> bool:
        return PermissionService.can_view_private_user_asset(user, resume.user)

    @staticmethod
    def can_view_certificate(user, certificate) -> bool:
        if not getattr(certificate, "is_revoked", False):
            return True
        return PermissionService.can_view_private_user_asset(user, certificate.user)

    @staticmethod
    def can_manage_certificate(user, certificate) -> bool:
        return PermissionService.is_platform_admin(user) or (
            bool(user and user.is_authenticated)
            and getattr(certificate.course, "instructor_id", None) == user.id
        )

    @staticmethod
    def can_manage_verification(user) -> bool:
        return bool(user and user.is_authenticated and user.is_active and
                    user.groups.filter(name="verification_staff").exists())

    @staticmethod
    def can_view_verification_record(user, verification_record) -> bool:
        if PermissionService.can_manage_verification(user):
            return True
        return bool(
            user
            and user.is_authenticated
            and getattr(verification_record, "submitted_by_id", None) == user.id
        )

    @staticmethod
    def can_manage_payment(user, payment_subject) -> bool:
        owner = getattr(payment_subject, "user", None)
        return PermissionService.is_platform_admin(user) or (
            owner is not None and user and user.is_authenticated and owner.id == user.id
        )

    @staticmethod
    def can_manage_entitlement(user, entitlement_subject) -> bool:
        return PermissionService.can_manage_payment(user, entitlement_subject)
