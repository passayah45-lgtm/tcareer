from uuid import uuid4
import pytest
from django.db import IntegrityError, transaction
from django.test import override_settings
from apps.profiles.test_classroom import ready,logged,booked_lesson_fixture,calendar_offer_fixture
from apps.profiles.booking_models import TrialBooking
from apps.users.tests.factories import UserFactory
from qa_clock.models import DemoQuote, DemoResult

pytestmark=pytest.mark.django_db
path="/api/v1/english/local-commerce/"


@pytest.mark.parametrize("outcome",["success","failure"])
def test_simulated_checkout(ready,outcome):
    b,l,t,_=ready;o=b.offer;o.price=12;o.save(update_fields=["price"])
    req=dict(offer=str(o.pk),currency="GNF",request_id=str(uuid4()))
    c=logged(l)
    def quote():return c.post(path,req,format="json")
    assert c.post(path,{**req,"total":"0"},format="json").status_code==400
    assert logged(t).post(path,req,format="json").status_code==403
    q=quote();assert q.status_code==200,q.data
    snap=q.data["snapshot"];key=str(q.data["quote"])
    assert snap["total"]=="108000" and snap["original_currency"]=="USD"
    o.price=21;o.save(update_fields=["price"])
    assert quote().data["snapshot"]==snap and DemoQuote.objects.count()==1
    result=dict(quote=key,request_id=str(uuid4()),outcome=outcome)
    other=logged(UserFactory(role="student"))
    assert other.get(path).data["history"]==[] and other.put(path,result,format="json").status_code==404
    for _ in range(2):
        assert c.put(path,result,format="json").data["status"]==outcome
    assert c.put(path,{**result,"outcome":"failure" if outcome=="success" else "success"},format="json").status_code==409
    assert c.post(path,{**req,"currency":"USD"},format="json").status_code==409
    assert DemoResult.objects.count()==1 and TrialBooking.objects.count()==1
    assert c.get(path).data["history"][0]["snapshot"]==snap
    with pytest.raises(IntegrityError),transaction.atomic():
        DemoQuote.objects.filter(pk=key).update(snapshot={"total":"0"})
    with pytest.raises(IntegrityError),transaction.atomic():
        DemoResult.objects.filter(quote_id=key).delete()
    assert c.get(path).data["history"][0]["snapshot"]==snap and DemoResult.objects.count()==1
    with pytest.raises(ValueError),transaction.atomic():
        assert c.post(path,{**req,"request_id":str(uuid4())},format="json").status_code==200
        raise ValueError("test rollback")
    assert DemoQuote.objects.count()==1
    with override_settings(CLASSROOM_LOCAL=False):
        assert c.get(path).status_code==404 and quote().status_code==404


@pytest.mark.django_db(transaction=True)
def test_simulation_concurrent_quote_and_competing_outcomes(ready):
    from apps.profiles.test_lesson_extensions import race
    b,l,_,_=ready
    b.offer.price=12;b.offer.save(update_fields=["price"])
    req=dict(offer=str(b.offer_id),currency="USD",request_id=str(uuid4()))
    def quote():return str(logged(l).post(path,req,format="json").data["quote"])
    left,right=race(quote,quote)
    assert left==right and DemoQuote.objects.count()==1
    def finish(outcome):
        return logged(l).put(path,dict(quote=left,outcome=outcome,request_id=str(uuid4())),format="json").status_code
    assert sorted(race(lambda:finish("failure"),lambda:finish("success")))==[200,409]
    assert DemoResult.objects.count()==1 and TrialBooking.objects.count()==1

