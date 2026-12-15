from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import os
from django.conf import settings as django_settings
from django.db import connection
from django.db import connections

import pytest
from django.utils import timezone
from rest_framework.test import APIClient
from apps.profiles import qa_timing
from apps.profiles.classroom_models import Classroom, ClassroomLease, TeachingPage
from apps.profiles.test_classroom import ready, logged, gate
from apps.profiles.test_teaching_calendar import calendar_offer_fixture
from apps.profiles.test_lesson_management import ROOT, booked_lesson_fixture, url, post, payload, proposal
from apps.users.tests.factories import UserFactory
from qa_clock.models import ReviewClock

pytestmark=pytest.mark.django_db

@pytest.fixture
def review(ready,settings):
    b,l,t,_=ready
    settings.CLASSROOM_REVIEW_CLOCK=True
    assert os.environ["DJANGO_SETTINGS_MODULE"]=="classroom_settings"
    assert qa_timing.model() is ReviewClock, (django_settings.SETTINGS_MODULE,
        tuple(connection.settings_dict[k] for k in ("HOST","PORT","NAME")))
    return b,l,t,ReviewClock.objects.create(booking=b,wait_until=timezone.now()+timedelta(days=1))

def observe(members,active):
    return gate({"op":"observe","members":members,"active":active}).json()["remove"]


@pytest.mark.parametrize("change",["cancel","move"])
def test_extension_on_qa_clock_revoked_by_booking_change(review,change,monkeypatch):
    b,l,t,clock=review
    now=b.start-timedelta(days=2)
    monkeypatch.setattr(timezone,"now",lambda:now)
    clock.extension_case="teacher-accept";clock.wait_until=b.start
    clock.save(update_fields=["extension_case","wait_until"])
    root=url(b)+"classroom/"
    a,c=logged(t),logged(l)
    leases=[client.post(root).data["lease"] for client in (a,c)]
    members=[[str(Classroom.objects.get().pk),lease] for lease in leases]
    assert observe(members,members)==[]
    clock.refresh_from_db()
    assert qa_timing.deadline(clock)==now+timedelta(minutes=4)
    req=a.post(root+leases[0]+"/extensions/",{"minutes":15,"reason":"activities"},format="json")
    receipt=c.post(root+leases[1]+"/extensions/"+req.data["id"]+"/decision/",{"decision":"accept"},format="json")
    assert receipt.data["status"]=="accepted"
    now+=timedelta(minutes=5)
    for client,lease in zip((a,c),leases):
        assert client.post(root+lease+"/renew/").data["end"]==clock.started_at+timedelta(minutes=45)
        card=client.get(ROOT,{"view":"in_progress"}).data["results"][0]
        assert card["returning"] and card["classroom_open"]
    if change=="move":
        p=proposal(b,t)
        response=post(b,l,payload(b,l,"accept",proposal=p))
    else:
        response=post(b,t,payload(b,t,"cancel",reason="Local test",urgent=True))
    assert response.status_code==200
    for client,lease in zip((a,c),leases):
        assert client.post(root+lease+"/renew/").status_code==403
    assert Classroom.objects.get().closed
    from apps.profiles.classroom_models import LessonExtension
    assert LessonExtension.objects.get().status=="accepted"

@pytest.mark.django_db(transaction=True)
def test_concurrent_observations_cannot_restart_clock(review):
    b,_,_,clock=review
    start=timezone.now()
    candidates=[start,start+timedelta(milliseconds=250)]
    barrier=Barrier(2)
    def observe_once(instant):
        try:
            barrier.wait(timeout=10)
            qa_timing.observed_both(b.pk,instant)
            return ReviewClock.objects.get(pk=b.pk).started_at
        finally:
            connections.close_all()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(observe_once,candidates))
    clock.refresh_from_db()
    assert clock.started_at in candidates
    assert results==[clock.started_at,clock.started_at]
    assert ReviewClock.objects.filter(booking=b).count()==1

