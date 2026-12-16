"""Explicit local Chrome check against the real UI and a disposable pytest live server."""
import os
import secrets
import subprocess
from pathlib import Path

import pytest
from django.test import override_settings

from apps.ai_platform.services import AILearningTutorService
from apps.courses.tests.factories import EnrollmentFactory, LessonFactory, PublishedCourseFactory
from apps.users.tests.factories import UserFactory


@pytest.mark.parametrize("mode", ["unavailable", "simulation"])
def test_learning_closure_browser(live_server, settings, mode):
    password = secrets.token_urlsafe(28)
    user = UserFactory(email=f"stage3-{mode}@learner.example.test", password=password)
    course = PublishedCourseFactory()
    lesson = LessonFactory(course=course, title="Weekend revision", content="We meet on Saturday.")
    EnrollmentFactory(user=user, course=course)
    with override_settings(AI_AUTHORIZED_PROVIDER_TYPES=("mock",)):
        AILearningTutorService.tutor(user=user, course=course, lesson=lesson, question="Saved revision question")
    settings.AI_AUTHORIZED_PROVIDER_TYPES = ("mock",) if mode == "simulation" else ()
    env = dict(os.environ, TC_STAGE3_EMAIL=user.email, TC_STAGE3_PASSWORD=password, TC_STAGE3_MODE=mode,
               TC_STAGE3_API=live_server.url, TC_STAGE3_LESSON=f"/learn/{course.slug}/{lesson.pk}")
    subprocess.run(["node", "tests/batch8-closure.mjs"], check=True, env=env, timeout=220,
                   cwd=Path(__file__).resolve().parents[2] / "frontend")


def test_dynamic_page_parameters(live_server):
    from apps.ai_platform.models import AIInterviewSession
    from apps.careers.models import Portfolio
    from apps.users.tests.factories import InstructorFactory

    password = secrets.token_urlsafe(28)
    student = UserFactory(email="route-student@example.test", username="route-learner",
                          full_name="Route Test Learner", password=password)
    teacher = InstructorFactory(email="route-teacher@example.test", password=password)
    Portfolio.objects.update_or_create(user=student, defaults={"visibility": "public"})
    course = PublishedCourseFactory(instructor=teacher, title="Route test course")
    EnrollmentFactory(user=student, course=course)
    session = AIInterviewSession.objects.create(user=student, job_title="Route test interview")
    env = dict(os.environ, TC_STAGE3_API=live_server.url, TC_TEST_PASSWORD=password,
               TC_TEST_STUDENT=student.email, TC_TEST_TEACHER=teacher.email,
               TC_TEST_COURSE=str(course.pk), TC_TEST_SESSION=str(session.pk))
    subprocess.run(["node", "tests/batch8-route-parameters.mjs"], check=True, env=env, timeout=180,
                   cwd=Path(__file__).resolve().parents[2] / "frontend")
