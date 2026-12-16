"""Request-local projections of the existing domain authorities, never a grant."""
import re
from functools import cached_property
from itertools import islice
from uuid import UUID

from django.utils import timezone
from rest_framework.exceptions import ValidationError

from common.entitlements import EntitlementService
from common.permission_service import PermissionService
from .lesson_templates import LEARNER_PATH, TEACHER_PATH, LESSON_KEYS
from .models import (NotificationCategory as C, NotificationPreference,
                     NotificationType as T, TEACHER_MAIL_TYPES)

CONTEXTS = ("account", "learning", "language", "career", "recruitment",
            "organization", "staff", "department", "platform")
APPLICATION = {T.APPLICATION_RECEIVED, T.APPLICATION_STAGE_CHANGED, T.OFFER_SENT,
               T.OFFER_ACCEPTED, T.OFFER_DECLINED, T.INTERVIEW_SCHEDULED, T.INTERVIEW_UPDATED}
REVIEW = {T.ACADEMIC_REVIEW_ASSIGNED, T.ACADEMIC_REVIEW_DUE_SOON,
          T.ACADEMIC_REVIEW_OVERDUE, T.ACADEMIC_INSTRUCTOR_RESPONDED}
AUTHOR = {T.ACADEMIC_CHANGES_REQUESTED, T.ACADEMIC_CONTENT_RESUBMITTED,
          T.ACADEMIC_CONTENT_APPROVED, T.ACADEMIC_CONTENT_REJECTED, T.PUBLICATION_BLOCKED}
LESSON = re.compile(r"(/language-learning/lessons|/instructor/language-teaching/lessons)/([0-9a-f-]+)(/materials#(?:feedback|homework-[0-9a-f-]+))?")


def identity(value):
    try:
        return UUID(str(value))
    except ValueError:
        return None


def selected(request):
    context = request.query_params.get("context", "all")
    if context not in (*CONTEXTS, "all"):
        raise ValidationError({"context": "Choose a notification view."})
    return context


