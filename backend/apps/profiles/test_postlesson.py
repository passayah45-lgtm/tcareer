from datetime import timedelta
from uuid import uuid4
import pytest
from django.utils import timezone
from rest_framework.test import APIClient
from apps.notifications.models import Notification
from apps.profiles.postlesson_models import FeedbackReadReceipt, LessonReportVersion
from apps.profiles.test_classroom import logged, booked_lesson_fixture, calendar_offer_fixture
from apps.profiles.test_lesson_management import url
from apps.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def ended(setup,monkeypatch):
    b,l,t,_=setup
    monkeypatch.setattr(timezone,"now",lambda:b.end+timedelta(hours=1))
    return b,logged(t),logged(l)


def test_report_draft_publication_replay_and_private_update(ended):
    b,t,l=ended; path=url(b)+"feedback/"
    def body(previous,action,**content):
        return dict(previous=previous,action=action,content=content,request_id=str(uuid4()))
    assert l.get(path).data=={"publication":None}
    draft=body(None,"draft",topic="Private")
    d=t.post(path,draft,format="json");assert d.status_code==200,d.data
    assert l.get(path).data=={"publication":None}
    assert t.post(path,body(None,"draft",summary="stale"),format="json").status_code==409
    assert t.post(path,body(d.data["token"],"publish"),format="json").status_code==400
    pub=body(d.data["token"],"publish",summary="First")
    published=t.post(path,pub,format="json");assert published.status_code==200
    assert t.post(path,pub,format="json").status_code==200
    assert Notification.objects.filter(action_url__endswith="#feedback").count()==1
    later=t.post(path,body(published.data["token"],"draft",summary="Private revision"),format="json")
    assert l.get(path).data["publication"]["content"]=={"summary":"First"}
    updated=t.post(path,body(later.data["token"],"publish",summary="Final"),format="json")
    assert updated.data["publication"]["updated_at"]
    assert LessonReportVersion.objects.filter(booking=b).count()==4
    assert l.get(path).data["publication"]["content"]=={"summary":"Final"}
    assert b.status=="confirmed"


def test_report_participants_and_closed_state(ended):
    b,t,l=ended;path=url(b)+"feedback/"
    body=dict(previous=None,action="draft",content={},request_id=str(uuid4()))
    assert l.post(path,body,format="json").status_code==403
    outsider=logged(UserFactory());assert outsider.get(path).status_code==404
    assert outsider.post(path,body,format="json").status_code==404
    assert APIClient().get(path).status_code in (401,403)
    b.status="cancelled";b.save(update_fields=["status"])
    assert t.post(path,body,format="json").status_code==409
    assert l.get(path).data=={"publication":None}


def test_optional_feedback_release_and_validation(ended):
    b,t,l=ended;path=url(b)+"feedback/"
    fields={"summary":"Daily routines","skills":[{"skill":"writing","assessment":"Developing","explanation":"Use complete sentences."}],
            "corrections":[{"original":"She go","corrected":"She goes","explanation":"Use the singular form."}],
            "words":[{"word":"commute","definition":"Travel to work","example":"I commute by train."}],"resource":"Teaching pages and notes"}
    def send(data,previous=None):
        return t.post(path,dict(previous=previous,action="publish",content=data,request_id=str(uuid4())),format="json")
    assert send({**fields,"skills":fields["skills"]*2}).status_code==400
    assert send({**fields,"words":[{"word":"commute"}]}).status_code==400
    assert send({**fields,"private_note":"secret"}).status_code==400
    assert l.get(path).data=={"publication":None}
    assert send(fields).status_code==200
    assert l.get(path).data["publication"]["content"]==fields


def test_quick_assessment_alone_and_no_implicit_findings(ended):
    b,t,l=ended
    path=url(b)+"feedback/"
    def submit(content):
        return t.post(path,dict(action="publish",previous=None,request_id=str(uuid4()),content=content),format="json")
    for blank in ({},{"summary":"   "},{"skills":[{"skill":"writing","assessment":"Not assessed"}]}):
        assert submit(blank).status_code==400
    assert not LessonReportVersion.objects.filter(booking=b).exists()
    assert not Notification.objects.filter(action_url__endswith="#feedback").exists()
    assessed={"skills":[{"skill":"listening","assessment":"Strength demonstrated"}]}
    assert submit(assessed).status_code==200
    assert l.get(path).data["publication"]["content"]==assessed
    assert FeedbackReadReceipt.objects.count()==0


