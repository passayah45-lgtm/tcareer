from uuid import uuid4
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from apps.profiles.test_postlesson import ended, booked_lesson_fixture, calendar_offer_fixture, logged, url
from apps.users.tests.factories import UserFactory
from apps.notifications.models import Notification, NotificationPreference
from apps.profiles.postlesson_models import HomeworkEvent

pytestmark=pytest.mark.django_db


def assignment():
    return {"category":"grammar","definition":{"kind":"grammar","title":"Present simple","instructions":"Choose the verb.",
        "content":{"questions":[{"kind":"choice","prompt":"She ___ today.","choices":["reads","read"],"expected":["reads"],"explanation":"Use reads."},
                                {"kind":"short","prompt":"Write a sentence.","expected":[]}]}},"due":"2020-01-01T12:00:00Z"}


def cmd(c,path,op,previous,payload,key=None):
    return c.post(path,dict(action=op,previous=previous,payload=payload,request_id=str(key or uuid4())),format="json")


def test_homework_publication_submission_reviews_and_history(ended):
    b,t,l=ended;lst=url(b)+"homework/";path=lst+str(uuid4())+"/";spec=assignment()
    draft=cmd(t,path,"draft",None,spec);assert draft.status_code==200,draft.data
    assert l.get(path).status_code==404 and l.get(lst).data["assignments"]==[]
    key=uuid4();a=cmd(t,path,"assign",draft.data["token"],spec,key);assert a.status_code==200,a.data
    assert cmd(t,path,"assign",draft.data["token"],spec,key).status_code==200
    assert a.data["overdue"]
    hidden=l.get(path).data;assert "expected" not in str(hidden["definition"])
    assert cmd(l,path,"assign",a.data["token"],spec).status_code==403
    w={"answers":["read","A sentence."]}
    partial=cmd(l,path,"save_work",a.data["token"],w)
    assert partial.status_code==200 and partial.data["state"]=="in_progress"
    assert "work" not in t.get(path).data and l.get(path).data["work"]["answers"]==w["answers"]
    assert cmd(l,path,"submit",a.data["token"],w).status_code==409
    key=uuid4();s=cmd(l,path,"submit",partial.data["token"],w,key)
    assert s.status_code==200 and "grade" not in s.data["history"][0] and s.data["history"][0]["at"]
    assert cmd(l,path,"submit",partial.data["token"],w,key).status_code==200
    private=cmd(t,path,"review",s.data["token"],{"feedback":"Private review."});assert private.data["state"]=="under_review"
    assert "Private review." not in str(l.get(path).data)
    rev=cmd(t,path,"revision",private.data["token"],{"feedback":"Check the verb."})
    assert rev.data["state"]=="revision_requested"
    again=cmd(l,path,"submit",rev.data["token"],{"answers":["reads","My corrected sentence."]})
    assert again.data["state"]=="submitted"
    released=cmd(t,path,"release",again.data["token"],{"feedback":"Much clearer.","assessment":"Developing"})
    assert released.data["state"]=="reviewed"
    hist=l.get(path).data["history"]
    assert [e["action"] for e in hist]==["submit","revision","resubmit","release"]
    assert hist[0]["answers"]==w["answers"] and "grade" not in hist[0]
    assert hist[2]["grade"]["results"]==[True,None] and hist[3]["submission"]==hist[2]["id"]
    assert "expected" in str(l.get(path).data["definition"])
    assert cmd(l,path,"save_work",released.data["token"],w).status_code==409
    assert Notification.objects.filter(action_url__contains="#homework-").count()==5


def test_homework_private_attachments_and_preference(ended,tmp_path,settings):
    b,t,l=ended;path=url(b)+"homework/"+str(uuid4())+"/"
    settings.CLASSROOM_FILES_ROOT=tmp_path
    NotificationPreference.objects.create(user=b.learner,category="course_updates",in_app_enabled=False)
    spec={**assignment(),"submission_format":"file"}
    assigned=cmd(t,path,"assign",None,spec);assert assigned.status_code==200
    assert not Notification.objects.filter(recipient=b.learner,action_url__contains="#homework-").exists()
    stranger=logged(UserFactory())
    assert stranger.get(path).status_code==404 and stranger.get(path+"files/"+str(uuid4())+"/").status_code==404
    def upload(c,name):
        return c.post(path+"uploads/",{"kind":"file","client_id":str(uuid4()),"file":SimpleUploadedFile(name,b"Demo homework.")},format="multipart")
    assert upload(t,"test.txt").status_code==403
    assert upload(l,"bad.exe").status_code==400
    uploaded=upload(l,"practice.txt");assert uploaded.status_code==200,uploaded.data
    fid=uploaded.data["id"];resource=path+"files/"+str(fid)+"/"
    assert t.get(resource).status_code==404 and l.get(resource).status_code==200
    assert cmd(l,path,"submit",assigned.data["token"],{"answers":["read","Written."],"files":[str(uuid4())]}).status_code==400
    assert cmd(l,path,"submit",assigned.data["token"],{"answers":["read","Written."],"files":[fid]}).status_code==200
    response=t.get(resource);assert response.status_code==200 and response["Cache-Control"]=="private, no-store"
    assert stranger.get(resource).status_code==404


