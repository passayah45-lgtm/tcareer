from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from apps.geo.models import Language
from apps.payments.models import Subscription
from apps.profiles.postlesson_models import FeedbackReadReceipt, LessonReportVersion
from apps.profiles.test_learning_languages import team, release  # noqa: F401
from apps.profiles.test_lesson_management import booked_lesson_fixture, client, url  # noqa: F401
from apps.profiles.test_teaching_calendar import calendar_offer_fixture  # noqa: F401
from apps.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_default_api_cannot_issue_or_spend_demo_credits():
    from django.apps import apps
    from django.urls import Resolver404,resolve
    assert not apps.is_installed("package_demo")
    ref=uuid4()
    for route in ("subscriptions/",f"subscriptions/{ref}/preference/",f"subscriptions/{ref}/abandon/",f"subscriptions/{ref}/confirm/",
                  "teaching/","offers/","purchases/",f"purchases/{ref}/times/",
                  f"purchases/{ref}/confirm/",f"lessons/{ref}/changes/",f"lessons/{ref}/deliver/"):
        with pytest.raises(Resolver404):
            resolve("/api/v1/local-packages/"+route,urlconf="config.urls")


def test_completed_owner_only_and_no_financial_side_effect(setup):
    b, learner, teacher, offer = setup
    path = url(b)
    own = client(learner)
    assert own.get(path).data["continuation"] is None
    b.status = "completed"
    b.save(update_fields=["status"])
    draft = LessonReportVersion.objects.create(booking=b, author=teacher, sequence=1,
        request_id=uuid4(), published=False, content={"summary":"Private draft"})
    expected = {"code":"en", "language":"English", "directory":"/language-learning/teachers",
                "profile":f"/language-learning/teachers/{offer.pk}", "feedback":False, "homework":False}
    for _ in range(2):
        assert own.get(path).data["continuation"] == expected
    assert client(teacher).get(path).data["continuation"] is None
    for role in ("student", "instructor"):
        assert client(UserFactory(role=role)).get(path).status_code == 404
    assert APIClient().get(path).status_code == 401
    assert not Subscription.objects.exists() and b.__class__.objects.count() == 1
    assert not FeedbackReadReceipt.objects.exists()
    for status in ("confirmed", "no_show", "cancelled"):
        b.status=status
        b.save(update_fields=["status"])
        assert own.get(path).data["continuation"] is None
    draft.refresh_from_db()
    assert not draft.published and draft.content == {"summary":"Private draft"}


def test_withdrawn_offer_keeps_published_report_and_homework(setup):
    b, learner, teacher, offer = setup
    b.status="completed"
    b.save(update_fields=["status"])
    own=client(learner)
    pub=LessonReportVersion.objects.create(booking=b,author=teacher,sequence=1,request_id=uuid4(),
        published=True,content={"topic":"Introducing yourself"})
    b.homework.create(definition={"title":"Greetings"},token=uuid4(),state="assigned")
    offer.state="suspended"
    offer.save(update_fields=["state"])
    c=own.get(url(b)).data["continuation"]
    assert c["profile"] is None and c["directory"] == "/language-learning/teachers"
    assert c["feedback"] and c["homework"]
    assert own.get(url(b)+"feedback/").data["publication"]["revision"] == pub.pk
    assert not FeedbackReadReceipt.objects.exists()
    offer.state="published"
    offer.save(update_fields=["state"])
    teacher.is_active=False
    teacher.save(update_fields=["is_active"])
    assert own.get(url(b)).data["continuation"]["profile"] is None


def test_same_teacher_two_languages_only_exact_booked_offer(setup, team):
    b, learner, _, en=setup
    release(team)
    fr=type(en).objects.get(pk=en.pk)
    fr.pk=None
    fr.language=Language.objects.get(pk="fr")
    fr.levels=["Discovery"]
    fr.save(force_insert=True)
    # Synthetic historical booking, not a newly opened French booking route.
    historic=type(b).objects.get(pk=b.pk)
    historic.pk=None
    historic.offer=fr
    historic.status="completed"
    historic.save(force_insert=True)
    own=client(learner)
    c=own.get(url(historic)).data["continuation"]
    assert c["code"]=="fr" and c["profile"]==f"/language-learning/languages/fr/teachers/{fr.pk}"
    fr.opted_in=False
    fr.save(update_fields=["opted_in"])
    assert own.get(url(historic)).data["continuation"]["profile"] is None
    fr.language.is_active=False
    fr.language.save(update_fields=["is_active"])
    c=own.get(url(historic)).data["continuation"]
    assert c["directory"] is None and c["profile"] is None
