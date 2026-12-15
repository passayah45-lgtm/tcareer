from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from apps.profiles.advanced_study import next_interval
from apps.profiles.education_models import StudyWord, WordRecall
from apps.profiles.test_english_education import BASE, people, resource  # noqa: F401
from apps.profiles.test_trial_booking import client
from apps.profiles.test_lesson_management import booked_lesson_fixture, calendar_offer_fixture  # noqa: F401

pytestmark=pytest.mark.django_db
URL=BASE+"development/"


def post(actor, action, data):
    return client(actor).post(URL+action+"/",data,format="json")


def test_new_learner_and_daily_choice(people):
    learner,other,teacher=people
    first=resource(teacher,title="A request")
    second=resource(teacher,title="B request")
    resource(teacher,title="AA withdrawn",withdrawn=True)
    assert client(learner).get(URL).data["daily"]["id"]==first.pk
    assert post(learner,"replace",{"resource":str(first.pk)}).status_code==200
    assert client(learner).get(URL).data["daily"]["id"]==second.pk
    assert client(other).get(URL).data["daily"]["id"]==first.pk
    assert client(teacher).get(URL).status_code==403


def test_recall_retry_conflict_and_isolation(people):
    learner,other,_=people
    word={"key":str(uuid4()),"word":"request","definition":"An act of asking"}
    for _ in range(2):
        assert post(learner,"personal",word).status_code==200
    w=StudyWord.objects.get()
    due=w.due
    payload={"key":str(uuid4()),"rating":"good","version":1}
    path=f"words/{w.pk}/recall"
    assert post(other,path,payload).status_code==404
    for _ in range(2):
        assert post(learner,path,payload).status_code==200
    assert post(learner,path,{**payload,"key":str(uuid4())}).status_code==409
    w.refresh_from_db()
    assert w.due==due+timedelta(days=3)
    assert WordRecall.objects.count()==1
    result=client(learner).get(URL).data
    assert result["due"]==0 and result["week"]["reviews"]==1
    assert result["recent_reviews"][0]["term"]=="request"
    assert client(other).get(URL).data["recent_reviews"]==[]


def test_targets_are_optional_versioned_and_private(people):
    a,b,_=people
    d={"version":1,"targets":{"days_per_week":4}}
    assert post(a,"targets",d).status_code==200
    assert post(a,"targets",d).status_code==409
    assert post(a,"targets",{"version":2,"targets":{"days_per_week":8}}).status_code==400
    assert client(a).get(URL).data["targets"]==d["targets"]
    assert client(b).get(URL).data["targets"]=={}


def test_word_collection_history_and_owner_filters(people):
    learner,stranger,teacher=people
    assert post(learner,"personal",{"key":str(uuid4()),"word":"steady","definition":"Stable"}).status_code==200
    word=StudyWord.objects.get()
    path=URL+"words/"
    query=lambda user,view:client(user).get(path,{"view":view})
    assert query(learner,"due").data["count"]==query(learner,"new").data["count"]==1
    assert post(learner,f"words/{word.pk}/recall",{"key":str(uuid4()),"version":1,"rating":"difficult"}).status_code==200
    assert query(learner,"new").data["count"]==query(learner,"due").data["count"]==0
    assert query(learner,"difficult").data["results"][0]["word"]=="steady"
    assert query(learner,"history").data["results"][0]["rating"]=="difficult"
    for view in ("all","difficult","history"):
        assert query(stranger,view).data["count"]==0
    assert query(teacher,"history").status_code==403
    assert query(learner,"unknown").status_code==400


@pytest.mark.parametrize(("previous","rating","expected"),[(0,"again",1),(14,"difficult",2),(7,"good",14),(45,"easy",90)])
def test_recall_intervals(previous,rating,expected):
    assert next_interval(previous,rating)==expected


def test_recall_checkpoint_and_local_day(people,monkeypatch):
    from django.utils import timezone
    from apps.geo.models import Language
    from apps.profiles.models import LearnerLanguageProfile
    a,_,_=people
    en,_=Language.objects.get_or_create(code="en",defaults={"name_en":"English"})
    LearnerLanguageProfile.objects.create(user=a,language=en,target_level="B1",timezone="Asia/Kolkata")
    monkeypatch.setattr(timezone,"now",lambda: datetime(2026,12,6,20,30,tzinfo=UTC))
    assert post(a,"personal",{"key":str(uuid4()),"word":"change","definition":"To make different"}).status_code==200
    w=StudyWord.objects.get()
    assert str(w.due)=="2026-12-07"
    check=lambda: [c for c in client(a).get(BASE+"plan/").data["checkpoints"] if c["kind"]=="Vocabulary recall"]
    assert not check()
    assert post(a,"begin-recall",{}).status_code==200
    assert check()[0]["href"].endswith("#vocabulary")
    assert post(a,f"words/{w.pk}/recall",{"key":str(uuid4()),"version":1,"rating":"again"}).status_code==200
    assert not check()
    assert client(a).get(URL).data["week"]==dict(activities=0,reviews=1,days=1)


def test_local_reminders_opt_in_preference_duplicate_and_no_email(people):
    from apps.notifications.models import EmailDelivery,Notification,NotificationPreference
    from apps.profiles.education_models import StudySequence
    from apps.profiles.management.commands.english_study_reminders import remind
    a,_,_=people
    assert post(a,"personal",{"key":str(uuid4()),"word":"early","definition":"Before a time"}).status_code==200
    seq=StudySequence.objects.get(learner=a)
    assert not remind(seq.pk)
    assert post(a,"targets",{"version":1,"targets":{"reminders":True}}).status_code==200
    pref=NotificationPreference.objects.create(user=a,category="course_updates",in_app_enabled=False)
    assert not remind(seq.pk)
    pref.in_app_enabled=True
    pref.save()
    assert remind(seq.pk) and not remind(seq.pk)
    assert Notification.objects.filter(recipient=a,event_key__startswith="english-study:").count()==1
    assert not EmailDelivery.objects.filter(recipient=a).exists()
    from apps.profiles.tasks import english_study_reminders
    assert english_study_reminders.run()==0