class Inbox:
    """One actor, one operation. No authority or response cached between requests."""

    def __init__(self, user, *, account_only=False):
        self.user = user
        self._bindings = {}
        self.account_only = account_only

    @classmethod
    def for_session(cls, user):
        # Do not change notification generation or background delivery decisions.
        from common.core_security import held, privileged
        return cls(user, account_only=held() and privileged(user))

    @cached_property
    def muted(self):
        return set(NotificationPreference.objects.filter(user=self.user, in_app_enabled=False)
                   .exclude(category=C.SECURITY).values_list("category", flat=True))

    @cached_property
    def offers(self):
        from apps.users.staff_access import pending_invitations
        return {str(pk): str(version) for pk, version in
                pending_invitations(self.user).values_list("pk", "version")}

    def project(self, note, *, email=False):
        if not self.user.is_active or note.recipient_id != self.user.pk:
            return None
        if self.account_only and note.notification_type != T.WELCOME:
            return None
        if not email and (note.category in self.muted or note.payload.get("in_app_suppressed")):
            return None
        return self.resolve(note)

    def rows(self, *, unread=False, context="all"):
        from .models import Notification
        from apps.profiles.lesson_management import scope
        rows = Notification.objects.filter(recipient=self.user).exclude(category__in=self.muted)
        # Restrict before counting and before any legacy unavailable-item fallback.
        if self.account_only:
            rows = rows.filter(notification_type=T.WELCOME)
        # Cheap candidate selection only. In particular an interview can belong to
        # either side, so the policy below still decides which workspace sees it.
        groups = {
            "account": ("", T.WELCOME),
            "learning": (*AUTHOR, *REVIEW, T.CERTIFICATE_ISSUED, T.TRACK_STAGE_ADVANCED,
                         T.QUIZ_PASSED, T.DISCUSSION_REPLY),
            "language": (*TEACHER_MAIL_TYPES, T.TRIAL_LESSON_ACTIVITY, T.ENGLISH_MESSAGE,
                         T.LESSON_LEARNING_UPDATE),
            "career": (*APPLICATION, T.NEW_JOB_MATCH),
            "recruitment": (T.APPLICATION_RECEIVED, T.INTERVIEW_SCHEDULED, T.INTERVIEW_UPDATED),
            "organization": (T.RECRUITER_INVITED, T.ORGANIZATION_INVITATION_ACCEPTED),
            "staff": (T.STAFF_APPOINTMENT_INVITATION,),
        }
        if context != "all":
            rows = rows.filter(notification_type__in=groups.get(context, ()))
        if unread:
            rows = rows.filter(is_read=False)
        stream = rows.order_by("-created_at", "-pk").iterator(chunk_size=100)
        while batch := list(islice(stream, 100)):
            applications = {identity(row.payload.get("application_id")) for row in batch
                            if row.notification_type in APPLICATION}
            if applications:
                from apps.jobs.models import JobApplication
                found = JobApplication.objects.select_related("job", "organization").in_bulk(applications - {None})
                for pk in applications:
                    self._bindings["application", pk] = found.get(pk)
            if self.user.role in ("student", "instructor"):
                ids = {identity(m[2]) for row in batch if (m := LESSON.fullmatch(row.action_url))}
                if ids:
                    owned = set(scope(self.user).filter(pk__in=ids).values_list("pk", flat=True))
                    for pk in ids:
                        self._bindings["lesson", self.user.pk, pk] = pk in owned
            for row in batch:
                result = self.project(row)
                if result:
                    row.context, row.action_url = result
                elif not unread and row.notification_type == T.STAFF_APPOINTMENT_INVITATION:
                    # Never associate a legacy (unbound) notice with another live offer.
                    row.context, row.action_url = "staff", ""
                    row.title = "Invitation no longer actionable"
                    row.body = "Check your account menu for any current invitations."
                    row.is_read, row.unavailable = True, True
                elif (not unread and row.notification_type == T.TRIAL_LESSON_ACTIVITY
                      and not row.event_key and not row.payload and row.title == "Trial lesson confirmed"):
                    # Legacy display contract: only the generic title survives missing access.
                    row.context, row.action_url, row.body = "language", "", "Lesson unavailable."
                    row.is_read, row.unavailable = True, True
                else:
                    continue
                if context in ("all", row.context):
                    yield row

    def resolve(self, note):
        """Return context and reconstructed safe destination, or deny. No raw URL fallback."""
        u, kind, data = self.user, note.notification_type, note.payload
        if kind == T.STAFF_APPOINTMENT_INVITATION:
            ref = data.get("appointment_id")
            if ref and self.offers.get(str(ref)) == str(data.get("version")):
                return "staff", "/staff/invitations"
            return None
        if kind in ("", T.WELCOME):
            return "account", "/tracks" if kind == T.WELCOME and u.role != "internal" else ""
        if kind in REVIEW:
            from apps.courses.services import AcademicReviewAssignmentService
            from apps.users.internal_access import internal_reviewer
            if (u.role != "internal" or internal_reviewer(u)) and PermissionService.is_academic_reviewer(u):
                rows = AcademicReviewAssignmentService.queue_for(u)
                if rows.filter(pk=identity(data.get("assignment_id")), assigned_reviewer=u,
                               completed_at=None, course__deleted_at=None, lesson__deleted_at=None).exists():
                    return "learning", "/reviewer/queue"
            return None
        if u.role == "internal":
            return None
        if kind in AUTHOR:
            from apps.courses.models import Course
            pk = identity(data.get("course_id"))
            if u.role == "instructor" and Course.objects.filter(pk=pk, instructor=u, deleted_at=None).exists():
                return "learning", f"/instructor/courses/{pk}/review"
        if kind == T.QUIZ_PASSED:
            from apps.courses.models import Enrollment
            if Enrollment.objects.filter(user=u, course_id=identity(data.get("course_id")),
                                         status__in=("active", "completed"), course__deleted_at=None).exists():
                return "learning", "/certificates"
        if kind == T.CERTIFICATE_ISSUED:
            from apps.certificates.models import Certificate
            if data.get("cert_number") and Certificate.objects.filter(
                    user=u, cert_number=data["cert_number"], is_revoked=False).exists():
                return "learning", "/certificates"
        if kind == T.TRACK_STAGE_ADVANCED:
            from apps.tracks.models import UserTrackEnrollment
            track = UserTrackEnrollment.objects.filter(user=u, track_id=identity(data.get("track_id")),
                                                        track__is_active=True).select_related("track").first()
            if track:
                return "learning", f"/tracks/{track.track.slug}"
        if kind == T.DISCUSSION_REPLY:
            from apps.community.models import DiscussionThread
            thread = DiscussionThread.objects.filter(pk=identity(data.get("thread_id")), author=u, deleted_at=None,
                lesson__deleted_at=None, lesson__course__deleted_at=None).select_related("lesson__course").first()
            if thread and PermissionService.can_access_lesson(u, thread.lesson):
                return "learning", f"/learn/{thread.lesson.course.slug}/{thread.lesson_id}"
        if kind in TEACHER_MAIL_TYPES:
            from apps.profiles.models import LanguageTeachingOffer
            from .teacher_receipts import WORKSPACE
            parts = (note.event_key or "").split(":")
            if len(parts) == 3 and u.role == "instructor" and LanguageTeachingOffer.objects.filter(
                    pk=identity(parts[1]), instructor__user=u).exists():
                return "language", WORKSPACE
        if kind == T.ENGLISH_MESSAGE:
            from apps.profiles.english_chat import enabled, threads, path
            if enabled() and u.role in ("student", "instructor"):
                thread = threads(u).filter(pk=identity(note.action_url.rsplit("/", 1)[-1])).first()
                if thread:
                    return "language", path(thread)
        if kind == T.LESSON_LEARNING_UPDATE and (note.event_key or "").startswith("english-study:"):
            from apps.profiles.education_models import StudySequence
            from apps.profiles.english_study import demo
            if u.role == "student" and note.action_url in (
                "/language-learning/plan", "/language-learning/continue",
                "/language-learning/progress?view=homework", "/language-learning/progress?view=homework&demo=1"
            ) and StudySequence.objects.filter(pk=identity(note.event_key.split(":")[1]), learner=u,
                                               local_qa=demo(), weekly_targets__reminders=True).exists():
                return "language", note.action_url
        if kind in (T.TRIAL_LESSON_ACTIVITY, T.LESSON_LEARNING_UPDATE):
            match = LESSON.fullmatch(note.action_url)
            if match and self.lesson(match, u):
                return "language", match.string
        if kind in APPLICATION:
            return self.application(note)
        if kind == T.NEW_JOB_MATCH:
            from apps.jobs.models import JobAlert, JobListing
            job = identity(data.get("job_id"))
            if JobAlert.objects.filter(pk=identity(data.get("alert_id")), user=u, is_active=True).exists() and (
                    JobListing.open_listings().filter(pk=job).exists()):
                return "career", f"/jobs/{job}"
        if kind in (T.RECRUITER_INVITED, T.ORGANIZATION_INVITATION_ACCEPTED):
            return self.organization(note)
        return None

    def lesson(self, match, user):
        from apps.profiles.lesson_management import scope
        pk = identity(match[2])
        if not pk or user.role not in ("student", "instructor") or match[1] != (TEACHER_PATH if user.role == "instructor" else LEARNER_PATH):
            return False
        key = ("lesson", user.pk, pk)
        if key not in self._bindings:
            self._bindings[key] = scope(user).filter(pk=pk).exists()
        return self._bindings[key]

    def application(self, note):
        from apps.jobs.models import JobApplication
        from apps.organizations.models import OrganizationRole
        u, data, kind = self.user, note.payload, note.notification_type
        pk = identity(data.get("application_id"))
        key = ("application", pk)
        if key not in self._bindings:
            self._bindings[key] = JobApplication.objects.select_related("job", "organization").filter(pk=pk).first()
        app = self._bindings[key]
        if not app or not app.job_id or app.organization_id != app.job.organization_id:
            return None
        if data.get("job_id") and identity(data["job_id"]) != app.job_id:
            return None
        interview = kind in (T.INTERVIEW_SCHEDULED, T.INTERVIEW_UPDATED)
        if interview and not app.interviews.filter(pk=identity(data.get("interview_id")),
                                                   organization_id=app.organization_id).exists():
            return None
        recruiter = kind == T.APPLICATION_RECEIVED or (interview and note.action_url.startswith("/recruiter/"))
        if not recruiter:
            if app.candidate_id == u.pk:
                return "career", "/applications"
            return None
        org = app.organization
        if not org or (interview and app.assigned_recruiter_id != u.pk):
            return None
        if not interview and not org.memberships.filter(user=u, status="active", role__in=(
                OrganizationRole.RECRUITER, OrganizationRole.COMPANY_ADMIN)).exists():
            return None
        if EntitlementService.can_search_candidates(u, organization=org) and PermissionService.can_manage_application(u, app):
            return "recruitment", f"/recruiter/applications/{app.pk}?org={org.pk}"
        return None

    def organization(self, note):
        from apps.organizations.models import OrganizationInvitation, OrganizationRole
        from common.permission_service import ENTERPRISE_REPORT_ROLES
        u, data = self.user, note.payload
        org = identity(data.get("organization_id"))
        invites = OrganizationInvitation.objects.select_related("invited_by", "organization").filter(organization_id=org)
        if note.notification_type == T.RECRUITER_INVITED:
            row = invites.filter(pk=identity(data.get("invitation_id")), email__iexact=u.email,
                role=OrganizationRole.RECRUITER, accepted_at=None, revoked_at=None,
                expires_at__gt=timezone.now(), invited_by__is_active=True).exclude(invited_by=u).first()
            if row and row.invited_by.role != "internal" and PermissionService.can_invite_organization_member(
                    row.invited_by, row.organization, row.role) and EntitlementService.can_invite_recruiter(
                    row.invited_by, row.organization):
                # An organization invite needs the original secret, never embed it in the bell.
                return "organization", ""
        else:
            from apps.organizations.models import OrganizationMembership
            member = OrganizationMembership.objects.filter(pk=identity(data.get("membership_id")),
                organization_id=org, status="active").select_related("organization").first()
            if not member:
                return None
            if data.get("invitation_id"):
                invites = invites.filter(pk=identity(data["invitation_id"]))
            if invites.filter(invited_by=u, accepted_by_id=member.user_id, role=member.role,
                              accepted_at__isnull=False).exists() and PermissionService.can_invite_organization_member(
                                  u, member.organization, member.role):
                can_open = PermissionService.is_platform_admin(u) or PermissionService.has_org_role(
                    u, member.organization, ENTERPRISE_REPORT_ROLES)
                return "organization", f"/organization/dashboard?org={org}" if can_open else ""
        return None

    def mail_allowed(self, note, template):
        if not note or not self.user.is_active:
            return False
        if self.account_only:
            return note.recipient_id == self.user.pk and (
                (template == "security_notification" and note.category == C.SECURITY and standalone(note))
                or self.project(note, email=True) is not None
            )
        if template in LESSON_KEYS:
            match = LESSON.fullmatch(note.action_url)
            if not match or note.notification_type != T.TRIAL_LESSON_ACTIVITY:
                return False
            participant = note.payload.get("participants", {}).get(str(self.user.pk), {})
            if self.user.pk != note.recipient_id and template not in ("english_trial_confirmed", "english_trial_expired"):
                return False
            # The second participant receives mail, never the other person's bell record.
            path = participant.get("path")
            return path in (LEARNER_PATH, TEACHER_PATH) and self.lesson(
                LESSON.fullmatch(f"{path}/{match[2]}"), self.user)
        if note.recipient_id != self.user.pk:
            return False
        if standalone(note):
            return self.user.role != "internal" or template == "security_notification"
        return self.project(note, email=True) is not None


def standalone(note):
    # Legacy account-only mail has no resource destination or object identifier.
    if note.action_url or set(note.payload) - {"category", "template_key", "in_app_suppressed"}:
        return False
    return (note.notification_type == T.NEW_JOB_MATCH or
            (note.category == C.SECURITY and note.payload.get("template_key") == "security_notification"
             and note.notification_type == T.APPLICATION_STAGE_CHANGED))
