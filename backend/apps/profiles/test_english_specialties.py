import os
import secrets
from copy import copy
from datetime import timedelta
from pathlib import Path
import subprocess

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.geo.models import Currency, Language
from apps.profiles.models import InstructorProfile, LanguageTeachingOffer, LearnerLanguageProfile
from apps.users.tests.factories import UserFactory

BASE = "/api/v1/english/"
LABELS = {
    "general": "General English",
    "conversation": "Conversational English",
    "business": "Business English",
    "academic": "Academic English",
    "interviews": "Interview Preparation",
    "exam_preparation": "Exam Preparation",
}


@pytest.fixture
def offers(db):
    language, _ = Language.objects.get_or_create(
        code="en", defaults={"name_en": "English", "is_content_language": True}
    )
    currency, _ = Currency.objects.get_or_create(code="USD", defaults={"name": "Dollar"})
    reviewer = UserFactory(role="platform_admin")
    rows = {}
    for code in [*LABELS, "general_exam", "ielts", "toefl"]:
        profile, _ = InstructorProfile.objects.update_or_create(
            user=UserFactory(role="instructor"), defaults={"verification_status": "verified"}
        )
        exam = code in {"general_exam", "ielts", "toefl"}
        rows[code] = LanguageTeachingOffer.objects.create(
            instructor=profile,
            language=language,
            display_name="Fixture " + code,
            # Intentional distractor: mentions in free text are not reviewed exam expertise.
            biography="I once took IELTS and TOEFL and attended general exam preparation.",
            qualifications="Teaching diploma",
            levels=["B1"],
            specializations=["exam_preparation" if exam else code],
            exam_codes=[code] if exam else [],
            price=12,
            trial_minutes=25,
            experience_years=4,
            currency=currency,
            timezone="UTC",
            opted_in=True,
            state="published",
            reviewer=reviewer,
            reviewed_at=timezone.now(),
        )
    return rows


def test_search_and_filter_use_only_published_focus(offers):
    client = APIClient()

    def results(**params):
        r = client.get(BASE + "teachers/", params)
        assert r.status_code == 200
        return {row["display_name"].removeprefix("Fixture ") for row in r.data["results"]}

    assert client.get(BASE + "options/").data["specialization_labels"] == LABELS
    for code, label in LABELS.items():
        expected = {code} if code != "exam_preparation" else {code, "general_exam", "ielts", "toefl"}
        assert results(q=label) == results(specialization=code) == expected
    for term, code in [
        ("general English", "general"),
        ("General Exam Preparation", "general_exam"),
        ("general exam prep", "general_exam"),
        ("conversation", "conversation"),
        (" JOB   interview ", "interviews"),
        ("business English", "business"),
        ("academic English", "academic"),
        ("IELTS", "ielts"),
        ("toefl preparation", "toefl"),
    ]:
        assert results(q=term) == {code}
    assert not results(q="IELTS", specialization="business")
    assert results(q="IELTS", specialization="exam_preparation") == {"ielts"}
    offers["ielts"].instructor.verification_status = "suspended"
    offers["ielts"].instructor.save(update_fields=["verification_status"])
    assert not results(q="IELTS")
    assert client.get(BASE + f"teachers/{offers['ielts'].pk}/").status_code == 404


def test_exam_edits_preserve_legacy_payload_and_require_review(offers):
    row = offers["ielts"]
    c = APIClient()
    c.force_authenticate(row.instructor.user)
    url = BASE + "teaching-offer/"
    current = c.get(url).data
    payload = {
        k: current[k]
        for k in (
            "edit_token",
            "display_name",
            "biography",
            "qualifications",
            "levels",
            "specializations",
            "experience_years",
            "price",
            "currency",
            "trial_minutes",
            "timezone",
            "opted_in",
        )
    }
    same = c.put(url, payload, format="json").data
    assert (same["exam_codes"], same["application_status"], same["edit_token"]) == (
        ["ielts"],
        "published",
        current["edit_token"],
    )
    for invalid in (
        {"exam_codes": ["unapproved"]},
        {"exam_codes": ["toefl", "toefl"]},
        {"specializations": ["general"], "exam_codes": ["toefl"]},
        {"specializations": ["general"]},
    ):
        assert c.put(url, {**payload, **invalid}, format="json").status_code == 400
    draft = c.put(
        url,
        {**payload, "specializations": list(LABELS), "exam_codes": ["ielts", "toefl", "general_exam"]},
        format="json",
    )
    assert draft.status_code == 200 and draft.data["application_status"] == "received"
    assert draft.data["teaching_focus"][-1] == "Exam Preparation (IELTS, TOEFL, General Exam Preparation)"
    assert APIClient().get(BASE + f"teachers/{row.pk}/").status_code == 404
    for term in ("IELTS", "TOEFL", "General Exam Preparation"):
        response = APIClient().get(BASE + "teachers/", {"q": term})
        assert response.status_code == 200
        assert row.display_name not in {item["display_name"] for item in response.data["results"]}
    assert offers["exam_preparation"].exam_codes == []


def directory_ids(client, **params):
    response = client.get(BASE + "teachers/", params)
    assert response.status_code == 200
    return [str(item["id"]) for item in response.data["results"]]


