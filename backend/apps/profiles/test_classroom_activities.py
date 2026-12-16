from datetime import timedelta
from uuid import uuid4

import pytest
from rest_framework.test import APIClient
from apps.profiles.classroom_models import Classroom, ClassroomAttachment
from apps.profiles.test_lesson_extensions import (live, ready, calendar_offer_fixture, booked_lesson_fixture, logged,
    url, post, payload, ask, decide, action, race)
from apps.profiles.test_lesson_files import stage
from apps.users.tests.factories import UserFactory

pytestmark=pytest.mark.django_db


def create(title,kind,content,**fields):
    return {"action":"create","client_id":str(uuid4()),"definition":{
        "title":title,"kind":kind,"instructions":"Practise together.","content":content,**fields}}


def target(op,a,**data):
    return {"action":op,"id":str(a["id"]),"revision":a["revision"],**data}


def latest(response):
    assert response.status_code in (200,201),response.data
    return response.data["activities"][-1]


def test_mixed_grammar_choices_remain_private_until_release(live):
    _,(teacher,learner),paths,_=live
    tp,lp=[p+"activities/" for p in paths]
    draft=latest(action(teacher,tp,create("Grammar","grammar",{"questions":[
        {"kind":"choice","prompt":"She ___ her homework.","choices":["Do","Does"],"expected":["Does"]},
        {"kind":"multi","prompt":"Select verbs.","choices":["Go","Read","Red"],"expected":["Go","Read"],
         "explanation":"Both are verbs."},
        {"kind":"correction","prompt":"Correct: He go home.","expected":["He goes home."]}]})))
    assert not learner.get(lp).data["activities"]
    started=latest(action(teacher,tp,target("start",draft)))
    req=target("submit",started,answers=["Does",["Read","Go"],"He is going home."])
    for invalid in [["Go","Go"],["missing"],[],[["Go"]]]:
        assert action(learner,lp,{**req,"answers":["Does",invalid,"Sentence."]}).status_code==400
    result=latest(action(learner,lp,req))
    assert result==latest(action(learner,lp,req))
    assert "grade" not in result and "Both are verbs." not in str(result)
    assert result["response"]["answers"]==req["answers"]
    assert action(learner,lp,{**req,"answers":["Do",["Go"],"Sentence."]}).status_code==409
    ended=latest(action(teacher,tp,target("end",result)))
    assert "grade" not in latest(learner.get(lp))
    latest(action(teacher,tp,target("release",ended)))
    released=latest(learner.get(lp))
    assert released["grade"]=={"correct":2,"incorrect":0,"possible":2,"submitted":3,"results":[True,True,None]}
    assert released["content"]["questions"][1]["explanation"]=="Both are verbs."


def test_unfinished_grammar_draft_fields_and_acknowledged_retry(live):
    b,(t,l),(tp,lp),_=live
    tp+="activities/"; lp+="activities/"
    cmd=create("Present simple tense","grammar",{"questions":[
        {"kind":"blank","prompt":"She ___ English.","expected":["speaks",""]},
        {"kind":"blank","prompt":"","expected":[]}]})
    draft=latest(action(t,tp,cmd))
    assert draft["content"]["questions"][0]["expected"]==["speaks"]
    assert latest(action(t,tp,cmd))==draft
    denied=action(t,tp,target("start",draft))
    assert denied.status_code==400
    assert denied.json()["errors"]["fields"]=={"prompt-1":"Question 2 requires a question.",
        "expected-1":"Question 2 requires at least one acceptable answer."}
    assert l.get(lp).data["activities"]==[]
    cmd["definition"]["content"]["questions"][1].update(prompt="He ___ too.",expected=["speaks"])
    update=target("edit",draft,definition=cmd["definition"])
    fixed=latest(action(t,tp,update))
    assert latest(action(t,tp,update))==fixed
    started=latest(action(t,tp,target("start",fixed)))
    assert started["id"]==draft["id"] and started["state"]=="active"
    assert "expected" not in str(l.get(lp).data)
    assert len(t.get(tp).data["activities"])==1


def test_oversize_answer_points_to_its_control(live):
    _,(t,_),(tp,_),_=live
    cmd=create("Practice","grammar",{"questions":[{"kind":"blank","prompt":"Fill","expected":["a"*701]}]})
    response=action(t,tp+"activities/",cmd)
    assert response.status_code==400
    assert list(response.json()["errors"]["fields"])==["expected-0"]
    assert "a"*701 not in str(response.json())


