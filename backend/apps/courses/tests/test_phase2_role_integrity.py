"""Phase two business authorization contracts, using disposable database fixtures only."""
import pytest
from django.urls import reverse
from apps.ai_tutor.models import TutorConversation
from apps.analytics.models import AnalyticsEvent
from apps.assessments.models import QuizAttempt
from apps.courses.models import AcademicReviewerProfile, ReviewAssignment
from apps.courses.services import AcademicReviewAssignmentService as Reviews
from apps.courses.tests.factories import CourseFactory, EnrollmentFactory, LessonFactory
from apps.users.tests.factories import UserFactory, AdminFactory
from common.exceptions import PermissionError

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("suspended", [False, True])
def test_assignment_is_not_an_appointment(suspended):
    reviewer, course = UserFactory(), CourseFactory()
    if suspended:
        AcademicReviewerProfile.objects.create(user=reviewer, is_active=False)
    with pytest.raises(PermissionError):
        Reviews.assign(assigner=AdminFactory(), reviewer=reviewer, target_type="course", target_id=course.pk)
    assert not AcademicReviewerProfile.objects.filter(user=reviewer, is_active=True).exists()
    assert AcademicReviewerProfile.objects.filter(user=reviewer).exists() == suspended
    assert not ReviewAssignment.objects.filter(target_id=course.pk).exists()


def test_withdrawn_lesson_creates_no_tutor_activity(api_client):
    enrollment = EnrollmentFactory(status="completed")
    lesson = LessonFactory(course=enrollment.course, is_published=False)
    api_client.force_authenticate(user=enrollment.user)
    result = api_client.post(reverse("ai_tutor:ask"), {"lesson_id": str(lesson.pk), "question": "Help me revise."}, format="json")
    assert result.status_code == 403
    assert not TutorConversation.objects.filter(user=enrollment.user).exists()
    assert not AnalyticsEvent.objects.filter(user=enrollment.user, name="ai_tutor_used").exists()
    enrollment.refresh_from_db()
    assert enrollment.status == "completed"


@pytest.mark.parametrize("restriction", ["role", "withdrawn", "unpublished", "revoked"])
def test_ineligible_lesson_tutoring_preserves_records(api_client, restriction):
    from django.utils import timezone
    enrollment = EnrollmentFactory()
    lesson = LessonFactory(course=enrollment.course)
    if restriction == "role":
        enrollment.user.role = "instructor"
        enrollment.user.save(update_fields=["role"])
    elif restriction == "withdrawn":
        lesson.deleted_at = timezone.now()
        lesson.save(update_fields=["deleted_at"])
    elif restriction == "unpublished":
        enrollment.course.status = "draft"
        enrollment.course.save(update_fields=["status"])
    else:
        enrollment.status = "refunded"
        enrollment.save(update_fields=["status"])
    api_client.force_authenticate(user=enrollment.user)
    path = reverse("ai_tutor:ask")
    assert api_client.post(path, {"lesson_id": str(lesson.pk), "question":"Explain this."}, format="json").status_code == 403
    assert not TutorConversation.objects.filter(user=enrollment.user).exists()
    assert not AnalyticsEvent.objects.filter(user=enrollment.user, name="ai_tutor_used").exists()


def test_resource_assignment_change_is_effective_for_private_download(api_client):
    from apps.courses.models import ResourceLibraryItem
    course = CourseFactory()
    resource = ResourceLibraryItem.objects.create(owner=course.instructor, course=course, title="QA resource",
        file_url="https://example.test/private", visibility="private", malware_scan_status="clean")
    reviewer, other, lead = UserFactory(), UserFactory(), AdminFactory()
    for person in (reviewer, other):
        Reviews.ensure_reviewer_profile(person)
    assignment = Reviews.assign(assigner=lead, reviewer=reviewer, target_type="resource", target_id=resource.pk)
    endpoint = reverse("courses:resource-download", args=[resource.pk])
    api_client.force_authenticate(user=other)
    assert api_client.get(endpoint).status_code == 403
    api_client.force_authenticate(user=reviewer)
    assert api_client.get(endpoint).status_code == 200
    Reviews.reassign(assignment, assigner=lead, reviewer=other)
    assert api_client.get(endpoint).status_code == 403
    api_client.force_authenticate(user=other)
    assert api_client.get(endpoint).status_code == 200
    AcademicReviewerProfile.objects.filter(user=other).update(is_active=False)
    assert api_client.get(endpoint).status_code == 403
    resource.refresh_from_db()
    assert resource.download_count == 2