def test_best_match_uses_only_own_english_preferences_and_reviewed_claims(offers):
    learner = UserFactory(role="student")
    profile = LearnerLanguageProfile.objects.create(user=learner, language_id="en",
        goal="ielts", current_level="A2", target_level="C1", schedule="", timezone="UTC")
    for code, levels in [("ielts", ["B1"]), ("business", ["A2", "C1"]), ("general", ["A2"]), ("academic", ["C1"])]:
        LanguageTeachingOffer.objects.filter(pk=offers[code].pk).update(levels=levels)
    c = APIClient()
    neutral = directory_ids(c, sort="name")
    assert directory_ids(c) == neutral
    c.force_authenticate(UserFactory(role="student"))
    assert directory_ids(c) == neutral
    c.force_authenticate(learner)
    assert directory_ids(c)[:4] == [str(offers[k].pk) for k in ("ielts", "business", "general", "academic")]
    assert directory_ids(c, sort="name") == neutral
    profile.goal = "business"
    profile.save(update_fields=["goal"])
    assert directory_ids(c, sort="best_match")[0] == str(offers["business"].pk)
    assert directory_ids(c, specialization="general", level="A2", currency="USD", max_price=12) == [str(offers["general"].pk)]
    assert not directory_ids(c, q="IELTS", level="A2")
    for banned in ("price", "popularity", "rating"):
        assert c.get(BASE + "teachers/", {"sort": banned}).status_code == 400


@pytest.fixture
def paginated_offers(offers):
    base = offers["general"]
    # The browser expects Zulu to be strictly newest even on a coarse system clock.
    now = max(offer.reviewed_at for offer in offers.values()) + timedelta(microseconds=1)
    visible = list(offers.values())
    for i in range(8):
        row = copy(base)
        row.pk = None
        row.instructor, _ = InstructorProfile.objects.update_or_create(
            user=UserFactory(role="instructor"), defaults={"verification_status": "verified"})
        row.display_name = "alex" if i % 2 else "Alex"
        row.reviewed_at = now - timedelta(days=7)
        row.save(force_insert=True)
        visible.append(row)
    for code, state in [("general", "approved"), ("conversation", "draft"), ("business", "rejected"), ("academic", "suspended")]:
        row = offers[code]
        LanguageTeachingOffer.objects.filter(pk=row.pk).update(state=state)
        visible.remove(row)
    InstructorProfile.objects.filter(pk=offers["interviews"].instructor_id).update(verification_status="submitted")
    visible.remove(offers["interviews"])
    # 12 public offers so far; a 13th crosses the real pagination boundary.
    extra = copy(base)
    extra.pk = None
    extra.instructor, _ = InstructorProfile.objects.update_or_create(
        user=UserFactory(role="instructor"), defaults={"verification_status": "verified"})
    extra.display_name = "Zulu"
    extra.reviewed_at = now
    extra.save(force_insert=True)
    visible.append(extra)
    assert len(visible) == 13
    assert all(extra.reviewed_at > row.reviewed_at for row in visible[:-1])
    return visible


def test_newest_tied_reviews_break_by_name(paginated_offers):
    latest = paginated_offers[-1]
    peer = next(row for row in paginated_offers if row.display_name == "Fixture toefl")
    LanguageTeachingOffer.objects.filter(pk=peer.pk).update(reviewed_at=latest.reviewed_at)
    assert directory_ids(APIClient(), sort="newest", page=1)[:2] == [str(peer.pk), str(latest.pk)]


def test_directory_order_visibility_ties_and_pagination(paginated_offers):
    c = APIClient()
    for mode in ("best_match", "newest", "name"):
        expected = sorted(paginated_offers, key=lambda r: (r.display_name.lower(), str(r.pk)))
        if mode == "newest":
            expected.sort(key=lambda r: r.reviewed_at, reverse=True)
        first = directory_ids(c, sort=mode, page=1)
        second = directory_ids(c, sort=mode, page=2)
        assert len(first) == 12
        assert first + second == [str(r.pk) for r in expected]
        assert directory_ids(c, sort=mode, page=1) == first


@pytest.mark.skipif(os.environ.get("TCAREER_BROWSER_TEST") != "1", reason="opt-in local Chrome")
@pytest.mark.django_db(transaction=True)
def test_sorted_pagination_browser(paginated_offers, live_server):
    subprocess.run(["node", "--test", "tests/language-learning.mjs"],
                   cwd=Path(__file__).resolve().parents[3] / "frontend", check=True, timeout=115,
                   env={**os.environ, "TCAREER_TEST_API": live_server.url, "TCAREER_TEST_AUTH_MODE": "sorted-pages"})


@pytest.mark.skipif(os.environ.get("TCAREER_BROWSER_TEST") != "1", reason="opt-in local Chrome")
@pytest.mark.django_db(transaction=True)
def test_specialty_directory_browser(offers, live_server):
    password = secrets.token_urlsafe(30)
    learner = UserFactory(role="student", password=password)
    LearnerLanguageProfile.objects.create(user=learner, language_id="en", goal="business",
                                         current_level="B1", target_level="B2", schedule="", timezone="UTC")
    # Historical sparse public offer: absence must not become an invented credential.
    LanguageTeachingOffer.objects.filter(pk=offers["toefl"].pk).update(
        reviewed_at=timezone.now(), biography="", qualifications="", experience_years=0)
    subprocess.run(
        ["node", "--test", "tests/language-learning.mjs"],
        cwd=Path(__file__).resolve().parents[3] / "frontend",
        check=True,
        timeout=115,
        env={
            **os.environ,
            "TCAREER_TEST_API": live_server.url,
            "TCAREER_TEST_AUTH_MODE": "specialties",
            "TCAREER_TEST_EMAIL": learner.email,
            "TCAREER_TEST_PASSWORD": password,
        },
    )
