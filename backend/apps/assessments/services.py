import hashlib
import json
import logging

from django.db import transaction
from django.utils import timezone

from apps.courses.models import Enrollment, EnrollmentStatus
from common.audit import AuditService
from common.exceptions import ConflictError, PermissionError, ServiceError
from common.permission_service import PermissionService

from .models import (
    CourseRating,
    QuestionReviewDecision,
    QuestionReviewStatus,
    QuizAttempt,
    QuizQuestion,
    QuizStart,
)

logger = logging.getLogger(__name__)

MAX_ATTEMPTS_PER_DAY = 3


class QuizService:
    @staticmethod
    def snapshot_digest(rule, threshold, questions):
        return hashlib.sha256(json.dumps([rule, threshold, questions], sort_keys=True).encode()).hexdigest()

    @staticmethod
    def grade_choices(questions, answers):
        correct = sum(1 for q in questions if answers.get(q["id"]) is not None
                      and int(answers[q["id"]]) == q["correct_index"])
        return correct, round((correct / len(questions)) * 100)

    @staticmethod
    def get_questions(course):
        """Return all questions for a course quiz in order."""
        return QuizQuestion.objects.filter(course=course).order_by("position")

    @staticmethod
    def get_certificate_questions(course):
        return QuizQuestion.objects.filter(
            course=course,
            review_status=QuestionReviewStatus.APPROVED,
            is_certificate_eligible=True,
        ).order_by("position")

    @staticmethod
    def has_certificate_safe_assessment(course) -> bool:
        return QuizService.get_certificate_questions(course).count() >= 5

    @staticmethod
    def can_attempt(enrollment):
        """
        Check if the student can take the quiz right now.
        Returns (allowed: bool, reason: str).
        """
        if (enrollment.status != EnrollmentStatus.ACTIVE or enrollment.course.status != "published"
                or enrollment.course.deleted_at or not enrollment.user.is_active):
            return False, "This quiz is not available for your enrollment."
        # Must have completed all lessons first
        # Exception: if no video lessons exist (text-only or demo course),
        # allow quiz without requiring lesson completion
        total = enrollment.course.lessons.filter(is_published=True, deleted_at=None).count()
        completed = enrollment.lesson_progress.filter(is_completed=True).count()
        has_video_lessons = enrollment.course.lessons.filter(
            lesson_type="video", is_published=True, deleted_at=None
        ).exists()

        if total > 0 and completed < total and has_video_lessons:
            remaining = total - completed
            return False, f"Complete all lessons first. {remaining} lesson(s) remaining."

        attempts_today = QuizAttempt.objects.filter(
            enrollment=enrollment, created_at__date=timezone.now().date()).count()

        if attempts_today >= MAX_ATTEMPTS_PER_DAY:
            return False, (
                f"You have used all {MAX_ATTEMPTS_PER_DAY} attempts for today. "
                "Try again tomorrow."
            )

        # Already passed - no need to retake
        if QuizAttempt.objects.filter(enrollment=enrollment, passed=True).exists():
            return False, "You have already passed this quiz."

        if (not QuizService.get_certificate_questions(enrollment.course).exists()
                and not QuizStart.objects.filter(enrollment=enrollment, quizattempt__isnull=True).exists()):
            return False, "There is no approved quiz available for this course yet."
        return True, ""

    @staticmethod
    @transaction.atomic
    def start(enrollment):
        enrollment = Enrollment.objects.select_for_update(of=("self",)).select_related("course", "user").get(pk=enrollment.pk)
        allowed, reason = QuizService.can_attempt(enrollment)
        if not allowed:
            raise PermissionError(reason)
        ordinal = enrollment.quiz_attempts.count() + 1
        existing = QuizStart.objects.filter(enrollment=enrollment, ordinal=ordinal).first()
        if existing:
            return existing
        questions = list(QuizService.get_certificate_questions(enrollment.course).order_by("position", "pk").values(
            "id", "position", "question_text", "options", "correct_index", "explanation"))
        if not questions:
            raise ServiceError("This course does not have an approved quiz yet.")
        for question in questions:
            question["id"] = str(question["id"])
        rule = "equal-weight-rounded-percentage-v1"
        threshold = enrollment.course.pass_threshold
        digest = QuizService.snapshot_digest(rule, threshold, questions)
        return QuizStart.objects.create(enrollment=enrollment, ordinal=ordinal, revision=digest,
            grading_rule=rule, pass_threshold=threshold, questions=questions)

    @staticmethod
    @transaction.atomic
    def submit_attempt(enrollment, answers: dict, start_id) -> QuizAttempt:
        """
        Grade a quiz attempt and return the QuizAttempt record.

        answers: dict mapping question_id (str UUID) to selected_index (int)
        """
        enrollment = Enrollment.objects.select_for_update(of=("self",)).select_related("course", "user").get(pk=enrollment.pk)
        start = QuizStart.objects.filter(enrollment=enrollment, pk=start_id).first()
        if not start:
            raise PermissionError("Please reopen your course quiz before submitting.")
        if (enrollment.status not in ("active", "completed") or enrollment.course.status != "published"
                or enrollment.course.deleted_at or not enrollment.user.is_active):
            raise PermissionError("This quiz is no longer available.")
        existing = QuizAttempt.objects.filter(start=start).first()
        if existing:
            if existing.answers == answers:
                return existing
            raise ConflictError("This quiz has already been submitted.")
        can_attempt, reason = QuizService.can_attempt(enrollment)
        if not can_attempt:
            raise ServiceError(reason)

        questions = start.questions
        if set(answers) - {q["id"] for q in questions}:
            raise ServiceError("Your answers do not match this quiz. Reopen it and try again.")
        total = len(questions)
        correct, percentage = QuizService.grade_choices(questions, answers)
        passed = percentage >= start.pass_threshold

        attempt = QuizAttempt.objects.create(
            enrollment=enrollment,
            start=start,
            answers=answers,
            score=correct,
            total_questions=total,
            percentage=percentage,
            passed=passed,
            attempt_number=start.ordinal,
        )

        if passed:
            logger.info(
                "Quiz passed: user=%s course=%s score=%s%%",
                enrollment.user.email,
                enrollment.course.title,
                percentage,
            )
            # Mark enrollment as completed and trigger certificate generation
            from django.utils import timezone as tz

            from apps.courses.models import EnrollmentStatus

            if enrollment.status != EnrollmentStatus.COMPLETED:
                enrollment.status = EnrollmentStatus.COMPLETED
                enrollment.completed_at = tz.now()
                enrollment.save(update_fields=["status", "completed_at", "updated_at"])
                logger.info(
                    "Enrollment completed via quiz pass: user=%s course=%s",
                    enrollment.user.email,
                    enrollment.course.title,
                )

            # Update career track progress if enrolled in a track
            try:
                from apps.tracks.models import UserTrackEnrollment

                track_enrollments = UserTrackEnrollment.objects.filter(user=enrollment.user)
                for te in track_enrollments:
                    course_ids = set(
                        te.track.track_courses.filter(is_required=True).values_list(
                            "course_id", flat=True
                        )
                    )
                    if enrollment.course.id in course_ids:
                        from apps.tracks.views import _update_enrollment_progress

                        _update_enrollment_progress(te)
            except Exception as e:
                logger.warning("Could not update track progress: %s", e)

            # Send quiz passed notification
            try:
                from apps.notifications.models import NotificationService

                NotificationService.quiz_passed(enrollment.user, enrollment.course, percentage, attempt.pk)
            except Exception as e:
                logger.warning("Could not send quiz notification: %s", e)

            # Trigger certificate generation
            from tasks.certificates import generate_certificate

            transaction.on_commit(lambda: generate_certificate.delay(str(enrollment.id)))

        return attempt

    @staticmethod
    def get_attempt_history(enrollment):
        return QuizAttempt.objects.filter(enrollment=enrollment).select_related("start").order_by("-created_at")


