from datetime import timedelta
from decimal import Decimal
from uuid import uuid4
import pytest
from django.utils import timezone
from rest_framework.test import APIClient
from apps.geo.lesson_currency import equivalent, lesson_rate
from apps.geo.models import ExchangeRate, Currency
from apps.profiles.classroom_models import LessonFinding, Classroom, ClassroomActivity
from apps.profiles.lesson_insights import finalize
from apps.profiles.postlesson_models import LessonReportVersion, LessonHomework
from apps.profiles.test_classroom import ready,logged,booked_lesson_fixture,calendar_offer_fixture
from apps.profiles.test_lesson_management import url
from apps.profiles import qa_timing
from apps.users.tests.factories import UserFactory

pytestmark=pytest.mark.django_db


@pytest.mark.parametrize("historical,changed,ambiguous,state",[
    (True,True,False,"used"),(True,False,False,"available"),(True,True,True,"review_required"),
    (False,False,False,"available")])
def test_decision_evidence(ready,monkeypatch,historical,changed,ambiguous,state):
    b,l,t,_=ready
    clock=[b.end+timedelta(hours=1)]
    monkeypatch.setattr(timezone,"now",lambda:clock[0])
    auto=finalize(b.pk)
    clock[0]+=timedelta(seconds=-5 if ambiguous else 5)
    outcome="partial" if changed else auto.outcome
    c=logged(t);path=url(b)+"attendance/"
    if historical:
        row=b.attendance_reviews.create(outcome=outcome,teacher=t,explanation="Confidential observation",
            client_id=uuid4(),local_qa=qa_timing.model() is not None)
    else:
        assert c.post(path,{"outcome":outcome,"previous":None,"client_id":str(uuid4())},format="json").status_code==200
        row=b.attendance_reviews.get()
    before=c.get(path).data
    assert before["correction_state"]==state and bool(before["corrected_at"])==(state=="used")
    req=dict(previous=str(row.pk),client_id=str(uuid4()),outcome="early_finish",explanation="Finished by agreement.")
    for _ in range(2):
        assert c.post(path,req,format="json").status_code==(200 if state=="available" else 409)
    assert b.attendance_reviews.count()==(2 if state=="available" else 1)
    row.refresh_from_db()
    assert row.outcome==outcome and (row.is_correction is None if historical else row.is_correction is False)
    assert LessonFinding.objects.get(booking=b).outcome==auto.outcome
    assert "Confidential observation" not in str(logged(l).get(path).data)


def test_factual_report_privacy_and_oral_only(ready,monkeypatch):
    b,l,t,_=ready
    path=url(b)+"factual-report/"
    assert logged(t).get(path).data=={"report":None}
    monkeypatch.setattr(timezone,"now",lambda:b.end+timedelta(hours=2))
    LessonReportVersion.objects.create(booking=b,author=t,sequence=1,request_id=uuid4(),published=False,content={"summary":"SECRET-DRAFT"})
    LessonHomework.objects.create(booking=b,token=uuid4(),definition={"title":"SECRET-DRAFT"})
    oral=logged(l).get(path).data["report"]
    assert oral["activities"]==0 and oral["work"]==oral["pages"]==oral["homework"]==[] and oral["original_seconds"] is None
    room=Classroom.objects.create(booking=b,start=b.start,end=b.end,closed=True)
    for i,released in enumerate([True,False]):
        ClassroomActivity.objects.create(room=room,client_id=uuid4(),page=1,position=i+1,state="completed",
            definition={"kind":"grammar","title":"Grammar"},answers=["SECRET-ANSWER"],released=released,grade={"possible":3,"correct":2,"incorrect":1})
    for actor in (l,t):
        data=logged(actor).get(path).data
        assert "SECRET" not in str(data)
        assert [r["score"] for r in data["report"]["work"]].count({"possible":3,"correct":2})==1
        assert [r["score"] for r in data["report"]["work"]].count(None)==1
    assert LessonFinding.objects.filter(booking=b).count()==1 and not b.report_versions.filter(published=True).exists()
    LessonReportVersion.objects.create(booking=b,author=t,sequence=2,request_id=uuid4(),published=True,
        content={"topic":"Introductions","practice":"Review greetings","words":[{"word":"hello","internal":"SECRET-LEGACY"}]})
    LessonReportVersion.objects.create(booking=b,author=t,sequence=3,request_id=uuid4(),published=False,
        content={"topic":"SECRET-NEW-DRAFT"})
    result=logged(l).get(path).data
    assert result["report"]["teacher_contributions"]=={"topic":"Introductions","practice":"Review greetings","words":[{"word":"hello"}]}
    assert "SECRET" not in str(result) and b.report_versions.count()==3
    assert logged(UserFactory()).get(path).status_code==404 and APIClient().get(path).status_code==401


