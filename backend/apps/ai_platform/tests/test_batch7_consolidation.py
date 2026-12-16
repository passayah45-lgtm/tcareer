import pytest
from django.urls import reverse
from rest_framework.exceptions import APIException

from apps.ai_platform.models import AIProvider, AIStudyPlan, AITokenUsage
from apps.ai_platform.providers import LocalProvider
from apps.ai_platform.services import AIService
from apps.assessments.models import QuizAttempt
from apps.courses.tests.factories import EnrollmentFactory, PublishedCourseFactory, LessonFactory
from apps.users.tests.factories import UserFactory
from common.permission_service import PermissionService

pytestmark = pytest.mark.django_db


def test_revision_is_read_only_and_requires_publication(api_client):
    course = PublishedCourseFactory()
    lesson = LessonFactory(course=course, is_published=True, is_free_preview=False)
    enrollment = EnrollmentFactory(course=course, status="completed")
    api_client.force_authenticate(enrollment.user)
    path = f"/api/v1/courses/{course.id}/lessons/{lesson.id}/"
    assert api_client.get(path).status_code == 200
    assert api_client.post(path + "progress/", {"watch_percentage": 100}).status_code == 403
    assert not enrollment.lesson_progress.exists()
    assert not PermissionService.can_access_lesson(UserFactory(), lesson)
    lesson.is_published = False
    assert not PermissionService.can_access_lesson(enrollment.user, lesson)
    lesson.is_published = True
    enrollment.status = "refunded"
    enrollment.save()
    assert not PermissionService.can_access_lesson(enrollment.user, lesson)


def test_no_paid_selection_or_local_adapter_egress():
    AIProvider.objects.create(name="Configured but unauthorized", provider_type="openai", is_default=True)
    with pytest.raises(APIException):
        AIService.select_model(provider_type="openai")
    assert AIService.select_model()[0].provider_type == "mock"
    with pytest.raises(RuntimeError):
        LocalProvider(None, None)


def test_plan_serializes_quiz_evidence_and_uses_real_lessons(api_client):
    course = PublishedCourseFactory()
    lesson = LessonFactory(course=course, is_published=True)
    LessonFactory(course=course, is_published=False)
    enrollment = EnrollmentFactory(course=course)
    api_client.force_authenticate(enrollment.user)
    get = lambda name: api_client.get(reverse("ai_platform:" + name)).json()["data"]
    assert get("learning-analytics")["quiz_average"] is None
    attempt = QuizAttempt.objects.create(enrollment=enrollment, answers={}, percentage=0, score=0, total_questions=1)
    assert get("learning-analytics")["quiz_average"] == 0
    assert get("learning-context")[0]["lessons"] == [{"id": str(lesson.pk), "title": lesson.title}]
    response = api_client.post(reverse("ai_platform:learning-study-plan"), {}, format="json")
    assert response.status_code == 201, response.content
    data = response.json()["data"]
    assert data["simulated"] is True
    assert "estimated_cost" not in data
    assert data["recommended_lessons"] == [{"id": str(lesson.pk), "title": lesson.title, "course_slug": course.slug}]
    stored = AIStudyPlan.objects.get(pk=data["id"])
    assert stored.plan["context"]["quiz_results"][0]["created_at"] == attempt.created_at.isoformat()
    assert AITokenUsage.objects.filter(request=stored.request).exists()
    assert "cost" not in get("learning-analytics")
    assert "estimated_cost" not in get("learning-history")["study_plans"][0]
    api_client.force_authenticate(UserFactory())
    assert get("learning-context") == []
    assert get("learning-history")["study_plans"] == []


def test_course_certificate_presentation_uses_issuance_rules(api_client):
    from apps.courses.tests.test_excel_certificate_safety import add_questions
    course = PublishedCourseFactory(tags=[])
    LessonFactory(course=course)
    url = f"/api/v1/courses/{course.slug}/"
    assert api_client.get(url).json()["data"]["certificate_available"] is False
    add_questions(course, 5, approved=True)
    assert api_client.get(url).json()["data"]["certificate_available"] is True
    course.tags = ["requires-final-project"]
    course.save()
    assert api_client.get(url).json()["data"]["certificate_available"] is False


def test_no_authorized_provider_does_not_initialize_or_dispatch(settings, api_client):
    settings.AI_AUTHORIZED_PROVIDER_TYPES = ()
    course = PublishedCourseFactory()
    learner = EnrollmentFactory(course=course).user
    api_client.force_authenticate(learner)
    count = AIProvider.objects.count()
    result = api_client.post(reverse("ai_platform:learning-course-tutor"),
                             {"course_id": str(course.pk), "question": "Review this lesson"}, format="json")
    assert result.status_code == 503
    assert AIProvider.objects.count() == count
    assert api_client.get(f"/api/v1/courses/{course.slug}/").status_code == 200


def test_learning_availability_is_read_only_and_history_is_independent(settings, api_client):
    url = reverse("ai_platform:learning-availability")
    assert api_client.get(url).status_code == 401
    api_client.force_authenticate(UserFactory())
    count = AIProvider.objects.count()
    for allowed, expected in [((), "unavailable"), (("mock",), "simulation"), (("mock", "local"), "unavailable")]:
        settings.AI_AUTHORIZED_PROVIDER_TYPES = allowed
        assert api_client.get(url).json()["data"] == {"tutor": expected, "plans": expected}
        assert AIProvider.objects.count() == count
    assert api_client.get(reverse("ai_platform:learning-history")).status_code == 200


def test_learning_sources_group_passages_and_recheck_lms_access():
    from apps.ai_platform.services import KnowledgeIndexingService, RetrievalService
    from apps.ai_platform.models import KnowledgeChunk
    course = PublishedCourseFactory()
    lesson = LessonFactory(course=course, is_free_preview=False, is_published=True)
    learner = EnrollmentFactory(course=course).user
    doc = KnowledgeIndexingService.index_lesson(lesson=lesson)
    first = doc.chunks.first()
    other = KnowledgeChunk.objects.create(document=doc, chunk_index=first.chunk_index+10, text="Second example.")
    duplicate = KnowledgeChunk.objects.create(document=doc, chunk_index=other.chunk_index+1, text=" "+first.text)
    refs = [{"chunk_id":str(k.pk),"score":99,"title":"Old title"} for k in (first,first,duplicate,other)]
    assert RetrievalService.learner_citations(learner, refs) == [{
        "course_title":course.title, "lesson_title":lesson.title, "passages":[first.chunk_index+1,other.chunk_index+1]}]
    assert RetrievalService.learner_citations(UserFactory(), refs) == []
    assert RetrievalService.learner_citations(course.instructor, refs) == []
    from apps.users.tests.factories import AdminFactory
    assert RetrievalService.learner_citations(AdminFactory(), refs) == []
    lesson.is_published = False
    lesson.save(update_fields=["is_published"])
    assert RetrievalService.learner_citations(learner, refs) == []


