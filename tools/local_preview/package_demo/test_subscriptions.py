from datetime import datetime, timedelta, timezone as tz
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4
import pytest
from django.db import IntegrityError,transaction
from django.http import Http404
from django.test import override_settings
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied,ValidationError
from apps.payments.models import Subscription
from apps.profiles.test_teaching_calendar import calendar_offer_fixture,write
from apps.profiles.test_trial_booking import client
from apps.users.tests.factories import UserFactory
from . import scheduling as sched,services as svc,subscriptions as sub
from .models import LearningAgreement,LessonCycle,Movement,PlanInstruction,Revision
from .test_packages import shop,CONFIG,ROOT
from .test_scheduling import race,trial

pytestmark=pytest.mark.django_db(transaction=True)


@pytest.fixture
def monthly(shop):
    o,t,l=shop
    reviewer=Revision.objects.get(offer=o,number=1).publication.reviewer
    r=svc.configure(t,o.pk,{**CONFIG,"previous":1,"monthly":[4,8,12,16]})
    with pytest.raises(ValidationError):sub.start(l,o.pk,2,4,False,uuid4())
    svc.publish(reviewer,o.pk,r.number)
    return o,t,l


def test_dashboard_requires_funded_owned_credits(monthly):
    offer, teacher, learner = monthly
    agreement = sub.start(learner, offer.pk, 2, 4, False, uuid4())
    assert not svc.dashboard_summary(learner, timezone.now())[0]["items"]
    sub.decide(agreement.pk, 1, uuid4(), True)
    result, events, total = svc.dashboard_summary(learner, timezone.now())
    assert result["synthetic"] and result["active"] == 1 and not events and not total
    assert result["items"][0]["balance"]["available"] == 4
    assert not svc.dashboard_summary(UserFactory(), timezone.now())[0]["items"]


def test_month_end_anchor_and_leap_year():
    start=datetime(2028,1,31,8,15,tzinfo=tz.utc)
    assert sub.boundary(start,1).day==29 and sub.boundary(start,2).day==31


@pytest.mark.parametrize("quantity",[4,8,12,16])
def test_cycle_activation_exactly_once(monthly,quantity):
    o,t,l=monthly
    key,confirm=uuid4(),uuid4()
    a=sub.start(l,o.pk,2,quantity,True,key)
    assert a==sub.start(l,o.pk,2,quantity,True,key)
    c=a.cycles.get()
    assert svc.balance(c.purchase)["allocated"]==0
    with pytest.raises(ValidationError):svc.confirm_local(c.purchase_id,confirm,True)
    assert race(lambda:sub.decide(a.pk,1,confirm,True),lambda:sub.decide(a.pk,1,confirm,True))==["ok","ok"]
    assert svc.balance(c.purchase)["allocated"]==quantity and c.purchase.total==quantity*12
    assert not Subscription.objects.exists()


def test_cycle_http_ownership_and_production_boundaries(monthly):
    o,t,l=monthly
    data=dict(offer=str(o.pk),version=2,quantity=8,renew=False,request=str(uuid4()))
    url=ROOT+"subscriptions/"
    assert client(t).post(url,data,format="json").status_code==403
    assert client(l).post(url,data,format="json").status_code==200
    a=LearningAgreement.objects.get()
    other=UserFactory(role="student")
    assert client(other).get(url).json()["data"]["subscriptions"]==[]
    terms=dict(version=2,quantity=8,previous=a.instructions.get().pk,renew=True,request=str(uuid4()))
    path=url+str(a.pk)+"/preference/"
    assert client(other).post(path,terms,format="json").status_code==404
    assert client(t).post(path,terms,format="json").status_code==403
    assert client(l).post(url+str(a.pk)+"/confirm/",{}).status_code==404
    assert client(other).get(ROOT+f"purchases/{a.cycles.get().purchase_id}/").status_code==404
    assert client(t).get(ROOT+"teaching/").json()["data"]["subscriptions"]==[]
    sub.decide(a.pk,1,uuid4(),True)
    updated=client(l).post(path,terms,format="json")
    assert updated.status_code==200 and updated.json()["data"]["renew"] is True
    assert client(l).post(path,terms,format="json").status_code==200
    assert a.instructions.count()==2
    assert client(l).post(path,{**terms,"request":str(uuid4())},format="json").status_code==400
    scoped=client(t).get(ROOT+"teaching/").json()["data"]["subscriptions"][0]
    assert "total" not in scoped and "renew" not in scoped and "history" not in scoped
    with override_settings(DEPLOY_ENVIRONMENT="production"),pytest.raises(Http404):
        sub.decide(a.pk,1,uuid4(),True)


def test_concurrent_renewal_and_restricted_credit_lots(monthly):
    o,t,l=monthly
    a=sub.start(l,o.pk,2,4,True,uuid4())
    first=sub.decide(a.pk,1,uuid4(),True)
    k=uuid4()
    with pytest.raises(ValidationError):sub.decide(a.pk,2,k,True)
    with patch("django.utils.timezone.now",return_value=first.ends):
        assert race(lambda:sub.decide(a.pk,2,k,True),lambda:sub.decide(a.pk,2,k,True))==["ok","ok"]
        assert svc.history(first.purchase)["balance"]["restricted"]==4
        assert not sched.choices(first.purchase,timezone.now())
        assert svc.history(a.cycles.get(number=2).purchase)["balance"]["available"]==4
    assert a.cycles.count()==2 and Movement.objects.filter(kind="allocation").count()==2
    with pytest.raises(IntegrityError),transaction.atomic():a.cycles.update(number=4)


