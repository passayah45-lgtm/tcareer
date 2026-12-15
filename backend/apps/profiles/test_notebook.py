import base64
from uuid import uuid4
from datetime import datetime, timedelta

import pytest
from rest_framework.test import APIClient
from apps.profiles.classroom_models import TeachingPage, ClassroomEvent
from apps.profiles.test_classroom import ready, logged
from apps.profiles.test_teaching_calendar import calendar_offer_fixture
from apps.profiles.test_lesson_management import booked_lesson_fixture, url, payload, post, proposal
from django.utils import timezone
from apps.users.tests.factories import UserFactory
from apps.profiles.models import LearnerLanguageProfile, TeachingCalendar
from apps.profiles.classroom_models import PreparationNote

pytestmark=pytest.mark.django_db
challenge="a"*48

def test_teacher_permissions_fence_each_material_and_stale_merges(ready):
    b,l,t,_=ready
    tc,lc=logged(t),logged(l)
    ep,tg=ticket(tc,b)
    lp,lg=ticket(lc,b)
    def perms(client,endpoint,version,board,notes):
        return client.post(endpoint.replace("document/","pages/"),{
            "action":"permissions","version":version,"board":board,"notes":notes},format="json")
    assert store(lg,policy=True).json()["permissions"]=={"board":True,"notes":True,"version":1}
    assert perms(lc,lp,1,False,False).status_code==403
    assert perms(lc,ep,1,False,False).status_code==404
    assert perms(logged(UserFactory(role="instructor")),ep,1,False,False).status_code==404
    assert perms(tc,ep,1,0,True).status_code==400
    assert store(lg,"save",base=0,snapshot="AQI=").status_code==200
    state=perms(tc,ep,1,False,True).data
    assert state["permissions"]=={"board":False,"notes":True,"version":2}
    assert perms(tc,ep,1,True,True).status_code==409
    for areas,version in [(["board"],2),(["notes","board"],2),(["board"],1)]:
        assert store(lg,"save",base=1,snapshot="AgM=",permission_version=version,source_version=version,touched=areas).status_code==423
    assert store(lg,"save",base=1,snapshot="AgM=").status_code==423
    assert store(lg).json()["snapshot"]=="AQI="
    # A board-only decision must not invalidate notes already in flight.
    assert store(lg,"save",base=1,snapshot="AgM=",permission_version=1,source_version=1,touched=["notes"]).status_code==200
    state=perms(tc,ep,state["version"],True,False).data
    assert store(lg,"save",base=2,snapshot="AwQ=",permission_version=3,source_version=3,touched=["notes"]).status_code==423
    assert store(lg,"save",base=2,snapshot="AwQ=",permission_version=3,source_version=3,touched=["board"]).status_code==200
    state=perms(tc,ep,state["version"],False,False).data
    assert store(tg,"save",base=3,snapshot="BAU=").status_code==200
    assert store(lg).json()["snapshot"]=="BAU="
    for areas in [["notes"],["board"]]:
        assert store(lg,"save",base=4,snapshot="AgM=",permission_version=4,source_version=4,touched=areas).status_code==423
    state=perms(tc,ep,state["version"],True,True).data
    assert store(lg,"save",base=4,snapshot="AgM=",permission_version=5,source_version=2,touched=["notes"]).status_code==423
    assert store(lg,"save",base=4,snapshot="AgM=",permission_version=5,source_version=5,touched=["notes"]).status_code==200
    assert ClassroomEvent.objects.filter(kind__startswith="permissions_",lease__user=t).count()==4

def ticket(client,b):
    root=url(b)+"classroom/"
    admission=client.post(root,{},format="json").data
    endpoint=root+admission["lease"]+"/document/"
    response=client.post(endpoint,{"challenge":challenge},format="json")
    assert response.status_code==200
    return endpoint,response.data["grant"]

def store(grant,op="read",control="c"*64,**kw):
    return APIClient().post("/api/v1/english/classroom/document-store/",
        {"op":op,"grant":grant,"challenge":challenge,**kw},format="json",HTTP_X_CLASSROOM_CONTROL=control)

