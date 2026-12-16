from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

from django.contrib.auth.models import Permission
from django.db import IntegrityError,close_old_connections,connections,transaction
from django.http import Http404
from django.test import override_settings
import pytest
from rest_framework.exceptions import PermissionDenied,ValidationError
from apps.profiles.test_teaching_calendar import calendar_offer_fixture  # noqa: F401
from apps.profiles.test_trial_booking import client
from apps.users.tests.factories import UserFactory
from apps.payments.models import Subscription
from .models import Confirmation,Movement,Purchase,Revision
from . import services as svc

pytestmark=pytest.mark.django_db(transaction=True)
ROOT="/api/v1/local-packages/"
CONFIG={"previous":0,"minutes":45,"unit":Decimal("12.00"),"quantities":[1,4,8,12]}


@pytest.fixture
def shop(offer):
    teacher=offer.instructor.user
    r=svc.configure(teacher,offer.pk,CONFIG)
    reviewer=UserFactory(role="mentor")
    reviewer.user_permissions.add(Permission.objects.get(codename="review_english_offer"))
    assert not svc.current(offer)
    svc.publish(reviewer,offer.pk,r.number)
    return offer,teacher,UserFactory(role="student")


@pytest.mark.parametrize("n",[1,4,8,12])
def test_owned_quote_and_exactly_once_confirmation(shop,n):
    o,t,l=shop
    key=uuid4()
    p=svc.quote(l,o.pk,1,n,key)
    assert svc.quote(l,o.pk,1,n,key)==p and p.total==12*n and not p.movements.exists()
    with pytest.raises(ValidationError):
        svc.quote(l,o.pk,1,4 if n==1 else 1,key)
    confirm=uuid4()
    assert svc.confirm_local(p.pk,confirm,True)==svc.confirm_local(p.pk,confirm,True)
    assert svc.balance(p)==dict(allocated=n,available=n,reserved=0,consumed=0)
    for actor,status in [(l,200),(t,403),(UserFactory(role="student"),404)]:
        assert client(actor).get(ROOT+f"purchases/{p.pk}/").status_code==status
    assert client(l).post(ROOT+f"purchases/{p.pk}/confirm/",{}).status_code==404
    assert not Subscription.objects.exists()


def test_no_allocation_on_failure_or_ineligible_confirmation(shop):
    o,t,l=shop
    p=svc.quote(l,o.pk,1,4,uuid4())
    svc.confirm_local(p.pk,uuid4(),False)
    with pytest.raises(ValidationError):
        svc.confirm_local(p.pk,uuid4(),True)
    with pytest.raises(IntegrityError),transaction.atomic():
        Movement.objects.create(purchase=p,kind="allocation",units=4)
    pending=svc.quote(l,o.pk,1,8,uuid4())
    svc.configure(t,o.pk,{**CONFIG,"previous":1,"unit":Decimal("27"),"quantities":[4]})
    with pytest.raises(ValidationError):
        svc.confirm_local(pending.pk,uuid4(),True)
    assert not Movement.objects.exists()
    assert svc.history(p)["terms"]["unit"]=="12.000"


def test_scope_withdrawal_immutable_history_and_production_denial(shop):
    import os
    from unittest.mock import patch
    o,t,l=shop
    other=UserFactory(role="instructor")
    with pytest.raises(Http404):
        svc.configure(other,o.pk,CONFIG)
    with pytest.raises(PermissionDenied):
        svc.publish(t,o.pk,1)
    p=svc.quote(l,o.pk,1,12,uuid4())
    svc.confirm_local(p.pk,uuid4(),True)
    o.state="suspended"
    o.save(update_fields=["state"])
    assert not svc.current(o) and svc.balance(p)["available"]==12
    assert "retained for review" in svc.history(p)["restriction"]
    for qs,changes in [(Revision.objects.all(),{"unit":2}),(Purchase.objects.all(),{"total":1}),
                       (Movement.objects.all(),{"units":1}),(Confirmation.objects.all(),{"accepted":False})]:
        with pytest.raises(IntegrityError),transaction.atomic():
            qs.update(**changes)
    with override_settings(DEPLOY_ENVIRONMENT="production"):
        with pytest.raises(Http404):
            svc.confirm_local(p.pk,uuid4(),True)
        assert client(l).get(ROOT+"offers/").status_code==404
    with patch.dict(os.environ,{"DEPLOY_ENVIRONMENT":"production"}),pytest.raises(Http404):
        svc.confirm_local(p.pk,uuid4(),True)


def test_concurrent_confirmation_allocates_only_one_lot(shop):
    o,t,l=shop
    p=svc.quote(l,o.pk,1,4,uuid4())
    barrier=Barrier(2)
    k=uuid4()
    def confirm():
        close_old_connections()
        try:
            barrier.wait(8)
            return svc.confirm_local(p.pk,k,True).pk
        finally:
            connections.close_all()
    with ThreadPoolExecutor(2) as pool:
        first,second=[pool.submit(confirm) for _ in range(2)]
        assert first.result(20)==second.result(20)
    assert p.movements.count()==1 and svc.balance(p)["available"]==4
