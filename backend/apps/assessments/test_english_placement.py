import uuid
import pytest
from django.contrib.auth.models import Permission
from rest_framework.test import APIClient
from apps.certificates.models import Certificate
from apps.courses.models import Enrollment
from apps.geo.models import Language
from apps.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db
BASE = "/api/v1/english/"


def development_bank():
    # Synthetic keys and prompts for automated workflow tests, not learner material.
    return {
        "version": "test-v1",
        "items": [
            {
                "id": skill,
                "skill": skill,
                "prompt": f"Fixture: {skill}",
                "options": ["Choice A", "Choice B"],
                "key": 0,
            }
            for skill in ("grammar", "vocabulary", "reading")
        ],
        "bands": [{"minimum": 0, "level": "A1"}, {"minimum": 3, "level": "A2"}],
    }


def test_private_reviewed_diagnostic():
    Language.objects.get_or_create(
        code="en", defaults={"name_en": "English", "is_content_language": True}
    )
    client = APIClient()
    author, reviewer = UserFactory(is_superuser=True), UserFactory(is_superuser=True)
    learner = UserFactory()
    client.force_authenticate(author)
    form = client.post(BASE + "reviews/forms/", development_bank(), format="json")
    assert form.status_code == 201
    review = BASE + f"reviews/forms/{form.data['id']}/"
    signoff = {"answer_key_approved": True, "revision": form.data["revision"]}
    assert client.post(review, signoff, format="json").status_code == 403
    client.force_authenticate(learner)
    attempts = BASE + "placement/attempts/"
    op = {"operation_key": str(uuid.uuid4())}
    assert client.post(attempts, op, format="json").status_code == 409
    client.force_authenticate(reviewer)
    assert client.post(review, signoff, format="json").status_code == 403
    permission = Permission.objects.get(
        content_type__app_label="assessments", codename="review_english_placement"
    )
    author.user_permissions.add(permission)
    client.force_authenticate(author)
    assert client.post(review, signoff, format="json").status_code == 403
    reviewer.user_permissions.add(permission)
    client.force_authenticate(reviewer)
    assert client.post(review, signoff, format="json").status_code == 200
    client.force_authenticate(learner)
    before = Enrollment.objects.count(), Certificate.objects.count()
    started = client.post(attempts, op, format="json")
    assert started.status_code == 201
    attempt = attempts + str(started.data["id"]) + "/"
    assert '"key":' not in started.content.decode()
    assert client.post(attempts, op, format="json").data["id"] == started.data["id"]
    assert (
        client.post(
            attempt + "submit/", {"responses": {"grammar": True}}, format="json"
        ).status_code
        == 400
    )
    assert client.get(attempt).data["result"] is None
    answers = {"responses": {i["id"]: 0 for i in started.data["items"]}}
    result = client.post(attempt + "submit/", answers, format="json")
    assert result.status_code == 200 and result.data["result"]["provisional_level"] == "A2"
    assert result.data["result"]["skills"]["listening"]["status"] == "not_assessed"
    assert client.post(attempt + "submit/", answers, format="json").data == result.data
    answers["responses"]["grammar"] = 1
    assert client.post(attempt + "submit/", answers, format="json").status_code == 409
    assert client.get(attempts).data["results"][0]["result"] == result.data["result"]
    client.force_authenticate(UserFactory())
    assert client.get(attempt).status_code == 404 and client.get(attempts).data["count"] == 0
    assert before == (Enrollment.objects.count(), Certificate.objects.count())


def test_bank_validation_immutable_versions_and_private_history():
    Language.objects.get_or_create(
        code="en", defaults={"name_en": "English", "is_content_language": True}
    )
    client = APIClient()
    path = BASE + "reviews/forms/"
    author = UserFactory(is_superuser=True)
    learner = UserFactory()
    client.force_authenticate(learner)
    assert client.get(path).status_code == 403
    assert client.post(path, development_bank(), format="json").status_code == 403
    client.force_authenticate(author)
    for change in ("listening", "key", "threshold"):
        bank = development_bank()
        if change == "listening":
            bank["items"][0]["skill"] = "listening"
        elif change == "key":
            bank["items"][0]["key"] = 5
        else:
            bank["bands"][-1]["minimum"] = 9
        assert client.post(path, bank, format="json").status_code == 400
    row = client.post(path, development_bank(), format="json").data
    detail = path + row["id"] + "/"
    updated = client.put(detail, {**development_bank(), "revision": 1}, format="json")
    assert updated.status_code == 200 and updated.data["revision"] == 2
    reviewer = UserFactory(is_superuser=True)
    reviewer.user_permissions.add(
        Permission.objects.get(
            content_type__app_label="assessments", codename="review_english_placement"
        )
    )
    client.force_authenticate(reviewer)
    assert (
        client.post(detail, {"revision": 1, "answer_key_approved": True}, format="json").status_code
        == 409
    )
    assert (
        client.post(
            detail, {"revision": 2, "answer_key_approved": False}, format="json"
        ).status_code
        == 409
    )
    assert (
        client.post(detail, {"revision": 2, "answer_key_approved": True}, format="json").status_code
        == 200
    )
    client.force_authenticate(author)
    assert (
        client.put(detail, {**development_bank(), "revision": 2}, format="json").status_code == 409
    )
    client.force_authenticate(learner)
    route = BASE + "placement/attempts/"
    a = client.post(route, {"operation_key": str(uuid.uuid4())}, format="json").data
    assert client.get(detail).status_code == 403
    client.force_authenticate(reviewer)
    assert client.delete(detail).status_code == 200
    client.force_authenticate(learner)
    answers = {i["id"]: 0 for i in a["items"]}
    assert (
        client.post(route + a["id"] + "/submit/", {"responses": answers}, format="json").status_code
        == 409
    )
    assert "items" not in client.get(route + a["id"] + "/").data
    assert client.get(route + a["id"] + "/").data["result"] is None


@pytest.mark.django_db(transaction=True)
def test_concurrent_submission_scores_once():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from django.db import connection, connections
    from django.utils import timezone
    from apps.assessments.models import PlacementAttempt, PlacementForm

    if connection.vendor != "postgresql":
        pytest.skip("Row lock acceptance requires PostgreSQL")
    language, _ = Language.objects.get_or_create(
        code="en", defaults={"name_en": "English", "is_content_language": True}
    )
    learner = UserFactory()
    form = PlacementForm.objects.create(
        language=language,
        author=UserFactory(),
        reviewer=UserFactory(),
        state="active",
        reviewed_at=timezone.now(),
        answer_key_approved=True,
        **development_bank(),
    )
    row = PlacementAttempt.objects.create(learner=learner, form=form, operation_key=uuid.uuid4())
    sync = Barrier(2)

    def worker(choice):
        try:
            c = APIClient()
            c.force_authenticate(learner)
            sync.wait(10)
            return c.post(
                BASE + f"placement/attempts/{row.pk}/submit/",
                {"responses": {i["id"]: choice for i in form.items}},
                format="json",
            ).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(worker, [0, 1])) == [200, 409]
    row.refresh_from_db()
    assert row.submitted_at and row.result["provisional_level"] == (
        "A2" if row.responses["grammar"] == 0 else "A1"
    )
