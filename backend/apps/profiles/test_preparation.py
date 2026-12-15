from datetime import timedelta

import pytest
from django.utils import timezone
from apps.audit.models import AuditLog
from apps.profiles.classroom_models import Classroom, PreparationNote
from apps.profiles.test_lesson_management import booked_lesson_fixture, url, LATER, START, ROOT
from apps.profiles.test_teaching_calendar import calendar_offer_fixture
from apps.profiles.test_trial_booking import client, inputs, send
from apps.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_private_note_binding_and_stale_save(setup):
    b, learner, teacher, _ = setup
    target = url(b)+"preparation/"
    c = client(teacher)
    first = c.get(target)
    assert first.data == {"body":"", "token":None} and "no-store" in first["Cache-Control"]
    payload = {"body":"Private warm-up for this learner", "token":None}
    saved = c.put(target,payload,format="json")
    assert saved.status_code == 200 and saved.data["token"]
    assert c.get(target).data == saved.data
    assert c.put(target,{**payload,"body":"stale"},format="json").status_code == 409
    assert c.put(target,{**saved.data,"token":str(saved.data["token"]),"body":"x"*4001},format="json").status_code == 400
    for actor, status in [(learner,403),(UserFactory(role="instructor"),404),(None,401)]:
        assert client(actor).get(target).status_code == status
        assert client(actor).put(target,payload,format="json").status_code == status
    assert payload["body"] not in str(client(learner).get(url(b)).data)
    assert payload["body"] not in str(list(AuditLog.objects.filter(action="lesson_preparation_saved").values()))
    assert PreparationNote.objects.get(booking=b).body == payload["body"] and not Classroom.objects.exists()


def test_multiple_lessons_and_expired_destination(setup,monkeypatch):
    b, learner, teacher, offer = setup
    assert send(learner,inputs(offer,LATER)).status_code == 201
    monkeypatch.setattr(timezone,"now",lambda:START+timedelta(hours=1))
    c=client(teacher)
    ended=c.get(url(b)).data
    upcoming=c.get(ROOT).data["results"]
    assert len(upcoming)==1 and upcoming[0]["id"]!=str(b.pk)
    assert ended["entry_state"]=="ended" and str(ended["next_lesson"])==upcoming[0]["id"]
    assert ended["teacher_name"]==offer.display_name and ended["learner_name"]=="Demo Reader"
    assert teacher.email not in str(upcoming) and learner.email not in str(ended)
    paragraphs="Warm-up\n\nDiscuss the example.\nNext lesson:"
    response=c.put(url(b)+"preparation/",{"body":paragraphs,"token":None},format="json")
    assert response.status_code==200 and c.get(url(b)+"preparation/").data["body"]==paragraphs
    assert c.get(url(b)).data["entry_state"]=="ended"
    def ids(view):
        return [row["id"] for row in c.get(ROOT, {"view":view}).data["results"]]
    assert ids("scheduled")==[upcoming[0]["id"]] and ids("ended")==[str(b.pk)]
    monkeypatch.setattr(timezone,"now",lambda:START)
    assert ids("in_progress")==[str(b.pk)] and str(b.pk) not in ids("scheduled")
    b.status="cancelled"
    b.save(update_fields=["status"])
    assert ids("cancelled")==[str(b.pk)] and not ids("in_progress")
    assert c.put(url(b)+"preparation/",{"body":"changed","token":response.data["token"]},format="json").status_code==409
    assert c.get(url(b)+"preparation/").data["body"]==paragraphs
    assert not Classroom.objects.exists()


def test_failed_audit_rolls_back_note(setup,monkeypatch):
    b, _, teacher, _ = setup
    def fail(**kwargs):
        raise RuntimeError("test audit unavailable")
    monkeypatch.setattr(AuditLog.objects,"create",fail)
    c=client(teacher)
    c.raise_request_exception=False
    response=c.put(url(b)+"preparation/",{"body":"Uncommitted draft","token":None},format="json")
    assert response.status_code==500 and not PreparationNote.objects.filter(booking=b).exists()