class RatingService:
    @staticmethod
    def create_rating(user, course, stars: int, review: str = "") -> CourseRating:
        """
        Submit a course rating. Only allowed after course completion.
        One rating per student per course.
        """
        if not 1 <= stars <= 5:
            raise ServiceError("Rating must be between 1 and 5 stars.")

        try:
            enrollment = Enrollment.objects.get(user=user, course=course)
        except Enrollment.DoesNotExist as exc:
            raise PermissionError("You must be enrolled in this course to rate it.") from exc

        if enrollment.status != EnrollmentStatus.COMPLETED:
            raise PermissionError("Complete the course before leaving a review.")

        if CourseRating.objects.filter(user=user, course=course).exists():
            raise ConflictError("You have already rated this course.")

        rating = CourseRating.objects.create(
            user=user,
            course=course,
            stars=stars,
            review=review.strip(),
        )
        logger.info(
            "Rating submitted: user=%s course=%s stars=%s",
            user.email,
            course.title,
            stars,
        )
        return rating

    @staticmethod
    def get_course_stats(course) -> dict:
        from django.db.models import Avg, Count

        result = CourseRating.objects.filter(course=course).aggregate(
            average=Avg("stars"),
            count=Count("id"),
        )
        return {
            "average": round(result["average"] or 0, 1),
            "count": result["count"] or 0,
        }


