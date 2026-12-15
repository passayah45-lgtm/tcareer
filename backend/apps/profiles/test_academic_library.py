from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.contrib.auth.models import Permission
from django.db import close_old_connections
from apps.geo.models import Language
from apps.users.tests.factories import UserFactory
from apps.profiles.academics import PERMISSIONS
from apps.profiles.education_models import AcademicDecision, AcademicItem, AcademicRelease
from apps.profiles.test_trial_booking import client
from apps.profiles.test_lesson_extensions import live,ready,booked_lesson_fixture,calendar_offer_fixture,action
from apps.profiles.test_postlesson import ended,url

pytestmark=pytest.mark.django_db
BASE="/api/v1/english/study/"
DESK=BASE+"academic/desk/"
LIB=BASE+"academic/library/"
CONTENT=dict(title="Demo: greetings",level="A1",skills=["grammar"],pathway="general",
    objective="Use a greeting",source="Original",licence="Local QA",guidance="Private guide",
    definition=dict(title="Greetings",kind="grammar",instructions="Complete the greeting.",
        content=dict(questions=[dict(kind="blank",prompt="Good __!",expected=["morning"],explanation="Use morning.")])))


@pytest.fixture
def people():
    Language.objects.update_or_create(code="en",defaults=dict(is_content_language=True,is_active=True))
    users=[]
    # These fixtures represent the already-grandfathered Batch 3 users at cutover.
    from apps.users.staff_models import StaffAppointment, StaffDepartment
    department,_=StaffDepartment.objects.get_or_create(code="academic",defaults={"name":"Academic"})
    for role,name in zip(("academic_author","academic_reviewer","academic_publisher"),PERMISSIONS.values(),strict=True):
        u=UserFactory(is_staff=True)
        u.user_permissions.add(Permission.objects.get(content_type__app_label="profiles",codename=name.split(".")[1]))
        StaffAppointment.objects.create(holder=u,department=department,role=role,state="active",source="legacy")
        users.append(u)
    return *users,UserFactory()


def create(u,kind="resource",content=None):
    r=client(u).post(DESK,{"kind":kind,"content":content or CONTENT},format="json")
    assert r.status_code==201,r.data
    return r.data


def act(u,item,action,code=200,**fields):
    r=client(u).post(f"{DESK}{item['id']}/",dict(token=item["token"],action=action,**fields),format="json")
    assert r.status_code==code,r.data
    return r.data


def publish(people,kind="resource",data=None):
    a,r,p,_=people
    return act(p,act(r,act(a,create(a,kind,data),"submit"),"approve"),"publish")


def test_editorial_separation_changes_and_revision(people):
    a,r,p,s=people
    i=create(a)
    assert client(r).get(f"{DESK}{i['id']}/").status_code==404
    assert client(s).get(DESK).status_code==403
    assert client(None).get(LIB).status_code==401
    assert client(s).get(f"{LIB}{i['id']}/").status_code==404
    sent=act(a,i,"submit");act(a,i,"save",409,content=CONTENT)
    act(a,sent,"approve",403);act(p,sent,"publish",403)
    changes=act(r,sent,"changes",area="alignment",comment="Simplify the prompt.")
    assert changes["history"][0]["comment"]=="Simplify the prompt."
    approved=act(r,act(a,act(a,changes,"save",content=CONTENT),"submit"),"approve")
    live=act(p,approved,"publish")
    draft=act(a,live,"save",content={**CONTENT,"title":"Unpublished revision"})
    pub=client(s).get(f"{LIB}{i['id']}/").data
    assert pub["title"]==CONTENT["title"] and "Private guide" not in str(pub) and "morning" not in str(pub)
    next_live=act(p,act(r,act(a,draft,"submit"),"approve"),"publish")
    assert len(next_live["releases"])==2 and AcademicRelease.objects.get(number=1).content==live["content"]
    old=f"{DESK}{i['id']}/editions/1/"
    assert client(r).get(old).data["content"]==live["content"]
    assert client(s).get(old).status_code==403


