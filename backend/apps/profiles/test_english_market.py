import pytest
from django.utils import timezone
from rest_framework.test import APIClient
from apps.geo.models import Currency, Language
from apps.profiles.models import InstructorProfile, LanguageTeachingOffer
from apps.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db
BASE = "/api/v1/english/"


@pytest.fixture
def catalog():
    Language.objects.get_or_create(
        code="en", defaults={"name_en": "English", "is_content_language": True}
    )
    Currency.objects.get_or_create(code="USD", defaults={"name": "Dollar"})


def test_scoped_pricing_policy_and_legacy_repricing(catalog):
    currency = Currency.objects.update_or_create
    currency(code="GNF", defaults={"name": "Franc", "decimal_places": 0})
    eur, _ = currency(code="EUR", defaults={"name": "Euro", "is_active": True})
    owner = UserFactory(role="instructor")
    instructor, _ = InstructorProfile.objects.update_or_create(user=owner, defaults={"verification_status":"verified"})
    learner, teacher, reviewer = APIClient(), APIClient(), APIClient()
    teacher.force_authenticate(owner)
    reviewer.force_authenticate(UserFactory(role="platform_admin"))
    source = dict(display_name="Pricing test", biography="Business English lessons.", qualifications="Diploma",
                  experience_years=3, levels=["B1"], specializations=["business"], trial_minutes=25,
                  timezone="UTC", opted_in=True)
    mine, directory = BASE+"teaching-offer/", BASE+"teachers/"
    assert learner.get(BASE+"options/").data["currencies"] == ["GNF", "USD"]
    for code, price in [("EUR","12"), ("BAD","12"), ("GNF","12.5"), ("USD","12.345")]:
        assert teacher.put(mine, {**source, "currency":code, "price":price}, format="json").status_code == 400
    assert not LanguageTeachingOffer.objects.filter(instructor=instructor).exists()
    legacy = LanguageTeachingOffer.objects.create(instructor=instructor, language_id="en", currency=eur,
                                                  price="19.75", state="published", reviewer=UserFactory(role="platform_admin"),
                                                  reviewed_at=timezone.now(), **source)
    detail, review = directory+f"{legacy.pk}/", BASE+f"reviews/offers/{legacy.pk}/"
    rev = legacy.revision
    own = teacher.get(mine).data
    assert own["currency"] == "EUR"
    token = own["edit_token"]
    assert learner.get(detail).status_code == 404 and learner.get(directory).data["count"] == 0
    assert learner.get(directory+"?currency=EUR").status_code == 400
    assert teacher.put(mine, {**source, "currency":"EUR", "price":"20", "edit_token":token}, format="json").status_code == 400
    assert teacher.post(mine+"publish/", {"edit_token":token}, format="json").status_code == 409
    assert reviewer.post(review, {"decision":"approve", "revision":rev}, format="json").status_code == 409
    legacy.refresh_from_db()
    assert (legacy.currency_id, str(legacy.price), legacy.state, legacy.revision) == ("EUR", "19.750", "published", rev)
    assert Currency.objects.filter(pk="EUR", is_active=True).exists()
    saved = teacher.put(mine, {**source, "currency":"GNF", "price":"150000", "edit_token":token}, format="json")
    assert saved.status_code == 200 and saved.data["application_status"] == "received"
    assert learner.get(detail).status_code == 404
    approval = reviewer.post(review, {"decision":"approve", "revision":rev+1}, format="json")
    assert approval.status_code == 200
    assert teacher.post(mine+"publish/", {"edit_token":teacher.get(mine).data["edit_token"]}, format="json").status_code == 200
    assert learner.get(directory+"?currency=GNF&max_price=150000").data["count"] == 1
    assert learner.get(directory+"?currency=USD").data["count"] == 0
    assert learner.get(detail).data["currency"] == "GNF"
    Currency.objects.filter(pk="GNF").update(is_active=False)
    assert learner.get(BASE+"options/").data["currencies"] == ["USD"]
    assert learner.get(detail).status_code == 404
    assert learner.get(directory+"?currency=GNF").status_code == 400