def test_quiz_lifecycle_private_feedback_and_cancelled_archive(live):
    b,(t,l),(tp,lp),clock=live
    # Both participants may enter early; cancellation of a started booking is not allowed.
    clock[0]=b.start-timedelta(minutes=1)
    tp+="activities/";lp+="activities/"
    cmd=create("A question","quiz",{"questions":[{"kind":"boolean","prompt":"True?",
        "expected":["True"],"explanation":"Private explanation."}]})
    assert action(l,lp,cmd).status_code==403
    assert action(APIClient(),tp,cmd).status_code==401
    assert action(logged(UserFactory(role="student")),lp,cmd).status_code==404
    draft=latest(action(t,tp,cmd))
    assert latest(action(t,tp,cmd))==draft
    assert l.get(lp).data["activities"]==[]
    active=latest(action(t,tp,target("start",draft)))
    assert action(t,tp,target("start",draft)).status_code==409
    assert "expected" not in latest(l.get(lp))["content"]["questions"][0]
    assert "Private explanation." not in str(l.get(lp).data)
    req=target("submit",active,answers=["True"])
    assert action(l,lp,{**req,"grade":100}).status_code==400
    assert action(t,tp,req).status_code==403
    sent=latest(action(l,lp,req))
    assert sent==latest(action(l,lp,req)) and "grade" not in sent
    assert action(l,lp,{**req,"answers":["False"]}).status_code==409
    assert latest(t.get(tp))["grade"]["correct"]==1
    # A stale edit cannot replace the graded definition or submitted response.
    assert action(t,tp,target("edit",active,definition=cmd["definition"])).status_code==409
    reviewed=latest(action(t,tp,target("feedback",sent,text="Private draft feedback.")))
    assert "Private draft feedback." not in str(l.get(lp).data)
    shared=latest(action(t,tp,target("share_feedback",reviewed)))
    assert latest(l.get(lp))["feedback"]=="Private draft feedback."
    ended=latest(action(t,tp,target("end",shared)))
    latest(action(t,tp,target("release",ended)))
    assert latest(l.get(lp))["grade"]["correct"]==1
    room=Classroom.objects.get()
    cmd2=create("Hidden draft","flashcards",{"cards":[{"word":"hi","definition":"hello","example":"Hi, how are you?"}]})
    latest(action(t,tp,cmd2))
    assert post(b,b.instructor.user,payload(b,b.instructor.user,"cancel",urgent=True,reason="QA")).status_code==200
    archive=url(b)+f"materials/{room.pk}/activities/"
    for c in (t,l):
        data=c.get(archive).data
        assert len(data["activities"])==1 and data["activities"][0]["response"]["answers"]==["True"]
        assert "Hidden draft" not in str(data)
    assert logged(UserFactory(role="student")).get(archive).status_code==404
    assert action(l,lp,req).status_code==403
    assert l.post(archive,req,format="json").status_code==405


def test_reconnect_extensions_order_automatic_end_and_reading(live):
    b,(t,l),paths,clock=live
    tp,lp=[p+"activities/" for p in paths]
    first=latest(action(t,tp,create("Cards","flashcards",{"cards":[{"word":"small","definition":"little","example":"A small cup."}]})))
    second=latest(action(t,tp,create("A walk","reading",{"passage_title":"The walk","passage":"She walked home.",
        "vocabulary":"walk: travel by foot","questions":[{"kind":"short","prompt":"How?"}]})))
    assert action(t,tp,target("up",second)).data["activities"][0]["id"]==second["id"]
    second=t.get(tp).data["activities"][0]
    active=action(t,tp,target("start",second)).data["activities"][0]
    assert decide(live,ask(live).data["id"]).status_code==200
    clock[0]=b.end+timedelta(seconds=1)
    entry=l.post(url(b)+"classroom/").data
    nextpath=url(b)+"classroom/"+entry["lease"]+"/activities/"
    submit=target("submit",active,answers=["On foot"])
    assert action(l,lp,submit).status_code==403
    assert latest(action(l,nextpath,submit))["response"]["answers"]==["On foot"]
    assert latest(l.get(nextpath))["id"]==active["id"]
    clock[0]=b.end+timedelta(minutes=16)
    assert action(l,nextpath,submit).status_code==403
    archive=url(b)+f"materials/{Classroom.objects.get().pk}/activities/"
    assert latest(l.get(archive))["state"]=="completed"
    assert str(first["id"]) not in str(l.get(archive).data)


def test_speaking_references_only_own_sent_media(live,settings,tmp_path):
    from video_fixtures import clip
    settings.CLASSROOM_FILES_ROOT=tmp_path
    b,(t,l),(tp,lp),_=live
    a=latest(action(t,tp+"activities/",create("Speak","speaking",{"topic":"My town","duration_minutes":2})))
    a=latest(action(t,tp+"activities/",target("start",a)))
    def send(c,path):
        item=stage(c,path+"chat/","town.mp4",clip("mp4"),uuid4())
        assert item.status_code==201,item.data
        return str(item.data["id"])
    teacher,student=send(t,tp),send(l,lp)
    for wrong in (teacher,student,str(uuid4())):
        assert action(l,lp+"activities/",target("submit",a,attachment=wrong)).status_code==404
    assert action(t,tp+"chat/",{"client_id":str(uuid4()),"attachments":[teacher]}).status_code==201
    assert action(l,lp+"activities/",target("submit",a,attachment=teacher)).status_code==404
    assert action(l,lp+"chat/",{"client_id":str(uuid4()),"attachments":[student]}).status_code==201
    assert [str(x["id"]) for x in l.get(lp+"activities/").data["media"]]==[student]
    row=latest(action(l,lp+"activities/",target("submit",a,attachment=student)))
    assert str(row["response"]["media"]["id"])==student and ClassroomAttachment.objects.count()==2


@pytest.mark.django_db(transaction=True)
def test_concurrent_submissions_preserve_one_answer(ready):
    b,l,t,_=ready
    teacher=logged(t)
    sid=str(uuid4())
    root=url(b)+"classroom/"
    tp=root+teacher.post(root).data["lease"]+"/activities/"
    lp=root+logged(l,sid).post(root).data["lease"]+"/activities/"
    cmd=create("Quick response","quiz",{"questions":[{"kind":"short","prompt":"Tell me why."}]})
    a=latest(action(teacher,tp,cmd))
    a=latest(action(teacher,tp,target("start",a)))
    def respond(text):
        return action(logged(l,sid),lp,target("submit",a,answers=[text])).status_code
    assert sorted(race(lambda:respond("First"),lambda:respond("Second")))==[200,409]
    stored=latest(teacher.get(tp))["response"]["answers"][0]
    assert stored in ("First","Second") and respond(stored)==200
