import os
from datetime import timedelta
from uuid import uuid4
import pytest
from django.utils import timezone
from rest_framework.test import APIClient
from apps.profiles.attendance import merged,together,seconds
from apps.profiles.classroom_models import Classroom,ClassroomEvent
from apps.profiles.test_classroom import gate
from apps.profiles.test_lesson_extensions import live,ready,logged,calendar_offer_fixture,booked_lesson_fixture,url,ask,decide,race
from apps.profiles.test_classroom_activities import create,latest,target,action
from apps.users.tests.factories import UserFactory

pytestmark=pytest.mark.django_db


def test_interval_union_and_overlap():
    a=timezone.now()
    def span(i,j):return a+timedelta(seconds=i),a+timedelta(seconds=j)
    x=merged([span(9,21),span(0,10),span(25,40),span(9,21)])
    y=merged([span(5,14),span(16,35)])
    assert seconds(x)==36 and together(x,y)==24


def test_media_only_with_interruption_and_missing_observation(live):
    b,(t,l),paths,clock=live
    room=Classroom.objects.get()
    m=[[str(room.pk),p.split("/")[-2]] for p in paths]
    def observe(active,delta):
        clock[0]+=timedelta(seconds=delta)
        assert gate({"op":"observe","members":m,"active":active}).status_code==200
    path=url(b)+"attendance/"
    observe(m,5);observe(m,0);observe(m[:1],2);observe(m,3);observe(m,5)
    data=t.get(path).data
    assert data["teacher"]["connected_seconds"]==15
    assert data["learner"]["connected_seconds"]==10 and data["together_seconds"]==10
    assert data["learner"]["interruptions"]==1 and data["learner"]["reconnections"]==1
    observe(m,90)
    data=l.get(path).data
    assert data["learner"]["connected_seconds"]==10 and data["learner"]["incomplete"]
    assert "teacher" not in data and "together_seconds" not in data
    assert l.post(paths[1]+"depart/").status_code==204
    assert l.get(path).data["learner"]["state"]=="left"
    observe(m[:1],3)
    assert l.get(path).data["learner"]["connected_seconds"]==10


def test_legacy_join_is_not_a_measured_duration(live):
    b,(_,l),_,_=live
    ClassroomEvent.objects.update(verified_through=None)
    row=l.get(url(b)+"attendance/").data["learner"]
    assert row["first_joined"] and row["connected_seconds"] is None and row["incomplete"]


def test_replacement_does_not_extend_old_lease_or_count_waiting_room(ready,monkeypatch):
    b,student,_,_=ready;l=logged(student);path=url(b)+"classroom/";view=url(b)+"attendance/"
    clock=[b.start-timedelta(seconds=20)];monkeypatch.setattr(timezone,"now",lambda:clock[0])
    grant=l.post(path).data;room=str(Classroom.objects.get().pk);p=[room,grant["lease"]]
    gate({"op":"observe","members":[p],"active":[]})
    assert l.get(view).data["learner"]["first_joined"] is None
    gate({"op":"observe","members":[p],"active":[p]});clock[0]+=timedelta(seconds=5)
    gate({"op":"observe","members":[p],"active":[p]})
    assert l.get(view).data["learner"]["connected_seconds"]==0
    clock[0]=b.start+timedelta(seconds=1)
    new=[room,l.post(path).data["lease"]]
    for _ in range(2):
        assert p in gate({"op":"observe","members":[p,new],"active":[p,new]}).json()["remove"]
        clock[0]+=timedelta(seconds=5)
    assert l.get(view).data["learner"]["connected_seconds"]==5
    clock[0]=b.end+timedelta(minutes=6)
    assert new in gate({"op":"observe","members":[new],"active":[new]}).json()["remove"]
    row=l.get(view).data["learner"]
    assert row["connected_seconds"]==5 and row["incomplete"] and row["state"]=="closed"


@pytest.mark.django_db(transaction=True)
def test_concurrent_confirmation_has_one_winner(ready):
    b,_,teacher,_=ready
    b.status="cancelled";b.save(update_fields=["status"])
    def confirm():
        return action(logged(teacher),url(b)+"attendance/",{"previous":None,"client_id":str(uuid4()),"outcome":"partial","explanation":"Reviewed the early finish."}).status_code
    assert sorted(race(confirm,confirm))==[200,409]
    assert b.attendance_reviews.count()==1