def test_shared_page_background_permissions_persistence_and_copy(ready):
    booking,student,instructor,_=ready
    teacher,learner=logged(instructor),logged(student)
    tp,grant=ticket(teacher,booking)
    lp,_=ticket(learner,booking)
    def edit(client,path,version,action="background",page=1,**extra):
        return client.post(path.replace("document/","pages/"),{"action":action,"version":version,"page":page,**extra},format="json")
    assert edit(learner,lp,1,background="blue").status_code==403
    assert edit(logged(UserFactory(role="instructor")),tp,1,background="blue").status_code==404
    assert edit(teacher,tp,1,background="red").status_code==400
    assert store(grant,"save",base=0,snapshot="AQI=").status_code==200
    saved=edit(teacher,tp,1,background="cream").data
    assert saved["pages"][0]["background"]=="cream"
    assert edit(teacher,tp,1,background="blue").status_code==409
    assert edit(teacher,tp,saved["version"],background="cream").data["version"]==saved["version"]
    assert store(grant).json()=={"revision":1,"snapshot":"AQI="}
    version=edit(teacher,tp,saved["version"],"duplicate").data["version"]
    assert edit(teacher,tp,version,background="blue").status_code==409
    edit(teacher,tp,version,"ready")
    copied=edit(learner,lp,version,"ready").data
    assert [p["background"] for p in copied["pages"]]==["cream","cream"]
    assert edit(teacher,tp,copied["version"],background="blue").status_code==409
    changed=edit(teacher,tp,copied["version"],page=2,background="blue")
    assert changed.status_code==200
    assert post(booking,instructor,payload(booking,instructor,"cancel",reason="QA only",urgent=True)).status_code==200
    assert edit(teacher,tp,changed.data["version"],page=2,background="white").status_code==403
    for actor in (teacher,learner):
        archive=actor.get(url(booking)+"materials/?workspace=1&page=2").data
        assert [p["background"] for p in archive["pages"]]==["cream","blue"]
        assert archive["snapshot"]=="AQI="

