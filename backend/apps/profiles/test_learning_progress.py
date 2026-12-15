from uuid import uuid4
from datetime import timedelta
import pytest
from django.utils import timezone
from rest_framework.test import APIClient
from apps.profiles import qa_timing
from apps.profiles.postlesson_models import LessonReportVersion, LessonHomework
from apps.profiles.test_classroom import logged, booked_lesson_fixture, calendar_offer_fixture
from apps.users.tests.factories import UserFactory

pytestmark=pytest.mark.django_db
url="/api/v1/english/progress/"

@pytest.mark.parametrize("view",["overview","lessons","skills","words","corrections","feedback","homework","people"])
def test_history_visibility(setup,monkeypatch,view):
    b,l,t,_=setup
    now=b.end+timedelta(days=1)
    monkeypatch.setattr(timezone,"now",lambda:now)
    demo=qa_timing.model() is not None
    for i,content in enumerate([{"summary":"Earlier"},{"summary":"Published","skills":[{"skill":"reading","assessment":"Developing"}],
        "words":[{"word":"library"}],"corrections":[{"original":"I has","corrected":"I have"}]},{"summary":"SECRET-INTERNAL"}]):
        LessonReportVersion.objects.create(booking=b,author=t,sequence=i+1,request_id=uuid4(),published=i!=2,content=content)
    LessonHomework.objects.create(booking=b,category="grammar",token=uuid4(),state="assigned",definition={"title":"Grammar practice","expected":"SECRET-ANSWER"})
    params=dict(view=view,demo=int(demo))
    result=logged(l).get(url,params)
    assert result.status_code==200,result.data
    assert "SECRET" not in str(result.data) and "Earlier" not in str(result.data)
    stranger=logged(UserFactory()).get(url,params)
    assert stranger.status_code==200 and str(b.pk) not in str(stranger.data)
    if view=="overview":
        assert result.data["reports"]==1 and result.data["words"]==1 and result.data["homework"]["assigned"]==1
        assert result.data["scores"]["possible"] is None
        if demo:assert logged(l).get(url).data["historical"]==0
    else:assert result.data["count"]==1
    assert APIClient().get(url).status_code in (401,403)


def test_dashboard_roles_and_entry(setup):
    b,l,t,_=setup
    path="/api/v1/english/dashboard/"
    for actor in (l,t):
        response=logged(actor).get(path)
        assert response.status_code==200,response.data
        assert response.data["lesson"]["id"]==str(b.pk)
        assert response.data["lesson"]["entry_state"]!="open"
        assert response.data["homework"]==[] and response.data["drafts"]==[]
    assert logged(UserFactory()).get(path).data["lesson"] is None
    assert APIClient().get(path).status_code in (401,403)


def test_weighted_results_revisions_and_cancelled_attendance(setup,monkeypatch):
    from apps.profiles.classroom_models import Classroom, ClassroomActivity, LessonFinding
    from apps.profiles.postlesson_models import HomeworkEvent
    b,l,t,_=setup
    monkeypatch.setattr(timezone,"now",lambda:b.end+timedelta(days=1))
    room=Classroom.objects.create(booking=b,start=b.start,end=b.end,closed=True)
    for i,(ok,no,released) in enumerate([(1,0,True),(2,2,True),(0,3,False),(0,0,True)]):
        ClassroomActivity.objects.create(room=room,client_id=uuid4(),page=1,position=i+1,state="completed",
            definition={"kind":"grammar"},answers=["private"],released=released,grade={"possible":ok+no,"correct":ok,"incorrect":no})
    ass=LessonHomework.objects.create(booking=b,definition={"title":"Practice"},state="revision_requested",token=uuid4())
    for i in (1,2):
        HomeworkEvent.objects.create(assignment=ass,actor=l,request_id=uuid4(),sequence=i,action="submit" if i==1 else "resubmit")
    LessonFinding.objects.create(booking=b,scheduled_start=b.start,closed_at=b.end,policy_percent=80,outcome="attended",original_seconds=1400,extra_seconds=0)
    params={"demo":int(qa_timing.model() is not None)}
    data=logged(l).get(url,params).data
    assert data["scores"]=={"correct":3,"incorrect":2,"possible":5}
    assert data["activities"][0]["count"]==4
    assert data["homework"]==dict(assigned=1,submitted=1,reviewed=0,revision=1)
    assert data["together_seconds"]==1400 and data["attended"]==1
    b.status="cancelled";b.save(update_fields=["status"])
    assert logged(l).get(url,params).data["attended"]==0