class QuizBuilderService:
    @staticmethod
    def bulk_create(course, questions_data, replace, instructor):
        import logging

        from django.db import transaction

        from common.exceptions import PermissionError, ServiceError

        from .models import QuizQuestion

        logger = logging.getLogger(__name__)

        if course.instructor != instructor:
            raise PermissionError("You do not own this course.")

        if replace and not questions_data:
            raise ServiceError("Cannot replace questions with an empty list.")

        with transaction.atomic():
            if replace:
                deleted_count = QuizQuestion.objects.filter(course=course).delete()[0]
                logger.info("Deleted %d questions from course %s", deleted_count, course.id)

            if replace:
                start_position = 0
            else:
                last = (
                    QuizQuestion.objects.filter(course=course)
                    .order_by("-position")
                    .values_list("position", flat=True)
                    .first()
                )
                start_position = (last + 10) if last is not None else 0

            all_default = all(q.get("position", 0) == 0 for q in questions_data)
            to_create = []
            for i, q_data in enumerate(questions_data):
                options = list(q_data["options"])
                while len(options) < 4:
                    options.append("Option " + str(len(options) + 1))
                position = (
                    start_position + (i * 10)
                    if all_default
                    else q_data.get("position", start_position + i * 10)
                )
                review_status = q_data.get("review_status", QuestionReviewStatus.REVIEW_REQUIRED)
                is_certificate_eligible = bool(q_data.get("is_certificate_eligible", False))
                if review_status != QuestionReviewStatus.APPROVED:
                    is_certificate_eligible = False
                to_create.append(
                    QuizQuestion(
                        course=course,
                        question_text=q_data["question_text"],
                        options=options,
                        correct_index=q_data["correct_index"],
                        explanation=q_data.get("explanation", ""),
                        position=position,
                        question_type=q_data.get("question_type", "multiple_choice"),
                        category=q_data.get("category", ""),
                        reusable_key=q_data.get("reusable_key", ""),
                        learning_objective=q_data.get("learning_objective", ""),
                        lesson_mapping=q_data.get("lesson_mapping", ""),
                        difficulty=q_data.get("difficulty", "beginner"),
                        review_status=review_status,
                        review_notes=q_data.get("review_notes", ""),
                        is_certificate_eligible=is_certificate_eligible,
                    )
                )
            QuizQuestion.objects.bulk_create(to_create)

        logger.info(
            "Bulk created %d questions for course %s by %s",
            len(to_create),
            course.id,
            instructor.email,
        )
        return list(QuizQuestion.objects.filter(course=course).order_by("position"))

    @staticmethod
    def get_question_count(course):
        from .models import QuizQuestion

        return QuizQuestion.objects.filter(course=course).count()

    @staticmethod
    def reorder_questions(course, question_data, instructor):
        from django.db import transaction

        from common.exceptions import PermissionError, ServiceError

        from .models import QuizQuestion

        if course.instructor != instructor:
            raise PermissionError("You do not own this course.")

        submitted_ids = {str(item["id"]) for item in question_data}
        existing = list(QuizQuestion.objects.filter(course=course).only("id", "position"))
        existing_ids = {str(q.id) for q in existing}
        extra = submitted_ids - existing_ids
        if extra:
            raise ServiceError("Unknown question IDs: " + ", ".join(extra) + ".")

        position_map = {str(item["id"]): item["position"] for item in question_data}
        with transaction.atomic():
            for q in existing:
                if str(q.id) in position_map:
                    q.position = position_map[str(q.id)]
            QuizQuestion.objects.bulk_update(existing, ["position"])

        return list(QuizQuestion.objects.filter(course=course).order_by("position"))