def test_authority_and_durability(ready):
    b,l,t,_=ready
    ep,a=ticket(logged(t),b)
    _,other=ticket(logged(l),b)
    for client,status in [(APIClient(),401),(logged(l),404),(logged(UserFactory(role="student")),404),(logged(t),403)]:
        assert client.post(ep,{"challenge":challenge},format="json").status_code==status
    assert store(a,control="").status_code==404
    assert store(a,challenge="b"*48).status_code==403
    assert store(other,bound=store(a,bind=True).json()["bound"]).status_code==403
    assert store(a).json()=={"revision":0,"snapshot":""}
    assert store(a,save_time=True).json()["saved_at"] is None
    snap=base64.b64encode(b"validated fixture").decode()
    assert store(a,"save",base=0,snapshot=snap).json()=={"revision":1}
    assert store(other).json()=={"revision":1,"snapshot":snap}
    assert store(a,"save",base=0,snapshot=snap).status_code==409
    assert store(other,"save",base=1,snapshot=snap).json()=={"revision":1}
    stamp=store(other,save_time=True).json()["saved_at"]
    assert stamp and stamp==store(a,"save",base=1,snapshot=snap,save_time=True).json()["saved_at"]
    saved=ClassroomEvent.objects.get(kind="document_saved").created_at
    assert datetime.fromisoformat(stamp.replace("Z","+00:00"))==saved.replace(microsecond=saved.microsecond//1000*1000)
    assert store(a,"save",base=1,snapshot=base64.b64encode(bytes(262145)).decode()).status_code==413
    assert TeachingPage.objects.count()==1 and ClassroomEvent.objects.filter(kind="document_saved").count()==1
    assert post(b,t,payload(b,t,"cancel",reason="Local fixture",urgent=True)).status_code==200
    assert store(a).status_code==403 and store(other,"save",base=1,snapshot=snap).status_code==403
    for actor in (l,t):
        assert logged(actor).get(url(b)+"materials/").data=={"snapshot":snap,"has_earlier":False}
        assert logged(actor).post(url(b)+"materials/",{}).status_code==405
        assert logged(actor).post(url(b)+"classroom/",{}).status_code==403
    assert TeachingPage.objects.get().revision==1 and ClassroomEvent.objects.filter(kind="document_saved").count()==1

def test_expired_document_grant_requires_fresh_authorization(ready,monkeypatch):
    from django.core import signing
    b,_,t,_=ready
    client=logged(t)
    ep,grant=ticket(client,b)
    with monkeypatch.context() as m:
        later=signing.time.time()+60
        m.setattr(signing.time,"time",lambda:later)
        assert store(grant,"save",base=0,snapshot="AQI=").status_code==401
    assert store(grant+"x").status_code==403
    assert client.post(ep,{"challenge":challenge},format="json").status_code==200
    assert TeachingPage.objects.get().revision==0

def test_other_booking_id_cannot_rebind_lease(ready):
    b,_,t,_=ready
    client=logged(t);ep,_=ticket(client,b)
    assert client.post(ep.replace(str(b.pk),str(uuid4())),{"challenge":challenge},format="json").status_code==404

@pytest.mark.django_db(transaction=True)
def test_learner_commit_and_teacher_lock_have_one_order(ready):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from django.db import close_old_connections,connections
    b,l,t,_=ready
    family=uuid4().hex
    ep,_=ticket(logged(t,family),b)
    _,grant=ticket(logged(l),b)
    barrier=Barrier(2)
    def operation(lock):
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            if lock:
                return logged(t,family).post(ep.replace("document/","pages/"),{
                    "action":"permissions","version":1,"board":False,"notes":True},format="json").status_code
            return store(grant,"save",base=0,snapshot="AQI=",permission_version=1,source_version=1,touched=["board"]).status_code
        finally:connections.close_all()
    with ThreadPoolExecutor(2) as pool:
        lock,write=[pool.submit(operation,v) for v in (True,False)]
        assert lock.result(timeout=20)==200
        result=write.result(timeout=20)
    assert result in (200,423)
    assert store(grant).json()["snapshot"]==("AQI=" if result==200 else "")
    assert store(grant,"save",base=int(result==200),snapshot="AwQ=",permission_version=2,source_version=2,touched=["board"]).status_code==423
    assert ClassroomEvent.objects.filter(kind="document_saved").count()==int(result==200)


def test_two_editor_handoff_copy_and_archive(ready):
    b,l,t,_=ready
    teacher,learner=logged(t),logged(l)
    ep,tgrant=ticket(teacher,b);lp,lgrant=ticket(learner,b)
    def act(client,endpoint,v,action,page=1,**kwargs):
        return client.post(endpoint.replace("document/","pages/"),{"version":v,"action":action,"page":page,**kwargs},format="json")
    v=1
    assert act(learner,lp,v,"add").status_code==403
    assert act(learner,ep,v,"rename").status_code==404
    assert act(teacher,ep,v,"delete",confirm=True).status_code==400
    assert act(teacher,ep,v,"rename",title="x"*81).status_code==400
    a=act(teacher,ep,v,"add").data;v=a["version"]
    assert (a["active"],a["pending"])==(1,2)
    assert act(teacher,ep,1,"add").status_code==409
    assert act(teacher,ep,v,"ready").data["pending"]==2
    assert act(learner,lp,v,"retry").status_code==403
    retried=act(teacher,ep,v,"retry").data
    assert retried["active"]==1 and not retried["drained"]
    assert act(learner,lp,v,"ready").status_code==409
    v=retried["version"]
    assert act(teacher,ep,v,"ready").data["pending"]==2
    selected=act(learner,lp,v,"ready").data
    assert selected["active"]==2
    # Return to the source to exercise duplication with two open editors.
    source=act(teacher,ep,selected["version"],"select",1).data
    v=source["version"]
    def grant(who,endpoint):
        return who.post(endpoint,{"page":1,"generation":source["generation"],"challenge":challenge},format="json").data["grant"]
    tgrant,lgrant=grant(teacher,ep),grant(learner,lp)
    assert act(teacher,ep,v,"reorder",order=[2,2]).status_code==400
    v=act(teacher,ep,v,"reorder",order=[2,1]).data["version"]
    v=act(teacher,ep,v,"rename",title="Vocabulary").data["version"]
    v=act(teacher,ep,v,"duplicate").data["version"]
    assert act(teacher,ep,v,"ready").data["pending"]==3
    assert store(tgrant,"save",base=0,snapshot="AQI=").status_code==403
    assert store(lgrant,"save",base=0,snapshot="AQI=").status_code==200
    next_state=act(learner,lp,v,"ready").data
    assert next_state["active"]==3 and next_state["generation"]==source["generation"]+1
    assert store(lgrant,"save",base=1,snapshot="AgM=").status_code==403
    g=teacher.post(ep,{"challenge":challenge,"page":3,"generation":next_state["generation"]},format="json").data["grant"]
    assert store(g).json()["snapshot"]=="AQI="
    assert store(g,"save",base=1,snapshot="AgM=").status_code==200
    assert bytes(TeachingPage.objects.get(number=1).snapshot)==bytes([1,2])
    v=next_state["version"]
    assert act(teacher,ep,v,"delete",3).status_code==400
    v=act(teacher,ep,v,"delete",3,confirm=True).data["version"]
    final=act(teacher,ep,v,"ready").data
    assert final["active"]==2 and [p["number"] for p in final["pages"]]==[2,1]
    assert TeachingPage.objects.get(number=3).deleted_at and store(g).status_code==403
    assert post(b,t,payload(b,t,"cancel",reason="QA only",urgent=True)).status_code==200
    for who in (teacher,learner):
        endpoint=url(b)+"materials/?workspace=1&page="
        assert who.get(endpoint+"1").data["snapshot"]=="AQI="
        assert who.get(endpoint+"3").status_code==404
        assert who.get(endpoint+"2").data["snapshot"] is None
    assert ClassroomEvent.objects.filter(kind="page_delete",lease__user=t,page_number=3).exists()

def test_rapid_switch_back_fences_old_writes_even_on_same_page_number(ready):
    booking,learner,teacher,_=ready
    tc,lc=logged(teacher),logged(learner)
    ep,old_teacher=ticket(tc,booking)
    lp,old_learner=ticket(lc,booking)
    def action(client,path,state,op,number):
        return client.post(path.replace("document/","pages/"),{
            "version":state["version"],"action":op,"page":number},format="json")
    state=action(tc,ep,{"version":1},"add",1).data
    assert store(old_learner,"save",base=0,snapshot="AQI=").status_code==200
    assert state["active"]==1 and state["pending"]==2
    assert action(tc,ep,state,"select",1).status_code==409
    action(tc,ep,state,"ready",1)
    state=action(lc,lp,state,"ready",1).data
    assert state["active"]==2
    for number in (1,2,1):
        state=action(tc,ep,state,"select",number).data
        assert state["active"]==number
    for grant in (old_learner,old_teacher):
        assert store(grant,"save",base=1,snapshot="AgM=").status_code==403
    grant=lc.post(lp,{"challenge":challenge,"page":1,"generation":state["generation"]},format="json").data["grant"]
    assert store(grant).json()=={"snapshot":"AQI=","revision":1}
    assert TeachingPage.objects.get(number=2).revision==0


def test_failed_add_rolls_back_blank_page_and_retry_preserves_source(ready,monkeypatch):
    from django.db import DatabaseError
    from apps.profiles import teaching_workspace
    b,_,t,_=ready
    client=logged(t);client.raise_request_exception=False
    endpoint,grant=ticket(client,b)
    assert store(grant,"save",base=0,snapshot="AQI=").status_code==200
    def fail(*args):
        raise DatabaseError("simulated page initialization failure")
    payload={"version":1,"page":1,"action":"add"}
    path=endpoint.replace("document/","pages/")
    with monkeypatch.context() as m:
        m.setattr(teaching_workspace,"finalize",fail)
        assert client.post(path,payload,format="json").status_code==500
    assert TeachingPage.objects.count()==1 and not ClassroomEvent.objects.filter(kind="page_add").exists()
    assert store(grant).json()["snapshot"]=="AQI="
    retry=client.post(path,payload,format="json")
    assert retry.status_code==200 and retry.data["pending"]==2 and retry.data["active"]==1


def test_review_after_expiry_is_owner_scoped_and_read_only(ready,monkeypatch):
    b,l,t,_=ready
    endpoint=url(b)+"materials/"
    assert logged(l).get(endpoint).data=={"snapshot":None,"has_earlier":False}
    _,grant=ticket(logged(t),b)
    snap=base64.b64encode(b"shared-only").decode()
    assert store(grant,"save",base=0,snapshot=snap).status_code==200
    PreparationNote.objects.create(booking=b,body="private teacher draft")
    monkeypatch.setattr(timezone,"now",lambda:b.end+timedelta(hours=1))
    from apps.profiles.test_classroom import gate
    gate({"op":"observe","members":[]})
    page=TeachingPage.objects.select_related("room").get()
    assert page.room.closed and bytes(page.snapshot)==b"shared-only"
    for who in [l,t]:
        response=logged(who).get(endpoint)
        assert response.data=={"snapshot":snap,"has_earlier":False} and "no-store" in response["Cache-Control"]
        assert logged(who).post(endpoint,{}).status_code==405
        assert logged(who).post(url(b)+"classroom/",{}).status_code==403
    for role in ["student","instructor"]:
        assert logged(UserFactory(role=role)).get(endpoint).status_code==404
    assert APIClient().get(endpoint).status_code==401
    assert store(grant,"save",base=1,snapshot=snap).status_code==403
    b.status="cancelled";b.save(update_fields=["status"])
    assert logged(l).get(endpoint).data=={"snapshot":snap,"has_earlier":False}
    assert TeachingPage.objects.get().revision==1

def test_saved_zones_do_not_rewrite_booking_terms(ready):
    b,l,t,_=ready
    old=b.teacher_timezone,b.learner_timezone,b.start,b.end
    TeachingCalendar.objects.filter(instructor=b.instructor).update(timezone="Africa/Conakry")
    LearnerLanguageProfile.objects.create(user=l,language=b.offer.language,target_level="B2",goal="work",
        timezone="Asia/Kolkata")
    for actor,zone in ((t,"Africa/Conakry"),(l,"Asia/Kolkata")):
        details=logged(actor).get(url(b)).data
        assert details["timezone"]==zone and details["start"]==b.start
    b.refresh_from_db()
    assert old==(b.teacher_timezone,b.learner_timezone,b.start,b.end)


@pytest.mark.django_db(transaction=True)
def test_two_teacher_tabs_cannot_both_apply_a_stale_page_order(ready):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from django.db import close_old_connections,connections
    b,_,teacher,_=ready
    family=uuid4().hex
    endpoint,_=ticket(logged(teacher,family),b)
    barrier=Barrier(2)
    def add():
        close_old_connections()
        try:
            client=logged(teacher,family)
            barrier.wait(timeout=8)
            return client.post(endpoint.replace("document/","pages/"),{"version":1,"action":"add","page":1},format="json").status_code
        finally:connections.close_all()
    with ThreadPoolExecutor(2) as pool:
        futures=[pool.submit(add) for _ in range(2)]
        assert sorted(f.result(timeout=15) for f in futures)==[200,409]
    assert list(TeachingPage.objects.order_by("number").values_list("number",flat=True))==[1,2]

def test_moved_lesson_revokes_page_not_pending_proposal(ready,settings,monkeypatch):
    b,learner,teacher,original=ready
    monkeypatch.setattr(timezone,"now",lambda:original)
    settings.CLASSROOM_EARLY_LEARNER=96*60
    _,grant=ticket(logged(learner),b)
    p=proposal(b,teacher)
    assert store(grant).status_code==200
    assert post(b,learner,payload(b,learner,"accept",proposal=p)).status_code==200
    assert store(grant).status_code==403
    assert store(grant,"save",base=0,snapshot="AQI=").status_code==403
