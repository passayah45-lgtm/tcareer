from importlib import import_module
from unittest.mock import patch
from uuid import uuid4
from datetime import timedelta
from django.db import connection, IntegrityError, transaction
from django.http import Http404
from rest_framework.exceptions import ValidationError
import pytest
from apps.users.tests.factories import UserFactory
from apps.profiles.test_trial_booking import client
from apps.profiles.test_teaching_calendar import calendar_offer_fixture
from . import subscriptions as sub,services as svc
from .models import LearningAgreement,Movement,Purchase,CheckoutAbandonment,Confirmation
from .test_packages import shop,ROOT,CONFIG
from .test_subscriptions import monthly
from .test_scheduling import race

pytestmark=pytest.mark.django_db(transaction=True)


def test_recover_same_pending_terms_and_abandon_once(monthly):
    o,t,l=monthly
    keys=[uuid4(),uuid4()]
    def checkout(k):return sub.start(l,o.pk,2,16,False,k)
    assert race(lambda:checkout(keys[0]),lambda:checkout(keys[1]))==["ok","ok"]
    a=LearningAgreement.objects.get()
    assert Purchase.objects.count()==1 and not Movement.objects.exists()
    with pytest.raises(ValidationError):sub.preference(l,a.pk,2,8,True,uuid4(),a.instructions.get().pk)
    route=ROOT+f"subscriptions/{a.pk}/abandon/"
    assert client(t).post(route,{},format="json").status_code==403
    assert client(UserFactory(role="student")).post(route,{},format="json").status_code==404
    for _ in range(2):assert client(l).post(route,{},format="json").json()["data"]["status"]=="Abandoned"
    assert CheckoutAbandonment.objects.count()==1 and all(checkout(k)==a for k in keys)
    with pytest.raises(ValidationError):sub.decide(a.pk,1,uuid4(),True)
    b=checkout(uuid4())
    assert a!=b and not Movement.objects.exists()


def test_abandonment_races_confirmation(monthly):
    o,t,l=monthly
    a=sub.start(l,o.pk,2,4,False,uuid4())
    assert race(lambda:sub.abandon(l,a.pk),lambda:sub.decide(a.pk,1,uuid4(),True))==["ok","rejected"]
    assert CheckoutAbandonment.objects.count()+Confirmation.objects.count()==1
    assert Movement.objects.count()==Confirmation.objects.count()


def test_initial_confirmation_race_and_price_revision(monthly):
    o,t,l=monthly
    a=sub.start(l,o.pk,2,4,False,uuid4())
    b=sub.start(l,o.pk,2,8,False,uuid4())
    assert race(lambda:sub.decide(a.pk,1,uuid4(),True),lambda:sub.decide(b.pk,1,uuid4(),True))==["ok","rejected"]
    assert Confirmation.objects.count()==Movement.objects.count()==1
    r=svc.configure(t,o.pk,{**CONFIG,"previous":2,"monthly":[4,8]})
    svc.publish(a.instructions.get().version.publication.reviewer,o.pk,r.number)
    with pytest.raises(ValidationError,match="funded subscription"):sub.start(l,o.pk,3,8,True,uuid4())
    # One-time purchases remain independent of funded monthly periods.
    p=svc.quote(l,o.pk,3,4,uuid4())
    svc.confirm_local(p.pk,uuid4(),True)
    assert svc.balance(p)["available"]==4


def test_initial_confirm_competes_with_exact_boundary_renewal(monthly):
    o,t,l=monthly
    a=sub.start(l,o.pk,2,4,True,uuid4())
    first=sub.decide(a.pk,1,uuid4(),True)
    with patch("django.utils.timezone.now",return_value=first.ends):
        b=sub.start(l,o.pk,2,12,False,uuid4())
        assert b.created==first.ends
        assert race(lambda:sub.decide(a.pk,2,uuid4(),True),lambda:sub.decide(b.pk,1,uuid4(),True))==["ok","rejected"]
    assert Confirmation.objects.count()==Movement.objects.count()==2


def test_forward_guard_on_grandfathered_periods_and_independent_scopes(monthly):
    """Install the actual forward migration over a transaction-local synthetic historical schema."""
    sql=import_module("package_demo.migrations.0015_funded_periods").INSTALL
    o,t,l=monthly
    from psycopg2.sql import SQL,Identifier
    assert connection.settings_dict["NAME"].startswith("test_l10_")
    schema=Identifier("legacy_checkout_"+uuid4().hex)
    scope=SQL("SET LOCAL search_path={}").format(schema)
    with transaction.atomic(),connection.cursor() as c:
        c.execute(SQL("CREATE SCHEMA {}").format(schema))
        c.execute(scope)
        c.execute("CREATE TABLE package_demo_revision(id int,actor_id uuid,offer_id uuid,language varchar)")
        c.execute("CREATE TABLE package_demo_purchase(id int,learner_id uuid,version_id int)")
        c.execute("CREATE TABLE package_demo_lessoncycle(id int,agreement_id int,purchase_id int,begins timestamptz,ends timestamptz)")
        c.execute("CREATE TABLE package_demo_confirmation(purchase_id int,accepted boolean)")
        c.execute("INSERT INTO package_demo_revision VALUES(1,%s,%s,'en'),(2,%s,%s,'en'),(3,%s,%s,'en'),(4,%s,%s,'fr')",
            [t.pk,o.pk,t.pk,o.pk,uuid4(),uuid4(),t.pk,uuid4()])
        c.execute("INSERT INTO package_demo_purchase SELECT n,%s,CASE WHEN n=4 THEN 3 WHEN n=5 THEN 4 WHEN n=3 THEN 2 ELSE 1 END FROM generate_series(1,7) n",[l.pk])
        c.execute("""INSERT INTO package_demo_lessoncycle SELECT n,n,n,
            CASE WHEN n>=6 THEN '2030-02-01' ELSE '2030-01-01' END::timestamptz,
            CASE WHEN n>=6 THEN '2030-03-01' ELSE '2030-02-01' END::timestamptz FROM generate_series(1,7) n""")
        c.execute("INSERT INTO package_demo_confirmation VALUES(1,true),(2,true)")
        c.execute(sql)
        c.execute("SELECT * FROM l10_historical_overlap_review")
        assert c.fetchall()==[(1,2)]
        with pytest.raises(IntegrityError),transaction.atomic():
            c.execute("INSERT INTO package_demo_confirmation VALUES(3,true)")
        c.execute("INSERT INTO package_demo_confirmation VALUES(4,true),(5,true)")
        c.execute("UPDATE package_demo_lessoncycle SET agreement_id=id-5 WHERE id>=6")
    def renew(n):
        try:
            with transaction.atomic(),connection.cursor() as worker:
                worker.execute(scope)
                worker.execute("INSERT INTO package_demo_confirmation VALUES(%s,true)",[n])
        except IntegrityError as exc:
            assert exc.__cause__.diag.constraint_name=="l10_one_funded_period"
            raise ValidationError("Overlapping legacy renewal") from exc
    assert race(lambda:renew(6),lambda:renew(7))==["ok","rejected"]
    with transaction.atomic(),connection.cursor() as c:
        c.execute(scope)
        c.execute("SELECT purchase_id FROM package_demo_confirmation ORDER BY purchase_id")
        ids=[r[0] for r in c.fetchall()]
        assert ids[:4]==[1,2,4,5] and ids[4:] in ([6],[7])
        c.execute("SELECT * FROM l10_historical_overlap_review")
        assert c.fetchall()==[(1,2)]