@pytest.mark.parametrize("amount,source,target,expected",[("12","USD","GNF","108000"),("90045","GNF","USD","10.01"),
    ("0","GNF","USD","0.00"),("20","USD","USD","20.00"),("1.235","USD","USD","1.24")])
def test_precision(amount,source,target,expected):
    assert equivalent(Decimal(amount),source,target,(Decimal("9000"),"fixture","date"))["amount"]==expected


def test_rate_trust_age_and_preferences(ready,settings):
    b,l,t,_=ready
    settings.LESSON_DEMO_USD_GNF=None
    settings.LESSON_APPROVED_FX_SOURCES=("approved",)
    gnf,_=Currency.objects.get_or_create(code="GNF",defaults={"name":"Franc"})
    r,_=ExchangeRate.objects.update_or_create(from_currency_id="USD",to_currency=gnf,defaults={"source":"approved","rate":"9123"})
    assert lesson_rate()[0]==Decimal("9123")
    assert lesson_rate(r.fetched_at+timedelta(hours=25)) is None
    assert lesson_rate(r.fetched_at-timedelta(seconds=1)) is None
    assert equivalent(Decimal("12"),"USD","GNF",None)["amount"] is None
    pref="/api/v1/english/display-currency/"
    for user,code in [(t,"USD"),(l,"GNF")]:
        assert logged(user).put(pref,{"currency":code},format="json").status_code==200
    for user,code in [(t,"USD"),(l,"GNF")]:
        user.refresh_from_db();assert logged(user).get(pref).data["currency"]==code
    assert APIClient().get(pref).status_code==401
    b.refresh_from_db();assert b.price==0 and b.currency=="USD"


def test_dashboard_preserves_distinct_same_title_assignments_and_latest_feedback(ready,monkeypatch):
    b,l,t,_=ready
    for _ in range(2):
        LessonHomework.objects.create(booking=b,state="assigned",token=uuid4(),definition={"title":"Practice"})
    for i in range(2):
        LessonReportVersion.objects.create(booking=b,author=t,request_id=uuid4(),sequence=i+1,published=True,
                                           content={"topic":"Practice","summary":"Published observation"})
    path="/api/v1/english/dashboard/"
    data=logged(l).get(path,{"display_currency":"GNF"}).data
    assert data["totals"]=={"upcoming":1,"homework":2,"reports":1}
    assert len({r["assignment"] for r in data["homework"]})==2 and len(data["reports"])==1
    assert all(r["name"]==b.teacher_name and r["date"]==b.start for r in data["homework"]+data["reports"])
    assert data["lesson"]["listing"]["equivalent"]["amount"]=="0"
    assert logged(t).get(path).data["totals"]["homework"]==0
    monkeypatch.setattr(timezone,"now",lambda:b.end+timedelta(hours=1))
    ended=logged(l).get(path).data
    assert ended["lesson"] is None and ended["upcoming"]==[] and ended["totals"]["upcoming"]==0


def test_equivalents_do_not_reprice_offers_filter_limits_or_bookings(ready,settings):
    b,_,_,_=ready
    settings.LESSON_DEMO_USD_GNF="9000"
    settings.LESSON_DEMO_RATE_DATE="2026-12-01"
    offer=b.offer;offer.price=Decimal("12.00");offer.save(update_fields=["price"])
    path="/api/v1/english/teachers/"
    c=APIClient()
    for lower,expected in [("12",1),("13",0)]:
        rows=c.get(path,{"currency":"USD","min_price":lower,"display_currency":"GNF"}).data["results"]
        assert len(rows)==expected
        if rows:
            row=rows[0]
            assert row["equivalent"]["amount"]=="108000" and Decimal(row["price"])==12 and row["currency"]=="USD"
    assert "equivalent" not in c.get(path+str(offer.pk)+"/").data
    offer.refresh_from_db();b.refresh_from_db()
    assert offer.price==12 and b.price==0 and b.currency=="USD"

