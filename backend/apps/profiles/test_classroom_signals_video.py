from datetime import timedelta
from uuid import uuid4
import pytest
from apps.profiles.test_lesson_extensions import (live,ready,calendar_offer_fixture,booked_lesson_fixture,
    action,ask,decide,logged,url,race,create_other,post,payload)
from apps.profiles.test_lesson_files import stage
from apps.profiles.classroom_models import Classroom,ClassroomAttachment
from apps.users.tests.factories import UserFactory

pytestmark=pytest.mark.django_db


def command(action_,target,version):
    return {"action":action_,"target":target,"version":version,"client_id":str(uuid4())}


def test_reaction_inbox_scoped_ordered_acknowledged_and_ephemeral(live):
    b,(t,l),(tp,lp),clock=live
    def inbox(c,p):return c.post(p+"renew/").data["interactions"]["inbox"]
    for i,label in enumerate(("understood","question")):
        event=command(label,"teacher",i)
        for _ in range(2):assert action(t,tp+"interactions/",event).status_code==200
        clock[0]+=timedelta(seconds=5)
    assert inbox(t,tp)==[]
    assert [e["value"] for e in inbox(l,lp)]==["understood","question"]
    assert action(t,tp+"interactions/",{"seen":2}).status_code==204
    assert len(inbox(l,lp))==2
    ack=action(l,lp+"interactions/",{"seen":1})
    assert ack.status_code==204 and ack.content==b""
    assert [e["value"] for e in inbox(l,lp)]==["question"]
    entry=l.post(url(b)+"classroom/").data
    assert entry["interactions"]["inbox"]==[]
    assert action(l,lp+"interactions/",{"seen":2}).status_code==403
    lp=url(b)+"classroom/"+entry["lease"]+"/"
    assert action(t,tp+"interactions/",command("repeat","teacher",2)).status_code==200
    clock[0]+=timedelta(seconds=33)
    assert inbox(l,lp)==[]


def test_signals_authority_reentry_repeat_and_depart(live):
    b,(teacher,learner),(t,l),now=live
    lpath=l+"interactions/";raise_hand=command("raise","learner",0)
    assert action(teacher,lpath,raise_hand).status_code==404
    assert action(logged(UserFactory()),lpath,raise_hand).status_code==404
    assert action(learner,lpath,command("lower","teacher",0)).status_code==403
    assert action(learner,lpath,raise_hand).data["learner"]["hand"]=="raised"
    assert action(learner,lpath,raise_hand).data["version"]==1
    assert teacher.post(t+"renew/").data["interactions"]["learner"]["hand"]=="raised"
    assert learner.post(l+"release/").status_code==204
    data=learner.post(url(b)+"classroom/").data
    assert data["interactions"]["learner"]["hand"]=="raised"
    assert action(learner,lpath,raise_hand).status_code==403
    l=url(b)+"classroom/"+data["lease"]+"/"
    ack=command("acknowledge","learner",1)
    assert action(teacher,t+"interactions/",ack).data["learner"]["hand"]=="acknowledged"
    assert action(learner,l+"interactions/",raise_hand).status_code==409
    now[0]+=timedelta(seconds=1)
    assert action(learner,l+"interactions/",command("raise","learner",2)).status_code==200
    react=command("question","learner",0)
    for _ in range(2):
        res=action(learner,l+"interactions/",react)
        assert res.data["learner"]=={"hand":"raised","hand_version":3,"reaction":"question","reaction_version":1}
    assert action(learner,l+"interactions/",command("finished","learner",1)).status_code==429
    now[0]+=timedelta(seconds=7)
    assert teacher.post(t+"renew/").data["interactions"]["learner"]["reaction"] is None
    assert learner.post(l+"depart/").status_code==204
    assert teacher.post(t+"renew/").data["interactions"]["learner"]["hand"]=="lowered"


@pytest.mark.django_db(transaction=True)
def test_concurrent_hand_transitions(ready):
    b,student,_,_=ready;family=str(uuid4());root=url(b)+"classroom/"
    path=root+logged(student,family).post(root).data["lease"]+"/interactions/"
    def raise_it():return action(logged(student,family),path,command("raise","learner",0)).status_code
    assert sorted(race(raise_it,raise_it))==[200,409]