def test_feedback_source_uses_only_owned_published_revision(setup,monkeypatch):
    from apps.profiles import english_study
    from apps.profiles.postlesson_models import LessonReportVersion
    from apps.users.tests.factories import UserFactory
    monkeypatch.setattr(english_study.qa_timing,"model",lambda:None)
    booking,a,teacher,_=setup
    def report(sequence,published,word):
        return LessonReportVersion.objects.create(booking=booking,author=teacher,sequence=sequence,
            request_id=uuid4(),published=published,content={"words":[{"word":word,"definition":"Meaning"}],
            "corrections":[{"original":"I goes","corrected":"I go","topic":"Present simple","explanation":"Use go with I"}]})
    valid=report(1,True,"public"); draft=report(2,False,"not released")
    outsider=UserFactory(role="student")
    payload={"origin":"feedback","revision":str(valid.pk),"index":0}
    assert post(outsider,"import",payload).status_code==404
    assert post(a,"import",{**payload,"revision":str(draft.pk)}).status_code==404
    assert post(a,"import",payload).status_code==200
    recent=client(a).get(URL).data
    assert "not released" not in str(recent) and recent["corrections"][0]["corrected"]=="I go"
    assert not client(outsider).get(URL).data["corrections"]
    report(3,True,"new edition")
    assert post(a,"import",payload).status_code==404
    assert StudyWord.objects.get().content["word"]=="public"


def test_completed_work_and_demo_rows_are_not_new_recommendations(people):
    from apps.profiles.education_models import PracticeAttempt
    from django.utils import timezone
    a,_,teacher=people
    r=resource(teacher,category="writing")
    resource(teacher,title="QA only",local_qa=True)
    PracticeAttempt.objects.create(learner=a,resource=r,submitted_at=timezone.now(),result={"possible":0,"correct":0})
    data=client(a).get(URL).data
    assert data["daily"] is None and data["by_skill"]=={"writing":1}
    assert data["objective"]["possible"]==0 and "First writing activity finished" in data["milestones"]


def test_curriculum_pins_edition_and_keeps_completed_work(people):
    from django.utils import timezone
    from apps.geo.models import Language
    from apps.profiles.education_models import AcademicItem, AcademicRelease, PracticeAttempt
    learner,reviewer,teacher=people
    en,_=Language.objects.get_or_create(code="en",defaults={"name_en":"English"})
    r=resource(teacher)
    item=AcademicItem.objects.create(kind="curriculum",language=en,author=teacher)
    content={"title":"Workshop","modules":[{"title":"Requests","objective":"Ask politely","resources":[str(r.pk)]}]}
    first=AcademicRelease.objects.create(item=item,number=1,content=content,reviewer=reviewer,publisher=teacher)
    assert post(learner,"follow",{"version":1,"edition":str(first.pk)}).status_code==404
    item.live=first;item.save()
    assert post(learner,"follow",{"version":1,"edition":str(first.pk)}).status_code==200
    p=client(learner).get(URL).data
    assert p["curriculum"]["finished"]==0 and p["daily"]["module"]=="Requests"
    PracticeAttempt.objects.create(learner=learner,resource=r,submitted_at=timezone.now())
    second=AcademicRelease.objects.create(item=item,number=2,content={**content,"title":"Later edition"},reviewer=reviewer,publisher=teacher)
    item.live=second;item.save()
    assert post(learner,"targets",{"version":2,"targets":{"minutes_per_day":12}}).status_code==200
    p=client(learner).get(URL).data["curriculum"]
    assert p["edition"]==1 and p["newer"] and p["finished"]==1 and not p["next"]
    item.live=None;item.save()
    assert client(learner).get(URL).data["curriculum"]=={"unavailable":True}


def test_known_duration_and_seven_skills(people):
    from apps.profiles.english_specialties import SKILLS
    from apps.profiles.education_models import PracticeAttempt
    from django.utils import timezone
    a,_,t=people
    for skill in SKILLS:
        r=resource(t,category=skill,title=skill)
        PracticeAttempt.objects.create(learner=a,resource=r,submitted_at=timezone.now(),result={"possible":1,"correct":0})
    resource(t,title="Long discussion",category="speaking",definition={"kind":"speaking","content":{"duration_minutes":25}})
    assert post(a,"targets",{"version":1,"targets":{"minutes_per_day":5}}).status_code==200
    d=client(a).get(URL).data
    assert d["daily"] is None and d["objective"]=={"correct":0,"possible":7}
    assert set(d["by_skill"])==set(SKILLS)


@pytest.mark.django_db(transaction=True)
def test_simultaneous_recalls_do_not_double_advance(people):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from django.db import close_old_connections, connections
    a,_,_=people
    post(a,"personal",{"key":str(uuid4()),"word":"arrival","definition":"Coming to a place"})
    w=StudyWord.objects.get()
    barrier=Barrier(2)
    def submit():
        close_old_connections()
        try:
            barrier.wait(timeout=5)
            return post(a,f"words/{w.pk}/recall",{"key":str(uuid4()),"version":1,"rating":"good"}).status_code
        finally:
            connections.close_all()
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(submit) for _ in range(2)]
        assert sorted(f.result(timeout=20) for f in futures)==[200,409]
    assert WordRecall.objects.filter(word=w).count()==1
