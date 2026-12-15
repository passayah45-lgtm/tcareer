"""Synthetic lessons only. No test reviews are seeded into public reputation."""
from concurrent.futures import ThreadPoolExecutor
import os
import subprocess
from pathlib import Path
from threading import Barrier

import pytest
from django.db import close_old_connections, connections
from django.utils import timezone

from apps.profiles import qa_timing
from apps.profiles.classroom_models import LessonFinding
from apps.profiles.education_models import TeacherRating
from apps.profiles.test_learning_languages import team, release  # noqa: F401
from apps.profiles.test_lesson_management import booked_lesson_fixture  # noqa: F401
from apps.profiles.test_teaching_calendar import calendar_offer_fixture  # noqa: F401
from apps.profiles.test_trial_booking import client
from apps.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db
PRIVATE = "/api/v1/english/study/reviews/"


def complete(b):
    b.status = "completed"
    b.save(update_fields=["status"])
    LessonFinding.objects.create(booking=b, scheduled_start=b.start, closed_at=timezone.now(),
        policy_percent=70, original_seconds=1200, outcome="attended")


def test_quality_is_scoped_to_offer_lesson_owner_and_publication(setup, team, monkeypatch):
    from apps.geo.models import Language
    monkeypatch.setattr(qa_timing, "model", lambda: None)
    b, learner, teacher, en = setup
    release(team)
    complete(b)
    ep = f"/api/v1/english/teachers/{en.pk}/"
    private = client(teacher)
    def summary():
        return client(None).get(ep, {"ratings":1}).data
    assert summary()["quality"] == {"language":"en","completed":1,"distribution":[0]*5}
    assert summary()["rating"] is None
    r=TeacherRating.objects.create(learner=learner, instructor=en.instructor, booking=b,
                                  stars=2, comment="Synthetic QA only", visible=True)
    assert summary()["rating"] == {"count":1,"average":2}
    assert summary()["quality"]["distribution"] == [0,1,0,0,0]
    assert client(None).get(ep+"reviews/?stars=2").data["count"] == 1
    assert client(None).get(ep+"reviews/?stars=5").data["count"] == 0
    assert client(None).get(ep+"reviews/?stars=0").status_code == 400
    result = private.get(PRIVATE+"?quality=1").data
    assert result["public"]["quality"] == summary()["quality"]
    for other in (learner, UserFactory(role="instructor"), team[0], team[1], team[2]):
        assert client(other).get(PRIVATE+"?quality=1").status_code == 403
    assert private.get(PRIVATE+"?quality=1&language=fr").status_code == 404
    fr=type(en).objects.get(pk=en.pk)
    fr.pk=None
    fr.language=Language.objects.get(pk="fr")
    fr.levels=["Discovery"]
    fr.save(force_insert=True)
    fp=f"/api/v1/learning/fr/teachers/{fr.pk}/"
    french=client(None).get(fp+"?ratings=1").data
    assert french["rating"] is None and french["quality"] == {"language":"fr","completed":0,"distribution":[0]*5}
    assert client(None).get(fp+"reviews/").data["count"] == 0
    assert client(None).get(f"/api/v1/learning/fr/teachers/{en.pk}/reviews/").status_code == 404
    assert private.get(PRIVATE+"?quality=1&language=fr").data["public"]["quality"] == french["quality"]
    for fields in ({"local_qa": True}, {"visible":False}, {"learner":teacher}):
        for k,v in fields.items():setattr(r,k,v)
        r.save()
        assert summary()["rating"] is None and summary()["quality"]["completed"] == 1
        r.learner, r.local_qa, r.visible = learner, False, True
    # Simulate an already documented foreign-language lesson, without enabling
    # foreign-language booking or review submission in the actual application.
    original=type(b).objects.get(pk=b.pk)
    original.pk=None
    original.offer=fr
    original.save(force_insert=True)
    complete(original)
    r.booking=original
    r.save()
    assert client(None).get(fp+"reviews/").data["count"]==1
    assert not summary()["rating"]
    assert client(learner).put(PRIVATE+f"booking/{b.pk}/", {"version":1,"stars":5}, format="json").status_code==409
    r.refresh_from_db()
    assert r.booking_id==original.pk and r.stars==2 and r.version==1
    staff=UserFactory(is_staff=True)
    from django.contrib.auth.models import Permission
    staff.user_permissions.add(Permission.objects.get(codename="moderate_teacher_rating"))
    assert client(staff).get(PRIVATE+"moderation/").data["count"]==0
    assert client(staff).post(PRIVATE+str(r.pk)+"/",{"action":"hide","version":1,"text":"QA"},format="json").status_code==404
    fr.state="suspended";fr.save()
    assert client(None).get(fp+"reviews/").status_code==404
    assert private.get(PRIVATE+"?quality=1&language=fr").data["public"] is None
    admin=UserFactory(is_superuser=True,is_staff=True)
    assert client(admin).get(PRIVATE+"moderation/").status_code == 403
    session=client(admin)
    directory="/api/v1/staff/workspaces/"
    def links():
        return session.get(directory).data["navigation"]["links"]
    assert "Review moderation" not in links()
    permission=Permission.objects.get(content_type__app_label="profiles",codename="moderate_teacher_rating")
    from django.contrib.auth.models import Group
    group=Group.objects.create(name="QA English rating moderators")
    group.permissions.add(permission)
    admin.groups.add(group)
    assert session.get(PRIVATE+"moderation/").status_code == 200
    assert links()["Review moderation"] == "/review/english-teacher-ratings"
    admin.groups.remove(group)
    assert session.get(PRIVATE+"moderation/").status_code == 403
    assert "Review moderation" not in links()


@pytest.mark.django_db(transaction=True)
def test_simultaneous_review_has_one_version_and_event(setup, monkeypatch):
    monkeypatch.setattr(qa_timing, "model", lambda:None)
    b,l,_,_=setup
    complete(b)
    barrier=Barrier(2)
    def write(stars):
        close_old_connections()
        try:
            c=client(l)
            barrier.wait(timeout=15)
            return c.put(PRIVATE+f"booking/{b.pk}/", {"version":0,"stars":stars}, format="json").status_code
        finally:
            connections.close_all()
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(write,[2,5]))==[200,409]
    review=TeacherRating.objects.get(booking=b)
    assert review.version==1 and not review.visible and review.events.filter(kind="write").count()==1


@pytest.mark.skipif(os.environ.get("TCAREER_QUALITY_BROWSER")!="1",reason="requires the isolated combined UI and Chrome/Edge")
@pytest.mark.django_db(transaction=True)
def test_public_quality_browser(setup,live_server,monkeypatch):
    monkeypatch.setattr(qa_timing,"model",lambda:None)
    b,learner,_,offer=setup
    complete(b)
    TeacherRating.objects.create(learner=learner, instructor=offer.instructor, booking=b,
        stars=2, comment="Synthetic lesson review for testing.", visible=True)
    subprocess.run(["node","tests/teacher-quality.mjs"],check=True,timeout=120,
        cwd=Path(__file__).resolve().parents[3]/"frontend",
        env={**os.environ,"TCAREER_QUALITY_API":live_server.url,"TCAREER_QUALITY_OFFER":str(offer.pk)})