def test_no_admission_and_authorized_post_lesson_corrections(ready):
    b,learner,teacher,_=ready;path=url(b)+"attendance/"
    t,l=logged(teacher),logged(learner)
    row=l.get(path).data
    assert row["learner"]["state"]=="not_verified" and row["outcome"] is None
    payload={"previous":None,"client_id":str(uuid4()),"outcome":"technical","explanation":"Private teacher explanation."}
    assert APIClient().get(path).status_code==401
    for role in ("student","instructor"):
        other=logged(UserFactory(role=role))
        assert other.get(path).status_code==404 and action(other,path,payload).status_code==404
    assert action(l,path,payload).status_code==403
    assert action(t,path,payload).status_code==409
    b.status="cancelled";b.save(update_fields=["status"])
    assert l.get(path).data["outcome"] is None
    assert action(t,path,{**payload,"timestamp":"now"}).status_code==400
    assert action(t,path,payload).status_code==200
    assert action(t,path,payload).status_code==200 and b.attendance_reviews.count()==1
    stale={**payload,"outcome":"partial","client_id":str(uuid4())}
    assert action(t,path,stale).status_code==409
    assert action(t,path,{**stale,"previous":str(t.get(path).data["previous"])}).status_code==409
    result=l.get(path).data
    assert result["outcome"]=="technical" and "explanation" not in result and "Private teacher" not in str(result)
    assert b.attendance_reviews.count()==1 and b.attendance_reviews.filter(teacher=teacher).count()==1
    b.refresh_from_db();assert b.status=="cancelled"


def test_participation_ignores_drafts_and_teacher_only_ends(live):
    b,(t,l),(tp,lp),clock=live;view=url(b)+"attendance/";tp+="activities/";lp+="activities/"
    cmd=create("Private scratch","quiz",{"questions":[{"kind":"boolean","prompt":"True?","expected":["True"]}]})
    d=latest(action(t,tp,cmd))
    assert l.get(view).data["participation"]["started"]==0 and "Private scratch" not in str(l.get(view).data)
    a=latest(action(t,tp,target("start",d)))
    latest(action(t,tp,target("end",a)))
    cmd["client_id"]=str(uuid4());cmd["definition"]["title"]="Released practice"
    a=latest(action(t,tp,target("start",latest(action(t,tp,cmd)))))
    req=target("submit",a,answers=["True"])
    sent=latest(action(l,lp,req));latest(action(l,lp,req))
    p=l.get(view).data["participation"]
    assert (p["started"],p["ended"],p["completed"],p["responses"],p["correct"])==(2,1,1,1,0)
    assert p["work"][0]["score"] is None and not p["released_results"]
    a=latest(action(t,tp,target("end",sent)));latest(action(t,tp,target("release",a)))
    assert l.get(view).data["participation"]["work"][0]["score"]=={"correct":1,"possible":1}
    assert decide(live,ask(live).data["id"]).status_code==200
    clock[0]=b.end+timedelta(minutes=15)
    data=t.get(view).data
    assert data["minutes"]==30 and data["extra_minutes"]==15 and data["can_confirm"]
    assert data["learner"]["connected_seconds"]==0 and not data["outcome"]
    assert gate({"op":"observe","members":[]}).status_code==200
    assert data["closing_time"] == clock[0]
    # A simulated lesson in the standard suite must not opt into the local QA clock.
    assert data["local_qa"] is (os.environ["DJANGO_SETTINGS_MODULE"] == "classroom_settings")


@pytest.mark.parametrize("shared,teacher,learner,covered,expected",[
    (1440,True,True,True,"attended"),(1439,True,True,True,"partial"),
    (20,True,True,False,"review"),(0,False,False,False,"unknown"),
    (0,False,False,True,"not_held"),(0,False,True,True,"teacher_absent"),
    (0,True,False,True,"absent"),(0,True,True,True,"review")])
def test_automatic_evidence_policy(shared,teacher,learner,covered,expected):
    from apps.profiles.lesson_insights import policy
    def person(joined):return dict(first_joined=joined,connected_seconds=1500 if joined else None,incomplete=False)
    assert policy(shared,1440,person(teacher),person(learner),covered)==expected
    assert policy(0,1440,{**person(teacher),"incomplete":True},person(learner),covered)=="review"