def test_pinned_question_curriculum_history_and_archive(people):
    a,r,p,s=people
    meta={k:CONTENT[k] for k in ("title","objective","level","skills","pathway","source","licence")}
    question=publish(people,"question",{**meta,"question":CONTENT["definition"]["content"]["questions"][0]})
    assert client(s).get(f"{LIB}{question['id']}/").status_code==404
    item=publish(people,data={**CONTENT,"bank":[str(question["releases"][0]["id"])]})
    resource=client(s).get(f"{LIB}{item['id']}/").data["practice"]
    c=publish(people,"curriculum",{**meta,"audience":"Beginners","completion":"Finish the activity",
        "modules":[dict(title="First words",objective="Give a greeting",resources=[str(resource)])]})
    path=f"{LIB}{c['id']}/"
    assert not client(s).get(path).data["modules"][0]["resources"][0]["completed"]
    start=f"{BASE}practice/{resource}/start/"
    attempt=client(s).post(start).data;detail=f"{BASE}attempts/{attempt['id']}/"
    done=client(s).put(detail,dict(submit=True,version=1,answers=["morning","morning"]),format="json")
    assert done.data["result"]["correct"]==2
    assert client(s).get(path).data["modules"][0]["resources"][0]["completed"]
    act(p,item,"archive")
    assert client(s).post(start).status_code==404 and client(s).get(detail).data["retired"]
    assert client(a).get(detail).status_code==404
    assert client(s).get(path).data["modules"][0]["unavailable"]==1
    assert client(s).get(f"{LIB}{item['id']}/teaching-source/").status_code==403


def test_rollback_on_audit_failure(people):
    a,r,p,_=people
    approved=act(r,act(a,create(a),"submit"),"approve")
    with patch("apps.profiles.academics.event",side_effect=RuntimeError("test rollback")):
        act(p,approved,"publish",500)
    assert not AcademicRelease.objects.exists() and AcademicItem.objects.get().state=="approved"


def test_reader_actions_are_personal_and_read_only(people):
    author,_,_,learner=people
    other=UserFactory()
    item=publish(people)
    path=f"{LIB}{item['id']}/"
    rid=client(learner).get(path).data["practice"]
    meta={k:CONTENT[k] for k in ("title","objective","level","skills","pathway","source","licence")}
    plan=publish(people,"curriculum",{**meta,"audience":"Beginners","completion":"Finish the activity",
        "modules":[dict(title="Greetings",objective="Practise",resources=[str(rid)])]})
    plan_path=f"{LIB}{plan['id']}/"
    read=lambda u:client(u).get(plan_path).data
    first=read(learner)
    teacher=UserFactory(role="instructor")
    teaching=read(teacher)
    assert "following" not in teaching and "library_item" not in first["modules"][0]["resources"][0]
    taught=teaching["modules"][0]["resources"][0]
    assert str(taught["library_item"])==str(item["id"]) and "checkpoint" not in taught
    assert client(teacher).get(f"{LIB}{taught['library_item']}/").status_code==200
    assert client(teacher).get(DESK).status_code==403
    assert not first["following"] and "checkpoint" not in first["modules"][0]["resources"][0]
    seq=client(learner).get(BASE+"development/").data
    assert client(learner).post(BASE+"development/follow/",dict(edition=first["edition"],version=seq["version"]),format="json").status_code==200
    assert read(learner)["following"] and not read(other)["following"]
    a=client(learner).post(f"{BASE}practice/{rid}/start/").data
    for state in ("resume","review"):
        assert client(learner).get(path).data["checkpoint"]=={"state":state,"attempt":a["id"]}
        assert read(learner)["modules"][0]["resources"][0]["checkpoint"]["state"]==state
        assert "checkpoint" not in client(other).get(path).data and "checkpoint" not in client(author).get(path).data
        assert not read(other)["modules"][0]["resources"][0]["completed"]
        if state=="resume":
            assert client(learner).put(f"{BASE}attempts/{a['id']}/",dict(version=1,submit=True,answers=["morning"]),format="json").status_code==200
    assert read(learner)["modules"][0]["resources"][0]["completed"]
    act(people[2],item,"archive")
    archived=read(learner)["modules"][0]
    assert archived["progress"]=="activities_finished" and archived["resources"]==[] and archived["unavailable"]==1
    assert read(other)["modules"][0]["progress"]=="unavailable"
    assert read(teacher)["modules"][0]["resources"]==[]


def test_scoped_publisher_cannot_retire_another_pathways_edition(people):
    from apps.users.staff_models import StaffAppointment
    a,r,p,s=people
    live=publish(people)
    updated=act(a,live,"save",content={**CONTENT,"pathway":"business"})
    approved=act(r,act(a,updated,"submit"),"approve")
    StaffAppointment.objects.filter(holder=p).update(pathway="business")
    act(p,approved,"publish",403);act(p,approved,"archive",403)
    assert AcademicRelease.objects.count()==1
    assert client(s).get(f"{LIB}{live['id']}/").data["pathway"]=="general"


@pytest.mark.django_db(transaction=True)
def test_concurrent_publication_creates_one_edition(people):
    a,r,p,_=people
    i=act(r,act(a,create(a),"submit"),"approve");gate=Barrier(2)
    def run(_):
        try:
            c=client(p);gate.wait(10)
            return c.post(f"{DESK}{i['id']}/",{"token":i["token"],"action":"publish"},format="json").status_code
        finally:close_old_connections()
    with ThreadPoolExecutor(2) as pool:assert sorted(pool.map(run,range(2)))==[200,409]
    assert AcademicDecision.objects.filter(action="publish").count()==AcademicRelease.objects.count()==1