class QuestionReviewService:
    @staticmethod
    def can_review(user, question: QuizQuestion) -> bool:
        from apps.courses.services import AcademicReviewAssignmentService

        return bool(AcademicReviewAssignmentService.target_assignment(user, "assessment", question))

    @staticmethod
    @transaction.atomic
    def approve(
        question: QuizQuestion, reviewer, *, notes: str = "", certificate_eligible: bool = True
    ) -> QuizQuestion:
        from apps.courses.services import AcademicReviewAssignmentService

        assignment = AcademicReviewAssignmentService.target_assignment(reviewer, "assessment", question, lock=True)
        if not assignment:
            raise PermissionError("You cannot review this question.")
        if (
            "[REVIEW REQUIRED]" in question.question_text
            or "[REVIEW REQUIRED]" in question.explanation
        ):
            raise ServiceError("Remove review markers before approving this question.")
        question.review_status = QuestionReviewStatus.APPROVED
        question.reviewed_by = reviewer
        question.reviewed_at = timezone.now()
        question.review_notes = notes
        question.is_certificate_eligible = bool(certificate_eligible)
        question.save(
            update_fields=[
                "review_status",
                "reviewed_by",
                "reviewed_at",
                "review_notes",
                "is_certificate_eligible",
                "updated_at",
            ]
        )
        AuditService.record(
            actor=reviewer,
            action="quiz_question_approved",
            target=question,
            metadata={
                "course_id": str(question.course_id),
                "certificate_eligible": question.is_certificate_eligible,
            },
        )
        AcademicReviewAssignmentService.record_outcome(assignment, "approved")
        return question

    @staticmethod
    @transaction.atomic
    def structured_review(
        question: QuizQuestion,
        reviewer,
        *,
        decision: str,
        section_comments=None,
        required_changes=None,
        notes: str = "",
        certificate_eligible: bool = False,
        marked_reusable: bool = False,
        assignment_id=None,
    ) -> QuizQuestion:
        from apps.courses.services import AcademicReviewAssignmentService

        assignment = AcademicReviewAssignmentService.target_assignment(reviewer, "assessment", question, lock=True)
        if not assignment or (assignment_id and str(assignment.pk) != str(assignment_id)):
            raise PermissionError("You cannot review this question.")
        status_map = {
            "approve": QuestionReviewStatus.APPROVED,
            "approve_minor_edits": QuestionReviewStatus.APPROVED,
            "request_changes": QuestionReviewStatus.REVIEW_REQUIRED,
            "reject": QuestionReviewStatus.REJECTED,
            "escalate": QuestionReviewStatus.REVIEW_REQUIRED,
        }
        if decision not in status_map:
            raise ServiceError("Invalid question review decision.")
        status = status_map[decision]
        if status != QuestionReviewStatus.APPROVED:
            certificate_eligible = False
        question.review_status = status
        question.reviewed_by = reviewer
        question.reviewed_at = timezone.now()
        question.review_notes = notes
        question.is_certificate_eligible = bool(certificate_eligible)
        if marked_reusable and question.reusable_key:
            question.category = question.category or "reusable"
        question.save(
            update_fields=[
                "review_status",
                "reviewed_by",
                "reviewed_at",
                "review_notes",
                "is_certificate_eligible",
                "category",
                "updated_at",
            ]
        )
        decision_record = QuestionReviewDecision.objects.create(
            question=question,
            reviewer=reviewer,
            assignment_id=assignment.pk,
            decision=decision,
            section_comments=section_comments or {},
            required_changes=required_changes or [],
            certificate_eligible=question.is_certificate_eligible,
            marked_reusable=marked_reusable,
            notes=notes,
        )
        AuditService.record(
            actor=reviewer,
            action="quiz_question_structured_reviewed",
            target=question,
            metadata={"decision": decision, "decision_id": str(decision_record.id)},
        )
        AcademicReviewAssignmentService.record_outcome(
            assignment, {"request_changes": "changes_requested", "escalate": "under_review"}.get(decision, status)
        )
        return question

    @staticmethod
    def require_review(question: QuizQuestion, reviewer=None, *, notes: str = "") -> QuizQuestion:
        if reviewer is not None and not QuestionReviewService.can_review(reviewer, question):
            raise PermissionError("You cannot review this question.")
        question.review_status = QuestionReviewStatus.REVIEW_REQUIRED
        question.reviewed_by = (
            reviewer if reviewer and getattr(reviewer, "is_authenticated", False) else None
        )
        question.reviewed_at = timezone.now() if reviewer else None
        question.review_notes = notes
        question.is_certificate_eligible = False
        question.save(
            update_fields=[
                "review_status",
                "reviewed_by",
                "reviewed_at",
                "review_notes",
                "is_certificate_eligible",
                "updated_at",
            ]
        )
        return question