def test_background_finalization_without_reports_or_browser(ready,monkeypatch,settings):
    from apps.profiles.lesson_insights import finalize_due
    from apps.profiles.classroom_models import LessonFinding,ObservationPeriod
    b,learner,teacher,_=ready
    settings.LESSON_ATTENDANCE_PERCENT=85
    ObservationPeriod.objects.create(start=b.start-timedelta(minutes=1),through=b.end)
    monkeypatch.setattr(timezone,"now",lambda:b.end+timedelta(hours=1))
    assert finalize_due()==1
    assert finalize_due()==0
    finding=LessonFinding.objects.get(booking=b)
    assert finding.outcome=="not_held" and finding.policy_percent==85
    path=url(b)+"attendance/"
    t,l=logged(teacher),logged(learner)
    request={"previous":None,"client_id":str(uuid4()),"outcome":"early_finish"}
    assert action(t,path,request).status_code==400
    assert action(l,path,{**request,"explanation":"private reason"}).status_code==403
    assert action(t,path,{**request,"explanation":"private reason"}).status_code==200
    row=l.get(path).data
    assert row["insights"]["automatic"]=="not_held" and row["insights"]["final"]=="early_finish"
    assert "private reason" not in str(row) and LessonFinding.objects.count()==1


def test_original_window_only_and_no_activity_requirement(ready,settings):
    from apps.profiles.lesson_insights import calculate
    from apps.profiles.classroom_models import ObservationPeriod
    b,_,_,_=ready
    b.extra_from,b.extra_until=b.end,b.end+timedelta(minutes=15)
    start=b.start
    person=dict(first_joined=start,connected_seconds=2100,incomplete=False)
    ObservationPeriod.objects.create(start=start,through=b.extra_until)
    for late,expected in [(6,"attended"),(7,"partial")]:
        spans=[(start+timedelta(minutes=late),b.extra_until)]
        f=calculate(b,b.extra_until,start,b.extra_until,person,person,spans,spans)
        assert f["outcome"]==expected and f["extra_seconds"]==900
        assert f["original_seconds"]==(30-late)*60
    assert not b.classroom_set.exists()


def test_observed_screen_track_and_signal_counts_survive_close(live):
    b,(t,l),(tp,lp),clock=live
    room=Classroom.objects.get()
    members=[[str(room.pk),p.split("/")[-2]] for p in (tp,lp)]
    for n in (0,5,5):
        clock[0]+=timedelta(seconds=n)
        assert gate({"op":"observe","members":members,"active":members,"sharing":members[:1]}).status_code==200
    assert gate({"op":"observe","members":members,"active":members,"sharing":[]}).status_code==200
    raised=dict(client_id=str(uuid4()),action="raise",target="learner",version=0)
    assert action(l,lp+"interactions/",raised).status_code==200
    assert action(l,lp+"interactions/",raised).status_code==200
    from apps.profiles.classroom import close_booking
    close_booking(b)
    metrics=l.get(url(b)+"attendance/").data["insights"]["resources"]
    assert (metrics["screen_segments"],metrics["screen_seconds"],metrics["raise"])==(1,10,1)


def test_rollback_and_restarted_finalizer(ready,monkeypatch):
    from django.db import transaction
    from apps.profiles.lesson_insights import finalize,finalize_due
    from apps.profiles.classroom_models import LessonFinding
    b,*_=ready
    monkeypatch.setattr(timezone,"now",lambda:b.end+timedelta(hours=2))
    with pytest.raises(RuntimeError),transaction.atomic():
        assert finalize(b.pk).outcome=="unknown"
        raise RuntimeError("Simulated worker interruption before commit")
    assert not LessonFinding.objects.filter(booking=b).exists()
    assert finalize_due()==1 and finalize_due()==0
    assert LessonFinding.objects.get(booking=b).outcome=="unknown"


def test_conversation_only_archive_preserves_automatic_outcome(live):
    from apps.profiles.lesson_insights import finalize_due
    from apps.profiles.classroom_models import ClassroomActivity, LessonFinding
    b,(teacher,learner),_,clock=live
    # Two verified media intervals over the scheduled lesson; no teaching artifacts.
    assert ClassroomEvent.objects.filter(room__booking=b,kind="joined").update(
        created_at=b.start,verified_through=b.end)==2
    clock[0]=b.end+timedelta(hours=1)
    assert finalize_due()==1
    assert LessonFinding.objects.get(booking=b).outcome=="attended"
    for participant in (teacher,learner):
        assert participant.get(url(b)+"materials/").status_code==200
        assert participant.get(url(b)+"attendance/").data["insights"]["automatic"]=="attended"
        assert participant.get(url(b)+"feedback/").data["publication"] is None
        assert participant.get(url(b)+"homework/").data["assignments"]==[]
    assert not any((b.report_versions.exists(),b.homework.exists(),b.attendance_reviews.exists(),
                    ClassroomActivity.objects.filter(room__booking=b).exists()))