@pytest.mark.parametrize("teacher_first",[True,False])
def test_wait_then_start_once_and_expire(review,teacher_first,monkeypatch):
    b,l,t,clock=review
    now=b.end+timedelta(hours=2)
    monkeypatch.setattr(timezone,"now",lambda:now)
    a,c=[logged(u) for u in ((t,l) if teacher_first else (l,t))]
    root=url(b)+"classroom/"
    assert a.get(url(b)).data["entry_state"]=="open"
    for client in (a,c):
        row=next(r for r in client.get(ROOT,{"view":"upcoming"}).data["results"] if r["id"]==str(b.pk))
        assert row["local_review"] and row["entry_state"]=="open"
        assert not any(r["id"]==str(b.pk) for r in client.get(ROOT,{"view":"past"}).data["results"])
    one=a.post(root,{},format="json").data
    room=Classroom.objects.get()
    assert one["qa_phase"]=="waiting" and one["qa_started_at"] is None
    x=[str(room.pk),one["lease"]]
    assert not observe([x],[x])
    two=c.post(root,{},format="json").data
    y=[str(room.pk),two["lease"]]
    for active in [[],[x],[y],[x,x]]:
        assert not observe([x,y],active)
        clock.refresh_from_db()
        assert clock.started_at is None
    assert not observe([x,y],[x,y])
    started=now
    clock.refresh_from_db()
    assert clock.started_at==started
    saved=TeachingPage.objects.create(room=room,number=1,snapshot=b"private QA fixture")
    for minutes in [0,20,25,29]:
        now=started+timedelta(minutes=minutes)
        for client,grant in [(a,one),(c,two)]:
            res=client.post(root+grant["lease"]+"/renew/")
            assert res.status_code==200 and res.data["qa_phase"]=="active"
            assert res.data["qa_started_at"]==started
            assert res.data["end"]-res.data["now"]==timedelta(minutes=30-minutes)
            rows=client.get(ROOT,{"view":"in_progress"}).data["results"]
            card=next(r for r in rows if r["id"]==str(b.pk))
            assert card["classroom_open"] and card["returning"]
            assert card["classroom_until"]==res.data["access_end"]
            assert not any(r["id"]==str(b.pk) for r in client.get(ROOT,{"view":"upcoming"}).data["results"])
        assert not observe([x,y],[x])
        assert not observe([x,y],[x,y])
    newer=logged(t if teacher_first else l).post(root,{},format="json")
    assert newer.data["qa_started_at"]==started and Classroom.objects.count()==1
    assert observe([x,y],[x,y])==[x]
    now=started+timedelta(minutes=30)
    assert sorted(observe([x,y],[x,y]))==sorted([x,y])
    assert a.post(root).status_code==403 and c.post(root).status_code==403
    assert a.get(url(b)).data["entry_state"]=="ended" and not a.get(url(b)).data["classroom_open"]
    for client in (a,c):
        assert not client.get(ROOT,{"view":"in_progress"}).data["results"]
        assert not any(r["id"]==str(b.pk) for r in client.get(ROOT,{"view":"upcoming"}).data["results"])
        row=next(r for r in client.get(ROOT,{"view":"past"}).data["results"] if r["id"]==str(b.pk))
        assert row["entry_state"]=="ended" and row["status"]=="confirmed"
    clock.refresh_from_db();b.refresh_from_db();saved.refresh_from_db()
    assert clock.started_at==started and b.status=="confirmed" and bytes(saved.snapshot)==b"private QA fixture"

def test_fail_closed(review,settings,monkeypatch):
    b,l,_,clock=review
    root=url(b)+"classroom/"
    assert APIClient().post(root).status_code==401
    assert logged(UserFactory(role="student")).post(root).status_code==404
    assert logged(l).post(root,{"qa":True},format="json").status_code==403
    settings.CLASSROOM_REVIEW_CLOCK=False
    assert logged(l).post(root).status_code==403
    settings.CLASSROOM_REVIEW_CLOCK=True
    monkeypatch.setattr(timezone,"now",lambda:clock.wait_until)
    assert logged(l).post(root).status_code==403
    monkeypatch.setenv("DJANGO_SETTINGS_MODULE","config.settings.production")
    assert qa_timing.model() is None and logged(l).post(root).status_code==403
    assert not ClassroomLease.objects.exists()

@pytest.mark.parametrize("action",["cancel","move"])
def test_review_clock_revocation(review,action,monkeypatch):
    b,l,t,clock=review
    monkeypatch.setattr(timezone,"now",lambda:b.start-timedelta(days=2))
    root=url(b)+"classroom/"
    assert logged(l).post(root).status_code==200
    if action=="cancel":
        assert post(b,t,payload(b,t,"cancel",reason="Local QA")).status_code==200
    else:
        p=proposal(b,t)
        assert logged(l).post(root).status_code==200
        assert post(b,l,payload(b,l,"accept",proposal=p)).status_code==200
    clock.refresh_from_db()
    assert clock.revoked and logged(l).post(root).status_code==403
