from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.db import DatabaseError, close_old_connections, transaction
from rest_framework.test import APIClient

from apps.assessments.models import QuizAttempt, QuizQuestion, QuizStart
from apps.assessments.services import QuizService
from apps.courses.tests.factories import EnrollmentFactory

pytestmark = pytest.mark.django_db


def prepared():
    e = EnrollmentFactory()
    q = QuizQuestion.objects.create(course=e.course, question_text="Original?", options=["a", "b", "c", "d"],
        position=1, correct_index=1, explanation="Original feedback.", review_status="approved", is_certificate_eligible=True)
    c = APIClient()
    c.force_authenticate(e.user)
    return e, q, c, f"/api/v1/assessments/{e.course_id}/"


def test_issued_revision_drives_feedback_and_cannot_change():
    e, q, c, url = prepared()
    meta = c.post(url+"start/").data
    assert set(meta["questions"][0]) == {"id", "position", "question_text", "options"}
    assert c.post(url+"start/").data["start_id"] == meta["start_id"]
    assert not QuizAttempt.objects.exists()
    with pytest.raises(DatabaseError), transaction.atomic():
        QuizStart.objects.update(pass_threshold=1)
    QuizQuestion.objects.filter(pk=q.pk).update(correct_index=0, options=["x","y","z","w"], review_status="archived")
    q.delete()
    future = QuizQuestion.objects.create(course=e.course, question_text="Not administered", options=["new"], correct_index=0)
    payload = {"start_id": str(meta["start_id"]), "answers": {meta["questions"][0]["id"]: 0}}
    result = c.post(url+"submit/", payload, format="json")
    assert result.status_code == 201 and result.data["score"] == 0
    row, = result.data["question_results"]
    assert row["options"] == ["a", "b", "c", "d"] and row["correct_index"] == 1
    assert str(future.pk) not in str(c.get(url+"attempts/").data)
    assert c.post(url+"submit/", payload, format="json").data["id"] == result.data["id"]
    other = EnrollmentFactory(course=e.course)
    c.force_authenticate(other.user)
    assert c.post(url+"submit/", payload, format="json").status_code == 403
    assert c.get(url+"attempts/").data == []


def test_historical_attempt_no_bank_reconstruction():
    e, q, c, url = prepared()
    a = QuizAttempt.objects.create(enrollment=e, answers={str(q.pk): 2}, score=1,
        total_questions=2, percentage=50, passed=False)
    data, = c.get(url+"attempts/").data
    assert data["percentage"] == 50 and data["question_results"] == [] and data["pass_threshold"] is None
    a.refresh_from_db()
    assert a.answers == {str(q.pk): 2} and a.start_id is None


def test_no_new_start_when_all_questions_withdrawn():
    e, q, c, url = prepared()
    q.delete()
    assert not c.get(url+"can-attempt/").data["can_attempt"]
    assert c.post(url+"start/").status_code == 403
    assert not QuizStart.objects.exists()


@pytest.mark.parametrize("state", ["expired","refunded","completed","withdrawn_course"])
def test_ineligible_start_and_submit(state):
    e, q, c, url = prepared()
    start = QuizService.start(e)
    if state == "withdrawn_course":
        e.course.status = "archived"
        e.course.save()
    else:
        e.status = state
        e.save()
    assert not c.get(url+"can-attempt/").data["can_attempt"]
    assert c.get(url+"questions/").status_code == 403
    assert c.post(url+"start/").status_code == 403
    assert c.post(url+"submit/", {"start_id":str(start.pk),"answers":{str(q.pk):0}}, format="json").status_code in (400,403)
    assert not QuizAttempt.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_concurrent_starts_and_submits_and_daily_limit():
    e, q, c, url = prepared()
    def race(fn):
        gate = Barrier(2)
        def run(_):
            close_old_connections()
            try:
                gate.wait(timeout=10)
                return fn().pk
            finally:
                close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(run, range(2)))
    ids = race(lambda: QuizService.start(e))
    assert ids[0] == ids[1] and QuizStart.objects.count() == 1
    answers = {str(q.pk):0}
    results = race(lambda: QuizService.submit_attempt(e, answers, ids[0]))
    assert results[0] == results[1] and QuizAttempt.objects.count() == 1
    for _ in range(2):
        QuizService.submit_attempt(e, answers, QuizService.start(e).pk)
    assert not QuizService.can_attempt(e)[0] and c.post(url+"start/").status_code == 403