def test_copy_into_existing_live_activity(people,live):
    _,(teacher,learner),(tp,lp),_=live
    row=publish(people);source=f"{LIB}{row['id']}/teaching-source/"
    assert learner.get(source).status_code==403
    template=teacher.get(source).data["definition"]
    result=action(teacher,tp+"activities/",dict(action="create",client_id=str(uuid4()),definition=template))
    assert result.status_code in (200,201),result.data
    draft=result.data["activities"][-1]
    assert learner.get(lp+"activities/").data["activities"]==[]
    started=action(teacher,tp+"activities/",dict(action="start",id=str(draft["id"]),revision=draft["revision"]))
    assert started.status_code==200 and started.data["activities"][-1]["state"]=="active"
    assert "morning" not in str(learner.get(lp+"activities/").data)
    assert AcademicRelease.objects.get().content["guidance"]=="Private guide"


def test_copy_into_homework_preserves_original(people,ended):
    from apps.profiles.test_lesson_homework import cmd
    b,t,l=ended;item=publish(people);tpl=t.get(f"{LIB}{item['id']}/teaching-source/").data["definition"]
    tpl["title"]="For my learner";path=url(b)+"homework/"+str(uuid4())+"/"
    res=cmd(t,path,"assign",None,dict(category="grammar",definition=tpl))
    assert res.status_code==200,res.data
    assert l.get(path).data["title"]==tpl["title"] and "morning" not in str(l.get(path).data)
    assert AcademicRelease.objects.get().practice.title==CONTENT["title"]


def test_approved_files_rechecked_and_local_realm_separated(people,monkeypatch):
    from apps.courses.models import ResourceLibraryItem
    from apps.profiles import academics
    a,_,p,s=people
    file=ResourceLibraryItem.objects.create(owner=a,title="Worksheet",storage_key="original/worksheet.pdf",
        visibility="public",review_status="approved",malware_scan_status="clean")
    item=publish(people,data={**CONTENT,"attachment":str(file.pk)})
    path=f"{LIB}{item['id']}/"
    assert client(s).get(path).data["attachment"]==str(file.pk)
    with patch.object(academics.ResourceLibraryService,"download",return_value="https://media.example.test/temporary") as download:
        assert client(s).get(path+"file/").status_code==200 and download.call_count==1
        file.malware_scan_status="pending";file.save()
        assert "attachment" not in client(s).get(path).data
        assert client(s).get(path+"file/").status_code==404 and download.call_count==1
    local=academics.demo();monkeypatch.setattr(academics,"demo",lambda:not local)
    assert client(p).get(f"{DESK}{item['id']}/").status_code==404 and client(s).get(path).status_code==404


def test_missing_audio_and_unverified_teacher_are_blocked(people):
    a,_,_,s=people
    draft=create(a,content={**CONTENT,"skills":["listening"],"transcript":"Unreleased listening script"})
    act(a,draft,"submit",400)
    row=publish(people)
    teacher=UserFactory(role="instructor")
    assert client(teacher).get(f"{LIB}{row['id']}/teaching-source/").status_code==403
    assert "Unreleased listening script" not in str(client(s).get(LIB).data)
    assert client(s).get(LIB,{"level":"C2","skill":"grammar"}).data["count"]==0


def test_listening_attempt_media_and_transcript(people,tmp_path,settings):
    import wave
    folder=tmp_path/"english-practice";folder.mkdir()
    with wave.open(str(folder/"test-lesson.wav"),"wb") as sample:
        sample.setparams((1,2,8000,0,"NONE","not compressed"));sample.writeframes(bytes(160))
    settings.STATICFILES_DIRS=[tmp_path]
    a,_,_,s=people
    row=publish(people,data={**CONTENT,"skills":["listening"],"audio":"test-lesson","transcript":"Private until submitted."})
    detail=client(s).get(f"{LIB}{row['id']}/").data
    assert "Private until" not in str(detail)
    attempt=client(s).post(f"{BASE}practice/{detail['practice']}/start/").data
    assert not attempt["transcript"]
    audio=client(s).get(attempt["audio"]);assert audio.status_code==200 and audio["Content-Type"]=="audio/wav"
    assert b"".join(audio.streaming_content).startswith(b"RIFF")
    assert client(a).get(attempt["audio"]).status_code==404
    done=client(s).put(f"{BASE}attempts/{attempt['id']}/",dict(submit=True,answers=["morning"],version=1),format="json")
    assert done.data["transcript"]=="Private until submitted."
