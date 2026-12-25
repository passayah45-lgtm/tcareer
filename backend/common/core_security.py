"""Temporary production restrictions. These checks can only remove access."""
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.http import JsonResponse
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, SAFE_METHODS


def held():
    return getattr(settings, "CORE_PRIVILEGE_HOLD", False)


def privileged(user):
    # Query grants on every authenticated request, never trust role claims in a token.
    from apps.users.staff_access import protected_accounts

    return (
        user.role in {"finance_admin", "content_moderator", "internal", "company_admin", "university_admin"}
        or protected_accounts().filter(pk=user.pk).exists()
        or user.user_permissions.exclude(content_type__app_label="courses", codename="participate_as_learner").exists()
        or user.groups.exists()
        or getattr(getattr(user, "academic_reviewer_profile", None), "is_active", False)
    )


# Resolved endpoints, not client paths. Normal permissions still run, including
# the stricter internal-account boundary, enrollment, ownership and attempt limits.
PERSONAL = frozenset({
    "account-workspaces", "users:me", "users:update-profile", "users:logout",
    "users:token-refresh", "users:privacy-settings", "users:change-password",
    "notifications:list", "notifications:preferences", "notifications:delivery-history",
    "notifications:read-all", "notifications:read", "notifications:unsubscribe",
    "notifications:resubscribe",
    "users:resend-verification", "profiles:learner-language",
    "certificates:my-certificates", "courses:course-detail", "courses:course-list",
    "courses:lesson-list", "courses:lesson-detail", "courses:enroll",
    "courses:my-enrollments", "courses:course-progress", "courses:update-progress",
    "courses:complete-text-lesson", "courses:submit-rating", "courses:course-ratings",
    "assessments:start", "assessments:questions", "assessments:submit-quiz",
    "assessments:attempt-history", "assessments:can-attempt",
})


def limited_session(request, session):
    user, _ = session
    if not privileged(user):
        return session
    match = request.resolver_match
    if match and match.view_name in PERSONAL:
        return session
    if match and match.view_name == "users:held-enrollment" and request.method == "POST":
        from apps.users.held_api import EnrollmentView, eligible
        if type(request.parser_context["view"]) is EnrollmentView and eligible(user):
            return session
    from apps.profiles import english_urls as lesson
    from apps.profiles.learning_languages import Languages, LanguagePlan
    view = request.parser_context["view"]
    if type(view) in (
        Languages, LanguagePlan, lesson.Catalogue, lesson.Practice, lesson.Plan,
        lesson.Development, lesson.Recall, lesson.WordCollection, lesson.WeekDetail,
        lesson.LearningProgress, lesson.LearningDashboard, lesson.professional.Catalogue,
        lesson.Attempts, lesson.SubmitAttempt, lesson.DisplayPreference, lesson.Teachers,
        lesson.Options, lesson.PublicAvailability, lesson.PublicReviews,
        lesson.academics.Library, lesson.academics.Attachment, lesson.academics.AttemptAudio,
        lesson.Lessons, lesson.LessonAction, lesson.BookingRequest, lesson.LessonReport,
        lesson.FeedbackViewed, lesson.HomeworkList, lesson.HomeworkDetail, lesson.FactualReport,
        lesson.ChatAvailability, lesson.ChatStart, lesson.ChatInbox, lesson.ChatThread, lesson.ChatRead,
    ):
        return session
    if request.method in SAFE_METHODS and AllowAny in view.permission_classes:
        return None
    raise PermissionDenied("Staff access is temporarily unavailable pending additional verification.")


class AdminHold:
    """Django admin uses cookies, not the API token authenticator."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        if held() and "admin" in request.resolver_match.namespaces:
            return JsonResponse({"detail": "Administrative access is temporarily unavailable."}, status=403)


def check_runtime_role(sender, connection, **kwargs):
    try:
        verify_database_identity(connection)
    except Exception:
        # A signal error must not leave a usable persistent connection.
        connection.close()
        raise


def verify_database_identity(connection):
    # Check the actual server identity, not the username encoded in the URL.
    if connection.vendor != "postgresql":
        raise ImproperlyConfigured("Production requires PostgreSQL.")
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT session_user = current_user AND current_user = 'tcareer_core_runtime'
                AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
                AND NOT has_database_privilege(current_database(), 'CREATE')
                AND NOT has_schema_privilege('public', 'CREATE')
                AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member=r.oid)
                AND NOT EXISTS (SELECT FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                                WHERE n.nspname='public' AND c.relowner=r.oid)
                AND NOT has_table_privilege('public.django_migrations', 'INSERT,UPDATE,DELETE,TRUNCATE')
            FROM pg_roles r WHERE rolname=current_user
        """)
        if cursor.fetchone() != (True,):
            raise ImproperlyConfigured("A dedicated non-owner application database login is required.")