@pytest.mark.django_db(transaction=True)
def test_parallel_submissions_have_one_winner(ended):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from django.db import close_old_connections, connections
    b,t,_=ended;path=url(b)+"homework/"+str(uuid4())+"/"
    token=cmd(t,path,"assign",None,assignment()).data["token"]
    learner=b.learner;gate=Barrier(2)
    def submit(answer):
        close_old_connections()
        try:
            client=logged(learner);gate.wait(5)
            return cmd(client,path,"submit",token,{"answers":[answer,"A sentence."]}).status_code
        finally:connections.close_all()
    with ThreadPoolExecutor(max_workers=2) as workers:
        assert sorted(workers.map(submit,["read","reads"]))==[200,409]
    assert HomeworkEvent.objects.filter(action="submit").count()==1
    assert Notification.objects.filter(title="Homework submitted").count()==1


def test_release_then_revision_does_not_publish_keys_for_new_work(ended):
    b,t,l=ended;path=url(b)+"homework/"+str(uuid4())+"/"
    a=cmd(t,path,"assign",None,assignment())
    submitted=cmd(l,path,"submit",a.data["token"],{"answers":["reads","Sentence."]})
    released=cmd(t,path,"release",submitted.data["token"],{"feedback":"Correct response."})
    assert cmd(t,path,"revision",released.data["token"],{"feedback":"Write another example."}).status_code==200
    out=l.get(path).data
    assert "expected" not in str(out["definition"])
    assert out["history"][0]["released"] and out["history"][0]["grade"]["correct"]==1
    b.status="cancelled";b.save(update_fields=["status"])
    assert not l.get(path).data["editable"]
    assert cmd(l,path,"submit",out["token"],{"answers":["reads","New."]}).status_code==409


def test_publication_rollback_has_no_orphan_notice(ended):
    from django.db import transaction
    b,t,l=ended;path=url(b)+"homework/"+str(uuid4())+"/"
    with transaction.atomic():
        assert cmd(t,path,"assign",None,assignment()).status_code==200
        transaction.set_rollback(True)
    assert l.get(path).status_code==404
    assert not Notification.objects.filter(action_url__contains="#homework-").exists()


@pytest.mark.parametrize("media",["video","voice"])
def test_homework_media_is_private_until_submitted(ended,tmp_path,settings,media):
    import io
    b,t,l=ended;path=url(b)+"homework/"+str(uuid4())+"/"
    settings.CLASSROOM_FILES_ROOT=tmp_path
    if media=="video":
        from video_fixtures import clip
        raw=clip("mp4");name="QA-practice.mp4"
    else:
        import av
        stream=io.BytesIO()
        with av.open(stream,"w",format="ogg") as container:
            track=container.add_stream("libopus",rate=48000);track.layout="mono"
            for _ in range(50):
                frame=av.AudioFrame(format="s16",layout="mono",samples=960)
                frame.sample_rate=48000;frame.planes[0].update(bytes(frame.planes[0].buffer_size))
                for packet in track.encode(frame):container.mux(packet)
            for packet in track.encode(None):container.mux(packet)
        raw=stream.getvalue();name="QA-voice.ogg"
    a=cmd(t,path,"assign",None,{**assignment(),"submission_format":media})
    payload={"answers":["reads","My sentence."]}
    assert cmd(l,path,"submit",a.data["token"],payload).status_code==400
    r=l.post(path+"uploads/",{"client_id":str(uuid4()),"kind":"voice" if media=="voice" else "file",
        "file":SimpleUploadedFile(name,raw)},format="multipart")
    assert r.status_code==200,r.data
    fid=str(r.data["id"]);download=path+"files/"+fid+"/"
    assert t.get(download).status_code==404
    assert cmd(l,path,"submit",a.data["token"],{**payload,"files":[fid]}).status_code==200
    assert t.get(download).status_code==200 and logged(UserFactory()).get(download).status_code==404


