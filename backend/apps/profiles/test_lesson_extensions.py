from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from django.db import IntegrityError, connections, transaction
from django.utils import timezone
from rest_framework.test import APIClient
from apps.users.tests.factories import UserFactory
from apps.profiles.booking_models import TrialBooking
from apps.profiles.classroom_models import Classroom,ClassroomLease,LessonExtension
from apps.profiles.test_classroom import ready, logged, gate
from apps.profiles.test_lesson_management import ROOT, booked_lesson_fixture, url, post, payload, proposal
from apps.profiles.test_teaching_calendar import calendar_offer_fixture
from apps.profiles.test_notebook import store, challenge

pytestmark=pytest.mark.django_db


@pytest.fixture
def live(ready,monkeypatch):
    b,l,t,_=ready
    clock=[b.end-timedelta(minutes=4)]
    monkeypatch.setattr(timezone,"now",lambda:clock[0])
    clients=[logged(t),logged(l)]
    root=url(b)+"classroom/"
    paths=[root+c.post(root).data["lease"]+"/" for c in clients]
    members=[[str(Classroom.objects.get().pk),p.split("/")[-2]] for p in paths]
    assert gate({"op":"observe","members":members,"active":members}).json()=={"remove":[]}
    return b,clients,paths,clock


def action(c,path,data):
    return c.post(path,data,format="json")


def ask(live,i=0,minutes=15,**d):
    _,clients,paths,_=live
    return action(clients[i],paths[i]+"extensions/",{"minutes":minutes,"reason":"internet",**d})


def decide(live,key,i=1,decision="accept"):
    _,clients,paths,_=live
    return action(clients[i],paths[i]+f"extensions/{key}/decision/",{"decision":decision})


@pytest.mark.parametrize("minutes,who",[(15,0),(30,1),(35,0),(40,1),(45,0)])
def test_mutual_consent_deadline_and_read_only(live,minutes,who):
    b,clients,paths,clock=live
    stamp=(b.start,b.end,b.minutes,b.price)
    req=ask(live,who,minutes,reason="other",explanation="Practise the final example.")
    assert req.status_code==200,req.data
    key=req.data["id"]
    assert decide(live,key,who).status_code==403
    assert clients[1-who].post(paths[1-who]+"renew/").data["extension"]["mine"] is False
    assert decide(live,key,1-who).data["status"]=="accepted"
    assert decide(live,key,1-who).status_code==409 and ask(live).status_code==409
    until=b.end+timedelta(minutes=minutes)
    b.refresh_from_db()
    assert (b.extra_from,b.extra_until)==(b.end,until) and (b.start,b.end,b.minutes,b.price)==stamp
    clock[0]=b.end+timedelta(seconds=1)
    for i,c in enumerate(clients):
        assert c.post(paths[i]+"renew/").data["access_end"]==until
        assert c.get(ROOT,{"view":"in_progress"}).data["results"][0]["classroom_until"]==until
        entry=c.post(url(b)+"classroom/").data
        paths[i]=url(b)+"classroom/"+entry["lease"]+"/"
        assert entry["end"]==until and entry["extension"]["status"]=="accepted"
    ticket=clients[0].post(paths[0]+"document/",{"challenge":challenge},format="json").data["grant"]
    assert store(ticket,"save",base=0,snapshot="AQI=").status_code==200
    clock[0]=until
    assert store(ticket,"save",base=1,snapshot="AwQ=").status_code==403
    for i,c in enumerate(clients):
        assert c.post(paths[i]+"renew/").status_code==403 and c.post(url(b)+"classroom/").status_code==403
        assert not c.get(ROOT,{"view":"in_progress"}).data["results"]
        assert c.get(url(b)+"materials/").data["snapshot"]=="AQI="
    assert Classroom.objects.count()==1 and b.status=="confirmed"


def test_invalid_window_decline_privacy(live):
    b,clients,paths,clock=live
    clock[0]=b.end-timedelta(minutes=5,seconds=1)
    assert ask(live).status_code==409
    clock[0]=b.end-timedelta(minutes=5)
    for data in ({"minutes":16},{"reason":"other"},{"reason":"other","explanation":"  "},
                 {"reason":""},{"reason":"other","explanation":"x"*241},{"reason":"made-up"},{"clock":"now"}):
        assert ask(live,**data).status_code==400
    data={"minutes":15,"reason":"internet"}
    for c,status in [(APIClient(),401),(logged(UserFactory(role="student")),404),(clients[1],404),
                     (logged(b.instructor.user),403)]:
        assert action(c,paths[0]+"extensions/",data).status_code==status
    key=ask(live,1).data["id"]
    assert decide(live,key,0,"decline").data["status"]=="declined"
    assert ask(live).status_code==409 and decide(live,key,0).status_code==409
    b.refresh_from_db()
    assert b.extra_until is None and LessonExtension.objects.count()==1


def test_verification_window_caps_grace_and_reconnect(live):
    b, clients, paths, clock = live
    # Local midnight is one minute after the scheduled end.
    with timezone.override(timezone.get_fixed_timezone(-571)):
        b.instructor.verified_until = timezone.localdate()
        b.instructor.save(update_fields=["verified_until"])
        cutoff = b.end + timedelta(minutes=1)
        clock[0] = b.end - timedelta(seconds=5)
        renewal = clients[0].post(paths[0] + "renew/")
        assert renewal.data["access_end"] == cutoff
        assert renewal.data["extension"]["status"] == "unavailable"
        assert ask(live).status_code == 409
        assert not LessonExtension.objects.exists()
        import jwt
        grant = clients[1].post(url(b) + "classroom/").data["token"]
        claims = jwt.decode(grant, "s"*64, algorithms=["HS256"],
                            options={"verify_exp": False, "verify_nbf": False})
        assert claims["exp"] == int(cutoff.timestamp())
        clock[0] = cutoff
        assert clients[0].post(paths[0] + "renew/").status_code == 403