def test_lower_before_cooldown_preserves_hand_then_notifies_peer(live):
    _,(teacher,learner),(t,l),clock=live
    path=l+"interactions/"
    assert action(learner,path,command("raise","learner",0)).status_code==200
    lower=command("lower","learner",1)
    clock[0]+=timedelta(milliseconds=740)
    assert action(learner,path,lower).status_code==429
    assert teacher.post(t+"renew/").data["interactions"]["learner"]["hand"]=="raised"
    clock[0]+=timedelta(milliseconds=20)
    assert action(learner,path,lower).status_code==200
    assert teacher.post(t+"renew/").data["interactions"]["learner"]["hand"]=="lowered"


@pytest.mark.parametrize("ext",["mp4","webm"])
def test_private_video_lifecycle(live,settings,tmp_path,ext,caplog,monkeypatch):
    from apps.profiles.lesson_files import logger
    from video_fixtures import clip
    settings.CLASSROOM_FILES_ROOT=tmp_path
    b,clients,paths,clock=live
    if ext=="mp4":
        assert decide(live,ask(live).data["id"]).status_code==200
        clock[0]=b.end+timedelta(seconds=1)
    else:
        clock[0]=b.start-timedelta(minutes=1)
    path=paths[0]+"chat/";data=clip(ext);key=uuid4()
    settings.CLASSROOM_VIDEO_SECONDS=1
    assert stage(clients[0],path,"exercise."+ext,data,key).status_code==400
    settings.CLASSROOM_VIDEO_SECONDS=300
    settings.CLASSROOM_VIDEO_BYTES=len(data)-1
    assert stage(clients[0],path,"exercise."+ext,data,key).status_code==400
    settings.CLASSROOM_VIDEO_BYTES=50*1024**2
    assert stage(clients[0],path,"wrong."+ext,b"not a video").status_code==400
    monkeypatch.setattr(logger,"disabled",False)
    with caplog.at_level("INFO",logger=logger.name):
        result=stage(clients[0],path,"exercise."+ext,data,key)
    assert result.status_code==201, (ext,len(data),result.status_code,
        [getattr(record,"failure_class",None) for record in caplog.records if record.name==logger.name])
    assert 2900<=result.data["duration_ms"]<=3100
    assert stage(clients[0],path,"exercise."+ext,data,key).data==result.data
    row=ClassroomAttachment.objects.get()
    link=url(b)+f"materials/{row.room_id}/files/{row.pk}/"
    assert clients[1].get(link,HTTP_RANGE="bytes=0-9").status_code==404
    assert action(clients[0],path,{"client_id":str(uuid4()),"attachments":[str(row.pk)]}).status_code==201
    assert action(clients[1],paths[1]+"interactions/",command("raise","learner",0)).status_code==200
    assert logged(UserFactory()).get(link,HTTP_RANGE="bytes=3-9").status_code==404
    other=create_other(b,start=b.end+timedelta(hours=1))
    assert clients[0].get(link.replace(str(b.pk),str(other.pk)),HTTP_RANGE="bytes=3-9").status_code==404
    if ext=="mp4":
        clock[0]=b.end+timedelta(minutes=15)
    else:
        assert post(b,b.instructor.user,payload(b,b.instructor.user,"cancel",urgent=True,reason="Fixture")).status_code==200
        assert not Classroom.objects.get(pk=row.room_id).interaction_state
    for c,p in zip(clients,paths):
        assert action(c,p+"interactions/",command("question","learner",0)).status_code==403
        assert stage(c,p+"chat/","new."+ext,data).status_code==403
        for spec,expected in [("bytes=3-9",data[3:10]),("bytes=-8",data[-8:]),("bytes=5-",data[5:])]:
            response=c.get(link,HTTP_RANGE=spec)
            assert response.status_code==206 and b"".join(response.streaming_content)==expected
        assert c.get(link,HTTP_RANGE="bytes=999999999-").status_code==416
