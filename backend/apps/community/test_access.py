import pytest
from django.urls import reverse
from django.utils import timezone

from apps.community.models import CourseReview, DiscussionReply, DiscussionThread
from apps.courses.tests.factories import EnrollmentFactory, LessonFactory, PublishedCourseFactory
from apps.users.services import AuthService
from apps.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_discussions_follow_lesson_access_and_live_enrollment(api_client):
    course = PublishedCourseFactory()
    lesson = LessonFactory(course=course, is_free_preview=False)
    thread = DiscussionThread.objects.create(lesson=lesson, author=course.instructor, title="Study", body="Example")
    removed = DiscussionReply.objects.create(thread=thread, author=course.instructor, body="old content",
                                            deleted_at=timezone.now())
    read = reverse("community:lesson-discussions", args=[lesson.pk])
    reply = reverse("community:create-reply", args=[thread.pk])
    assert api_client.get(read).status_code == 404
    user = UserFactory()
    api_client.credentials(HTTP_AUTHORIZATION="Bearer " + AuthService.issue_tokens(user)["access"])
    assert api_client.post(reply, {"body": "Test"}).status_code == 404
    enrollment = EnrollmentFactory(user=user, course=course)
    data = api_client.get(read).data
    assert data[0]["replies"][0]["body"] == "[deleted]"
    assert api_client.post(reply, {"body": "Thanks"}).status_code == 201
    enrollment.status = "expired"
    enrollment.save(update_fields=["status"])
    assert api_client.get(read).status_code == 404
    assert api_client.post(reply, {"body": "Not posted"}).status_code == 404
    lesson.is_free_preview = True
    lesson.save(update_fields=["is_free_preview"])
    assert api_client.get(read).status_code == 200
    assert api_client.post(reply, {"body": "Not posted"}).status_code == 403
    assert not thread.replies.filter(body="Not posted").exists()
    removed.refresh_from_db()
    assert removed.body == "old content"


def test_unpublished_course_does_not_publish_reviews(api_client):
    course = PublishedCourseFactory()
    author = UserFactory()
    row = CourseReview.objects.create(course=course, user=author, stars=4, body="Sample")
    read = reverse("community:course-reviews", args=[course.pk])
    assert api_client.get(read).data["total"] == 1
    course.status = "draft"
    course.save(update_fields=["status"])
    assert api_client.get(read).status_code == 404
    api_client.credentials(HTTP_AUTHORIZATION="Bearer " + AuthService.issue_tokens(author)["access"])
    assert api_client.post(reverse("community:review-helpful", args=[row.pk])).status_code == 404
    row.refresh_from_db()
    assert row.helpful_count == 0