def test_verification_window_changed_before_extension_consent(live):
    b, clients, paths, _ = live
    with timezone.override(timezone.get_fixed_timezone(-585)):
        key = ask(live, minutes=30).data["id"]
        b.instructor.verified_until = timezone.localdate()
        b.instructor.save(update_fields=["verified_until"])
        assert decide(live, key).data["status"] == "conflicted"
        b.refresh_from_db()
        assert b.extra_until is None and b.status == "confirmed"
        assert clients[1].post(paths[1] + "renew/").status_code == 200


def test_verification_window_exact_extension_boundary(live):
    b, *_ = live
    with timezone.override(timezone.get_fixed_timezone(-585)):
        b.instructor.verified_until = timezone.localdate()
        b.instructor.save(update_fields=["verified_until"])
        key = ask(live, minutes=15).data["id"]
        assert decide(live, key).data["status"] == "accepted"


def test_expiry(live):
    b,clients,paths,clock=live
    key=ask(live).data["id"]
    clock[0]=b.end
    assert decide(live,key).status_code==409
    gate({"op":"observe","members":[]})
    assert LessonExtension.objects.get().status=="expired"
    assert clients[0].post(paths[0]+"renew/").data["access_end"]==b.end+timedelta(minutes=5)


def test_pending_decision_waits_for_rejoined_lease(live):
    b,clients,paths,_=live
    key=ask(live,1).data["id"]
    clients[0].post(paths[0]+"depart/")
    root=url(b)+"classroom/"
    receipt=clients[0].post(root).data
    paths[0]=root+receipt["lease"]+"/"
    assert receipt["extension"]["status"]=="pending" and not receipt["extension"]["can_act"]
    assert decide(live,key,0).status_code==403
    pair=[[str(Classroom.objects.get().pk),p.split("/")[-2]] for p in paths]
    assert gate({"op":"observe","members":pair,"active":pair}).json()["remove"]==[]
    assert clients[0].post(paths[0]+"renew/").data["extension"]["can_act"]
    assert decide(live,key,0).data["status"]=="accepted"


def create_other(b,learner=None,instructor=None,start=None):
    return TrialBooking.objects.create(instructor=instructor or b.instructor,learner=learner or b.learner,
        offer=b.offer,start=start or b.end,end=(start or b.end)+timedelta(minutes=30),teacher_name=b.teacher_name,
        teacher_timezone="UTC",learner_timezone="UTC",minutes=30,price=0,currency="USD",offer_revision=b.offer_revision)


@pytest.mark.parametrize("same_teacher",[True,False])
def test_new_conflict_rechecked(live,same_teacher):
    b,*_=live
    key=ask(live).data["id"]
    if same_teacher:create_other(b,learner=UserFactory(role="student"))
    else:
        from apps.profiles.models import InstructorProfile
        teacher=UserFactory(role="instructor")
        profile,_=InstructorProfile.objects.get_or_create(user=teacher)
        create_other(b,instructor=profile)
    response=decide(live,key)
    assert response.data["status"]=="conflicted" and b.extra_until is None
    assert "booking" not in response.data


def race(*calls):
    barrier=Barrier(len(calls))
    def run(call):
        try:
            barrier.wait(timeout=10)
            return call()
        finally:connections.close_all()
    with ThreadPoolExecutor(max_workers=len(calls)) as pool:
        return list(pool.map(run,calls))


@pytest.mark.django_db(transaction=True)
def test_crossed_requests_and_booking_race(live):
    b,*_=live
    assert sorted(race(lambda:ask(live).status_code,lambda:ask(live,1).status_code))==[200,409]
    row=LessonExtension.objects.get()
    def book():
        try:
            with transaction.atomic():create_other(b)
            return "booked"
        except IntegrityError:return "occupied"
    decision,outcome=race(lambda:decide(live,row.pk,int(row.requester_id!=b.learner_id)).data["status"],book)
    assert (decision,outcome) in [("accepted","occupied"),("conflicted","booked")]
    b.refresh_from_db()
    if outcome=="occupied":
        assert create_other(b,start=b.extra_until).status=="confirmed"


@pytest.mark.django_db(transaction=True)
def test_move_racing_acceptance_is_disjoint(live):
    b,*_=live
    later=create_other(b,start=b.end+timedelta(hours=2))
    key=ask(live).data["id"]
    def move():
        try:
            with transaction.atomic():
                TrialBooking.objects.filter(pk=later.pk).update(scheduled_start=b.end,scheduled_end=b.end+timedelta(minutes=30))
            return "moved"
        except IntegrityError:return "occupied"
    result,outcome=race(lambda:decide(live,key).data["status"],move)
    assert (result,outcome) in [("accepted","occupied"),("conflicted","moved")]


def test_conflict_at_request_and_adjacent_boundary(live):
    b,*_=live
    create_other(b,start=b.end+timedelta(minutes=15))
    blocked=ask(live,minutes=30)
    assert blocked.status_code==409 and blocked.json()["errors"]["code"]=="extension_conflict"
    assert not LessonExtension.objects.exists()
    assert decide(live,ask(live).data["id"]).data["status"]=="accepted"
    with pytest.raises(IntegrityError),transaction.atomic():
        TrialBooking.objects.filter(pk=b.pk).update(price=9)
    with pytest.raises(IntegrityError),transaction.atomic():
        TrialBooking.objects.filter(pk=b.pk).update(extra_from=None,extra_until=None)