def test_teacher_review_discovery_and_revocation(catalog):
    Currency.objects.get_or_create(code="GNF", defaults={"name":"Guinean franc", "decimal_places":0})
    teacher = UserFactory(role="instructor")
    profile, _ = InstructorProfile.objects.get_or_create(user=teacher)
    profile.verification_status = "verified"
    profile.teaching_demo_s3_key = "private-evidence"
    profile.teaching_demo_url = "https://example.test/unreviewed-instructor-demo"
    profile.teaching_demo_is_public = True
    profile.save()
    client = APIClient()
    public = APIClient()
    client.force_authenticate(teacher)
    draft = dict(
        display_name="Mira Lane",
        biography="I teach workplace conversations.",
        qualifications="TESOL diploma",
        experience_years=5,
        levels=["A2", "B1"],
        specializations=["business"],
        trial_minutes=30,
        price="12.00",
        currency="USD",
        timezone="Asia/Kolkata",
        opted_in=True,
    )
    mine = BASE + "teaching-offer/"
    assert client.put(mine, {**draft, "state": "published"}, format="json").status_code == 400
    saved = client.put(mine, draft, format="json")
    assert saved.status_code == 200
    offer = saved.data
    detail = BASE + f"teachers/{offer['id']}/"
    review = BASE + f"reviews/offers/{offer['id']}/"
    hidden = public.get(detail)
    assert hidden.status_code == 404
    assert hidden.json()["errors"] == {"detail": "We couldn't find what you're looking for."}
    malformed = public.get(BASE + "teachers/not-a-valid-id/")
    assert malformed.status_code == 404 and malformed.json() == hidden.json()
    anonymous = public.get(mine)
    assert anonymous.status_code == 401 and set(anonymous.json()["errors"]) == {"detail"}
    decision = {"revision": 1, "decision": "approve"}
    assert client.post(review, decision, format="json").status_code == 403
    denied = client.post(review, {"decision": "request_changes", "confidential_note": "private-test-note"}, format="json")
    assert denied.status_code == 403 and denied.json()["data"] is None
    assert denied.json()["errors"] == {"detail": "Access restricted. You do not have permission to access this page. Please sign in with an authorized account or contact T-Career support if you believe this is a mistake."}
    client.force_authenticate(UserFactory(role="platform_admin"))
    approved = client.post(review, decision, format="json")
    assert approved.status_code == 200
    client.force_authenticate(teacher)
    approval_token = client.get(mine).data["edit_token"]
    assert client.post(mine+"publish/", {"edit_token":offer["edit_token"]}, format="json").status_code == 409
    assert (
        client.post(
            mine + "publish/", {"edit_token": approval_token}, format="json"
        ).status_code
        == 200
    )
    result = public.get(detail)
    stale = client.put(mine, {**draft, "edit_token":approval_token}, format="json")
    assert stale.status_code == 409 and stale.json()["errors"] == {
        "code": "offer_changed", "detail": "Your information has changed since you opened this page. Please reload and try again.",
    }
    invalid = client.put(mine, {**draft, "specializations": ["private-test-input"]}, format="json")
    assert invalid.status_code == 400 and b"private-test-input" not in invalid.content
    assert set(invalid.json()["errors"]["fields"]) == {"specializations"}
    own = client.get(mine).data
    assert set(own) == set(result.data) | {"edit_token","application_status","opted_in","visible_to_learners"}
    assert own["visible_to_learners"] is True
    assert own["application_status"] == "published"
    assert result.status_code == 200
    assert set(result.data) == {
        "id", "display_name", "biography", "qualifications", "experience_years", "levels",
        "specializations", "exam_codes", "trial_minutes", "timezone", "price", "currency", "teaching_focus",
    }
    assert b"unreviewed-instructor-demo" not in result.content
    assert (
        teacher.email.encode() not in result.content and b"private-evidence" not in result.content
    )
    for query, count in [
        ("q=mira&level=B1&specialization=business&currency=USD&max_price=12", 1),
        ("level=C1", 0),
        ("currency=USD&min_price=13", 0),
        ("currency=USD&min_price=12", 1),
        ("currency=USD&max_price=13", 1),
        ("currency=USD&max_price=11", 0),
        ("currency=USD&min_price=12&max_price=12", 1),
        ("currency=GNF&min_price=12&max_price=12", 0),
    ]:
        assert public.get(BASE + "teachers/?" + query).data["count"] == count
    assert public.get(BASE + "teachers/?max_price=13").status_code == 400
    teacher.is_active = False
    teacher.save(update_fields=["is_active"])
    assert public.get(detail).status_code == 404
    teacher.is_active = True
    teacher.save(update_fields=["is_active"])
    from datetime import date

    InstructorProfile.objects.filter(pk=profile.pk).update(verified_until=date(2000, 1, 1))
    assert public.get(detail).status_code == 404
    hidden = client.get(mine).data
    assert hidden["application_status"] == "published" and hidden["visible_to_learners"] is False
    InstructorProfile.objects.filter(pk=profile.pk).update(verified_until=None)
    for status in ("pending", "suspended"):
        InstructorProfile.objects.filter(pk=profile.pk).update(verification_status=status)
        assert (
            public.get(detail).status_code == 404
            and not public.get(BASE + "teachers/").data["results"]
        )
    InstructorProfile.objects.filter(pk=profile.pk).update(verification_status="verified")
    assert (
        client.put(
            mine, {**draft, "edit_token": own["edit_token"], "opted_in": False}, format="json"
        ).status_code
        == 200
    )
    assert public.get(detail).status_code == 404


