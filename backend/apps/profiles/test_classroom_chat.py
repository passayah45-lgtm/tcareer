from datetime import timedelta
from uuid import uuid4
import pytest
from rest_framework.test import APIClient
from apps.users.tests.factories import UserFactory
from apps.profiles.classroom_models import ClassroomMessage
from apps.profiles.test_classroom import ready, logged
from apps.profiles.test_teaching_calendar import calendar_offer_fixture
from apps.profiles.test_lesson_management import booked_lesson_fixture, url, post, payload
from apps.profiles.test_lesson_extensions import live, ask, decide, action, create_other, race

pytestmark=pytest.mark.django_db

def test_private_ordered_receipts_and_archive(ready):
    b,student,instructor,_=ready
    teacher,learner=logged(instructor),logged(student)
    root=url(b)+"classroom/"
    t,l=[root+c.post(root).data["lease"]+"/chat/" for c in (teacher,learner)]
    msg={"client_id":str(uuid4()),"body":"Bonjour!\n<em>Vocabulary</em>"}
    for c,code in [(APIClient(),401),(learner,404),(logged(b.instructor.user),403),(logged(UserFactory(role="student")),404)]:
        assert c.get(t).status_code==code and action(c,t,msg).status_code==code
    assert action(teacher,t,{**msg,"sender":"learner"}).status_code==400
    for body in [" ", "x"*2001, "x\x00x"]:
        assert action(teacher,t,{**msg,"body":body}).status_code==400
    assert action(teacher,t,msg).status_code==201 and action(teacher,t,msg).status_code==200
    assert action(teacher,t,{**msg,"body":"different"}).status_code==409
    row=learner.get(l).data["messages"][0]
    assert row["role"]=="Teacher" and not row["mine"] and not row["received"] and row["body"]==msg["body"]
    assert action(teacher,t,{"through":1,"viewed":True}).status_code==404
    assert action(learner,l,{"through":1,"viewed":False}).status_code==204
    assert teacher.get(t,{"after":1}).data["received_through"]==1
    receipt=action(learner,l,{"through":1,"viewed":True})
    assert receipt.status_code==204 and receipt.content==b""
    assert action(learner,l,msg).status_code==201
    assert list(ClassroomMessage.objects.order_by("sequence").values_list("sequence","received","seen"))==[(1,True,True),(2,False,False)]
    archive=url(b)+"materials/"+str(ClassroomMessage.objects.first().room_id)+"/chat/"
    other=create_other(b)
    assert teacher.get(archive.replace(str(b.pk),str(other.pk))).status_code==404
    assert post(b,b.instructor.user,payload(b,b.instructor.user,"cancel",urgent=True,reason="Private cancellation")).status_code==200
    for c,path in [(teacher,t),(learner,l)]:
        assert action(c,path,msg).status_code==403 and c.get(path).status_code==403
        assert len(c.get(archive).data["messages"])==2 and action(c,archive,msg).status_code==405
        assert c.get(url(b)+"materials/?workspace=1").data["chat_session"]
    assert logged(UserFactory(role="student")).get(archive).status_code==404

def test_rate_limit_and_replaced_lease(live):
    b,clients,paths,_=live
    c=clients[1]; path=paths[1]+"chat/"
    for i in range(20):
        msg={"client_id":str(uuid4()),"body":str(i)}
        assert action(c,path,msg).status_code==201
    assert action(c,path,msg).status_code==200
    assert action(c,path,{**msg,"client_id":str(uuid4())}).status_code==429
    assert c.post(url(b)+"classroom/").status_code==200
    assert c.get(path).status_code==403 and action(c,path,msg).status_code==403

def test_extended_then_expired_chat(live):
    b,clients,paths,clock=live
    assert decide(live,ask(live).data["id"]).status_code==200
    clock[0]=b.end+timedelta(seconds=1)
    msg={"client_id":str(uuid4()),"body":"Extended lesson"}
    assert action(clients[0],paths[0]+"chat/",msg).status_code==201
    clock[0]=b.end+timedelta(minutes=15)
    for i,c in enumerate(clients):
        assert action(c,paths[i]+"chat/",msg).status_code==403
        archive=url(b)+"materials/"+str(ClassroomMessage.objects.get().room_id)+"/chat/"
        assert c.get(archive).data["messages"][0]["body"]=="Extended lesson"

@pytest.mark.django_db(transaction=True)
def test_concurrent_retry_commits_only_once(ready):
    from django.db import transaction
    from apps.profiles.classroom_models import Classroom
    b,student,teacher,_=ready
    root=url(b)+"classroom/"
    family=str(uuid4())
    path=root+logged(teacher,family).post(root).data["lease"]+"/chat/"
    msg={"client_id":str(uuid4()),"body":"One copy"}
    def send():
        return action(logged(teacher,family),path,msg).status_code
    assert sorted(race(send,send))==[200,201]
    assert ClassroomMessage.objects.count()==1 and Classroom.objects.get().chat_version==1
    with transaction.atomic():
        assert action(logged(teacher,family),path,{"client_id":str(uuid4()),"body":"Rollback"}).status_code==201
        transaction.set_rollback(True)
    assert ClassroomMessage.objects.count()==1 and Classroom.objects.get().chat_version==1