def test_replayed_start_and_atomic_renewal_failure(monthly):
    o,t,l=monthly
    key=uuid4()
    def start():sub.start(l,o.pk,2,4,True,key)
    assert race(start,start)==["ok","ok"]
    a=LearningAgreement.objects.get()
    assert a.cycles.count()==a.instructions.count()==1
    with pytest.raises(ValidationError):sub.start(l,o.pk,2,8,True,key)
    first=sub.decide(a.pk,1,uuid4(),True)
    with patch("django.utils.timezone.now",return_value=first.ends):
        with patch.object(Movement.objects,"create",side_effect=RuntimeError("interrupted allocation")),pytest.raises(RuntimeError):
            sub.decide(a.pk,2,uuid4(),True)
    assert a.cycles.count()==1 and Movement.objects.filter(kind="allocation").count()==1


def test_withdrawal_price_consent_and_failed_renewal(monthly):
    o,t,l=monthly
    a=sub.start(l,o.pk,2,4,True,uuid4())
    first=sub.decide(a.pk,1,uuid4(),True)
    rev=first.instruction.version
    new=svc.configure(t,o.pk,{**CONFIG,"unit":Decimal("20"),"previous":2,"monthly":[8]})
    svc.publish(rev.publication.reviewer,o.pk,new.number)
    with patch("django.utils.timezone.now",return_value=first.ends):
        with pytest.raises(ValidationError):sub.decide(a.pk,2,uuid4(),True)
        sub.preference(l,a.pk,3,8,True,uuid4(),first.instruction_id)
        o.opted_in=False;o.save(update_fields=["opted_in"])
        with pytest.raises((ValidationError,Http404)):sub.decide(a.pk,2,uuid4(),True)
        o.opted_in=True;o.save(update_fields=["opted_in"])
        failed=sub.decide(a.pk,2,uuid4(),False)
        assert failed.purchase.total==160 and not failed.purchase.movements.exists()
    assert first.purchase.total==48 and svc.balance(first.purchase)["allocated"]==4
    with pytest.raises(IntegrityError),transaction.atomic():PlanInstruction.objects.update(quantity=12)


def test_offer_language_reassignment_never_transfers_subscription(monthly):
    from apps.geo.models import Language
    o,t,l=monthly
    a=sub.start(l,o.pk,2,4,True,uuid4())
    c=sub.decide(a.pk,1,uuid4(),True)
    original=sub.describe(a)["language"]
    fr,_=Language.objects.get_or_create(code="fr",defaults={"name_en":"French"})
    o.language=fr;o.save(update_fields=["language"])
    a.refresh_from_db()
    assert sub.describe(a)["language"]==original and not sub.describe(a)["renewal_available"]
    r=Revision.objects.create(offer=o,actor=t,number=3,offer_version=o.revision,language="fr",currency="USD",
        unit=12,minutes=45,quantities=[4],monthly=[4],teacher_name="Fixture",validity_days=90)
    # Even an independently approved new-language plan cannot change the original mandate.
    with patch.object(sub,"approved",return_value=r),pytest.raises(ValidationError):
        sub.preference(l,a.pk,3,4,True,uuid4(),c.instruction_id)
    with pytest.raises(IntegrityError),transaction.atomic():
        PlanInstruction.objects.create(agreement=a,version=r,quantity=4,renew=True,request=uuid4())
    assert a.instructions.count()==1


def test_one_subscription_credit_consumed_only_on_evidenced_delivery(monthly):
    from .test_scheduling import check_evidenced_delivery
    o,t,l=monthly
    write(o,weekly={i:[(540,720)] for i in range(7)})
    a=sub.start(l,o.pk,2,4,False,uuid4())
    c=sub.decide(a.pk,1,uuid4(),True)
    starts=[s for s,e in sched.choices(c.purchase,timezone.now()) if s>timezone.now()+timedelta(days=3)]
    check_evidenced_delivery((o,t,l,c.purchase,starts))


def test_cycle_scheduling_changes_and_stop_future_only(monthly):
    o,t,l=monthly
    write(o,weekly={i:[(540,720)] for i in range(7)})
    a=sub.start(l,o.pk,2,4,True,uuid4())
    c=sub.decide(a.pk,1,uuid4(),True)
    slots=[v for v,e in sched.choices(c.purchase,timezone.now()) if v>timezone.now()+timedelta(days=3)]
    m=sched.reserve(l,c.purchase_id,slots[0],uuid4())
    with pytest.raises(IntegrityError),transaction.atomic():trial(o,l,slots[0])
    prop=sched.change(t,m.schedule_id,"propose",uuid4(),start=slots[3])
    sched.change(l,m.schedule_id,"accept",uuid4(),proposal=prop.pk)
    sub.preference(l,a.pk,2,4,False,uuid4(),c.instruction_id)
    assert svc.balance(c.purchase)["reserved"]==1
    with patch("django.utils.timezone.now",return_value=c.ends),pytest.raises(ValidationError):
        sub.decide(a.pk,2,uuid4(),True)
    k=uuid4()
    for _ in range(2):sched.change(l,m.schedule_id,"cancel",k)
    assert svc.balance(c.purchase)["available"]==4 and a.cycles.count()==1
    from apps.geo.models import Language
    fr,_=Language.objects.get_or_create(code="fr",defaults={"name_en":"French"})
    o.language=fr;o.save(update_fields=["language"])
    assert not sched.choices(a.cycles.get().purchase,timezone.now())