def test_permissions_private_drafts_and_review_invalidation(catalog):
    client = APIClient()
    route = BASE + "teaching-offer/"
    assert client.get(route).status_code == 401
    client.force_authenticate(UserFactory())
    assert client.put(route, {}, format="json").status_code == 403
    assert client.post(route + "publish/", {"revision": 1}, format="json").status_code == 403
    teacher = UserFactory(role="instructor")
    client.force_authenticate(teacher)
    draft = dict(
        display_name="Tutor",
        biography="Speaking practice",
        qualifications="TESOL",
        experience_years=2,
        levels=["B1"],
        specializations=["conversation"],
        price="0",
        trial_minutes=20,
        currency="USD",
        timezone="UTC",
        opted_in=True,
    )
    for changes in (
        {"price": "-1"},
        {"price": "1.001"},
        {"timezone": "not/a/zone"},
        {"biography": "private@example.test"},
    ):
        assert client.put(route, {**draft, **changes}, format="json").status_code == 400
    o = client.put(route, draft, format="json").data
    assert o["application_status"] == "received"
    assert client.post(route + "publish/", {"edit_token": o["edit_token"]}, format="json").status_code == 409
    stranger = APIClient()
    stranger.force_authenticate(UserFactory(role="instructor"))
    assert not stranger.get(route).data
    assert stranger.put(route, {**draft,"edit_token":o["edit_token"]}, format="json").status_code == 409
    assert not stranger.get(route).data
    client.force_authenticate(UserFactory(role="platform_admin"))
    decision = BASE + "reviews/offers/" + o["id"] + "/"
    assert (
        client.post(decision, {"revision": 1, "decision": "approve"}, format="json").status_code
        == 409
    )
    InstructorProfile.objects.filter(user=teacher).update(verification_status="verified")
    assert (
        client.post(decision, {"revision": 1, "decision": "approve"}, format="json").status_code
        == 200
    )
    client.force_authenticate(teacher)
    latest = client.get(route).data
    assert latest["application_status"] == "ready_to_publish"
    revised = client.put(route, {**draft, "edit_token": latest["edit_token"], "price": "4"}, format="json")
    assert revised.data["application_status"] == "received"
    assert client.post(route + "publish/", {"edit_token":o["edit_token"]}, format="json").status_code == 409
    for precondition in ({}, {"edit_token":latest["edit_token"]}, {"edit_token":"invalid"}):
        assert client.put(route, {**draft, **precondition}, format="json").status_code == 409
    assert client.put(route, {**draft, "revision":3}, format="json").status_code == 400
    row = LanguageTeachingOffer.objects.get(pk=o["id"])
    assert row.revision == 3 and row.price == 4
    assert client.get(BASE + "teachers/" + o["id"] + "/").status_code == 404
    client.force_authenticate(UserFactory(role="platform_admin"))
    rejected = client.post(decision, {"revision": 3, "decision": "reject", "reason":"biography"}, format="json")
    assert rejected.status_code == 200 and rejected.data["state"] == "rejected"
    assert client.post(decision, {"revision": 4, "decision": "approve"}, format="json").status_code == 409
    client.force_authenticate(teacher)
    latest = client.get(route).data
    assert latest["application_status"] == "needs_changes"
    assert client.post(route + "publish/", {"edit_token": latest["edit_token"]}, format="json").status_code == 409
    assert APIClient().get(BASE + "teachers/" + o["id"] + "/").status_code == 404
    submitted = client.put(route, {**draft, "edit_token": latest["edit_token"], "price": "5"}, format="json")
    assert submitted.status_code == 200 and submitted.data["application_status"] == "received"


@pytest.mark.django_db(transaction=True)
def test_concurrent_owner_changes_have_one_winner(catalog):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from django.db import connections

    owner = UserFactory(role="instructor")
    url = BASE + "teaching-offer/"
    data = dict(display_name="Tutor", biography="Conversation lessons", qualifications="Diploma",
                experience_years=2, levels=["B1"], specializations=["business"], trial_minutes=25,
                price="12", currency="USD", timezone="UTC", opted_in=False)
    c = APIClient()
    c.force_authenticate(owner)
    original = c.put(url, data, format="json").data
    assert original["application_status"] == "private"
    gate = Barrier(2)

    def edit(name):
        client = APIClient()
        client.force_authenticate(owner)
        try:
            gate.wait(timeout=15)
            response = client.put(url, {**data, "display_name": name, "opted_in": True, "edit_token": original["edit_token"]}, format="json")
            return response.status_code, name
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = sorted(pool.map(edit, ("First teacher edit", "Second teacher edit")))
    assert [status for status, _ in outcomes] == [200, 409]
    row = LanguageTeachingOffer.objects.get(pk=original["id"])
    assert (row.display_name, row.revision, row.state) == (outcomes[0][1], 2, "draft")
    assert c.get(url).data["edit_token"] != original["edit_token"]
    from apps.notifications.models import EmailDelivery, NotificationType
    assert EmailDelivery.objects.filter(recipient=owner, template_key=NotificationType.TEACHER_APPLICATION_RECEIVED).count() == 1
