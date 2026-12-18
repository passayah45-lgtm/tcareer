import hashlib
import json

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.assessments.models import PlacementAttempt
from apps.certificates.models import Certificate
from apps.geo.models import Language
from apps.profiles import self_practice as practice
from apps.profiles.education_models import PracticeAttempt
from apps.users.models import UserRole
from apps.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db
URL = "/api/v1/english/self-practice/"


@pytest.fixture
def api(monkeypatch, tmp_path):
    Language.objects.update_or_create(
        code="en", defaults={"name_en": "English", "is_active": True, "is_content_language": True}
    )
    path = tmp_path / "test.json"
    items = [{"skill": s, "options": ["a", "b", "c", "d"], "key": 1,
              "topic": "private", "why": "explanation", "prompt": str(n)}
             for s in practice.SKILLS for n in range(10)]
    path.write_text(json.dumps({"items": items}))
    monkeypatch.setattr(practice, "BANK", path)
    monkeypatch.setattr(practice, "EDITION", hashlib.sha256(path.read_bytes()).hexdigest())
    return APIClient()


def test_boundaries(api):
    assert api.get(URL).status_code in (401, 403)
    learner = UserFactory()
    api.force_authenticate(learner)
    start = {"action": "start", "revision": "new"}
    assert api.post(URL, start, format="json").status_code == 200
    assert api.post(URL, start, format="json").status_code == 409
    other = UserFactory()
    api.force_authenticate(other)
    assert api.get(URL).data["answers"] is None
    assert api.post(URL, {**start, "learner": str(learner.pk)}, format="json").status_code == 400
    api.force_authenticate(learner)
    assert api.get(URL).data["answers"] == [None] * 30
    type(learner).objects.filter(pk=learner.pk).update(role=UserRole.INSTRUCTOR)
    assert api.post(URL, start, format="json").status_code == 403
    learner.refresh_from_db()
    assert api.get(URL).status_code == 403
    api.force_authenticate(other)
    practice.BANK.write_bytes(b"unapproved change")
    assert api.get(URL).status_code == 404


def test_practice_only(api):
    user = UserFactory()
    api.force_authenticate(user)
    before = [m.objects.count() for m in (Certificate, PlacementAttempt, PracticeAttempt)]
    data = api.get(URL).data

    def post(action, **extra):
        return api.post(URL, {"action": action, "revision": data["revision"], **extra}, format="json")

    data = post("start").data
    assert post("save", index=0, choice=True).status_code == 400
    assert post("submit").status_code == 400
    for i in range(30):
        data = post("save", index=i, choice=int(i < 14)).data
    assert data["history"] == []
    assert all(set(q) == {"skill", "text", "prompt", "options"} for q in data["questions"])
    result = post("submit").data
    assert post("submit").status_code == 409
    assert result["history"][0]["scores"] == {"Grammar": 10, "Vocabulary": 4, "Reading": 0}
    assert result["history"][0]["total"] == 14
    assert len(result["history"][0]["review"]) == 30
    assert before == [m.objects.count() for m in (Certificate, PlacementAttempt, PracticeAttempt)]
    api.force_authenticate(UserFactory())
    assert api.get(URL).data["history"] == []
    api.force_authenticate(user)
    data = api.get(URL).data
    assert data == result
    assert post("start").data["history"] == []
    cache.delete(f"english:self-practice:{practice.EDITION}:{user.pk}")
    assert api.get(URL).data["history"] == []