def test_question_decision_is_assigned_and_cannot_be_replayed(api_client):
    from apps.courses.tests.test_excel_certificate_safety import add_questions
    course = CourseFactory()
    question = add_questions(course, 1)[0]
    reviewer, other = UserFactory(), UserFactory()
    for person in (reviewer, other):
        Reviews.ensure_reviewer_profile(person)
    assignment = Reviews.assign(assigner=AdminFactory(), reviewer=reviewer, target_type="assessment", target_id=question.pk)
    endpoint = reverse("assessments:structured-question-review", args=[course.pk, question.pk])
    for actor, expected in ((other, 403), (reviewer, 201), (reviewer, 403)):
        api_client.force_authenticate(user=actor)
        response = api_client.post(endpoint, {"decision":"approve"}, format="json")
        assert response.status_code == expected
    assert question.review_decisions.filter(assignment_id=assignment.pk, reviewer=reviewer).count() == 1


def test_draft_project_read_and_decision_require_responsibility(api_client):
    from apps.courses.models import CourseProject
    course, reviewer, unrelated = CourseFactory(), UserFactory(), UserFactory()
    project = CourseProject.objects.create(course=course, instructions="Synthetic draft", example_solution="Private example")
    for actor in (reviewer, unrelated):
        Reviews.ensure_reviewer_profile(actor)
    Reviews.assign(assigner=AdminFactory(), reviewer=reviewer, target_type="project", target_id=project.pk)
    detail = reverse("courses:course-project", args=[course.pk])
    decide = reverse("courses:review-course-project", args=[course.pk])
    api_client.force_authenticate(user=unrelated)
    denied = api_client.get(detail)
    assert denied.status_code == 403 and b"Private example" not in denied.content
    assert api_client.post(decide, {"status":"approved"}, format="json").status_code == 403
    project.refresh_from_db()
    assert project.approval_state == "draft" and project.reviewed_by_id is None
    api_client.force_authenticate(user=reviewer)
    assert api_client.get(detail).status_code == 200
    assert api_client.post(decide, {"status":"approved"}, format="json").status_code == 200
    assert api_client.post(decide, {"status":"rejected"}, format="json").status_code == 403


def test_scoped_lead_cannot_assign_unknown_tenant(api_client):
    from apps.organizations.models import Organization
    org = Organization.objects.create(name="QA scoped", organization_type="company")
    course, reviewer, lead = CourseFactory(), UserFactory(), UserFactory()
    Reviews.ensure_reviewer_profile(lead, role="lead_reviewer", organization=org)
    Reviews.ensure_reviewer_profile(reviewer)
    api_client.force_authenticate(user=lead)
    payload = {"target_type":"course", "target_id":str(course.pk), "reviewer_id":str(reviewer.pk)}
    assert api_client.post(reverse("courses:reviewer-queue"), payload, format="json").status_code == 403
    assert not ReviewAssignment.objects.filter(target_id=course.pk).exists()


def test_finalized_grade_viewable_but_not_editable_by_root(client):
    user = AdminFactory(is_superuser=True, is_staff=True)
    attempt = QuizAttempt.objects.create(enrollment=EnrollmentFactory(), answers={"item": 1},
                                        score=1, total_questions=1, percentage=100, passed=True)
    client.force_login(user)
    route = "admin:assessments_quizattempt_"
    detail = reverse(route + "change", args=[attempt.pk])
    assert client.get(detail).status_code == 200
    assert client.post(detail, {"score": 0}).status_code == 403
    assert client.post(reverse(route + "delete", args=[attempt.pk]), {"post": "yes"}).status_code == 403
    assert client.post(reverse(route + "add"), {}).status_code == 403
    listing = reverse(route + "changelist")
    assert b'delete_selected' not in client.get(listing).content
    client.post(listing, {"action":"delete_selected", "_selected_action":[str(attempt.pk)], "post":"yes"})
    attempt.refresh_from_db()
    assert (attempt.score, attempt.percentage, attempt.answers, attempt.passed) == (1, 100, {"item": 1}, True)