def test_measured_interval_union_and_participant_zones(setup,monkeypatch):
    from apps.profiles.calendar_models import TeachingCalendar
    from apps.profiles.models import LearnerLanguageProfile
    from apps.profiles.classroom_models import Classroom, ClassroomEvent, ClassroomLease, LessonFinding
    b,l,t,_=setup
    TeachingCalendar.objects.filter(instructor=b.instructor).update(timezone="Asia/Kolkata")
    LearnerLanguageProfile.objects.update_or_create(user=l,language=b.offer.language,defaults={"timezone":"Africa/Conakry"})
    path="/api/v1/english/dashboard/"
    student=logged(l).get(path).data["lesson"];teacher=logged(t).get(path).data["lesson"]
    assert student["timezone"]=="Africa/Conakry" and teacher["timezone"]=="Asia/Kolkata"
    assert student["start"]==teacher["start"]==b.start
    room=Classroom.objects.create(booking=b,start=b.start,end=b.end,closed=True)
    lease=ClassroomLease.objects.create(room=room,user=l,family="isolated",auth_until=b.end)
    for a,z in [(-5,10),(5,20),(25,30)]:
        e=ClassroomEvent.objects.create(room=room,lease=lease,kind="joined",verified_through=b.start+timedelta(seconds=z))
        ClassroomEvent.objects.filter(pk=e.pk).update(created_at=b.start+timedelta(seconds=a))
    LessonFinding.objects.create(booking=b,scheduled_start=b.start,closed_at=b.end,policy_percent=80,outcome="partial")
    monkeypatch.setattr(timezone,"now",lambda:b.end+timedelta(days=1))
    assert logged(l).get(url,{"demo":int(qa_timing.model() is not None)}).data["verified_seconds"]==25
    home = logged(l).get("/api/v1/jobs/student/dashboard/?summary_only=1").json()["data"]
    assert home["english"]["verified_seconds"] == 25
    assert home["english"]["timezone"] == "Africa/Conakry"

def test_dashboard_summary_counts_include_all_records_without_private_disclosure(setup, monkeypatch):
    b, learner, teacher, _ = setup
    now = b.end + timedelta(days=10)
    monkeypatch.setattr(timezone, "now", lambda: now)
    path = "/api/v1/english/dashboard/"
    for state in ["draft", "assigned", "in_progress", "revision_requested", "submitted", "under_review", "reviewed"] * 2:
        LessonHomework.objects.create(booking=b, state=state, token=uuid4(), definition={"title":"Private title"})
    for seq, published in enumerate([True, True, False], start=1):
        version = LessonReportVersion.objects.create(booking=b, author=teacher, sequence=seq,
            request_id=uuid4(), published=published, content={"summary":"Private title"})
        if seq == 2:
            report_id = version.pk
    boundary = now - timedelta(days=7)
    LessonReportVersion.objects.filter(pk=report_id).update(created_at=boundary)
    def summary(actor):
        data = logged(actor).get(path, {"summary_only":1}).data
        assert not {"drafts","homework","reports"}.intersection(data)
        assert "Private title" not in str(data)
        return data["summaries"]
    assert summary(learner) == {"homework":{"new":2,"in_progress":4,"history":6}, "feedback":{"new":1,"previous":0}}
    assert summary(teacher) == {"homework":{"drafts":2,"with_learner":6,"awaiting_review":4,"reviewed":2},
                               "feedback":{"drafts":1,"published":1}}
    LessonReportVersion.objects.filter(pk=report_id).update(created_at=boundary-timedelta(microseconds=1))
    assert summary(learner)["feedback"] == {"new":1,"previous":0}
    assert logged(learner).post(f"/api/v1/english/lessons/{b.pk}/feedback/{report_id}/viewed/").status_code == 200
    assert summary(learner)["feedback"] == {"new":0,"previous":1}
    assert not any(summary(UserFactory())["homework"].values())
    args = {"view":"feedback","feedback_state":"draft","demo":int(qa_timing.model() is not None)}
    assert logged(learner).get(url,args).status_code == 403
    assert logged(teacher).get(url,args).data["count"] == 1