def test_explicit_objectives_and_participant_names_never_come_from_drafts(ended):
    b,t,l=ended
    def facts():return l.get(url(b)+"factual-report/").data["report"]
    assert facts()["learner"]==b.learner.full_name
    assert facts()["activities_ended"]==0 and facts()["original_seconds"] is None
    assert facts()["teacher_contributions"]=={}
    path=url(b)+"feedback/"
    draft=t.post(path,dict(action="draft",previous=None,request_id=str(uuid4()),
                           content={"objectives":"Unreleased objectives"}),format="json")
    assert draft.status_code==200 and "Unreleased objectives" not in str(facts())
    publication=t.post(path,dict(action="publish",previous=draft.data["token"],request_id=str(uuid4()),
                                 content={"objectives":"Practise directions"}),format="json")
    assert publication.status_code==200
    assert facts()["teacher_contributions"]=={"objectives":"Practise directions"}
    assert l.get(path).data["publication"]["content"]=={"objectives":"Practise directions"}


def test_read_receipt_survives_new_session_and_tracks_only_displayed_revision(ended):
    from apps.profiles import qa_timing
    b,t,l=ended
    path=url(b)+"feedback/"
    dashboard="/api/v1/english/dashboard/?summary_only=1"
    history="/api/v1/english/progress/"
    args={"view":"feedback","demo":int(qa_timing.model() is not None)}
    def publish(text, previous=None):
        return t.post(path,dict(action="publish",previous=previous,content={"summary":text},
                                request_id=str(uuid4())),format="json").data["token"]
    first=publish("First")
    LessonReportVersion.objects.filter(pk=first).update(created_at=timezone.now()-timedelta(days=90))
    assert l.get(dashboard).data["summaries"]["feedback"]=={"new":1,"previous":0}
    assert l.get(history,args).data["rows"][0]["viewed"] is False
    assert l.get(path).data["publication"]["revision"]==first
    assert FeedbackReadReceipt.objects.count()==0
    read=path+str(first)+"/viewed/"
    assert l.post(read).status_code==200
    receipt=FeedbackReadReceipt.objects.get()
    another_device=logged(b.learner)
    assert another_device.post(read).status_code==200
    assert FeedbackReadReceipt.objects.get().viewed_at==receipt.viewed_at
    assert another_device.get(history,args).data["rows"][0]["viewed"] is True
    assert another_device.get(dashboard).data["summaries"]["feedback"]=={"new":0,"previous":1}
    second=publish("Second",first)
    assert l.post(read).status_code==200  # delayed old tab
    assert l.get(dashboard).data["summaries"]["feedback"]=={"new":1,"previous":0}
    assert l.post(path+str(second)+"/viewed/").status_code==200
    assert another_device.get(dashboard).data["summaries"]["feedback"]=={"new":0,"previous":1}
    assert FeedbackReadReceipt.objects.filter(learner=b.learner).count()==2


def test_read_receipt_authorization_and_private_draft(ended):
    b,t,l=ended
    path=url(b)+"feedback/"
    draft=t.post(path,dict(action="draft",previous=None,content={"summary":"Private draft"},
                           request_id=str(uuid4())),format="json").data["token"]
    assert l.post(path+str(draft)+"/viewed/").status_code==404
    assert l.get(path).data=={"publication":None}
    revision=t.post(path,dict(action="publish",previous=draft,content={"summary":"Released"},
                              request_id=str(uuid4())),format="json").data["token"]
    read=path+str(revision)+"/viewed/"
    assert t.post(read).status_code==403
    assert logged(UserFactory()).post(read).status_code==404
    assert APIClient().post(read).status_code in (401,403)
    assert l.post(path+str(uuid4())+"/viewed/").status_code==404
    assert FeedbackReadReceipt.objects.count()==0

