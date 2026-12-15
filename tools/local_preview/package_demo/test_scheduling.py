from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier,Event
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth.models import Permission
from django.db import IntegrityError,close_old_connections,connections,transaction
from django.http import Http404
from django.test import override_settings
from django.utils import timezone
import pytest
from rest_framework.exceptions import PermissionDenied,ValidationError
from apps.profiles.booking_models import TrialBooking
from apps.profiles.classroom_models import AttendanceConfirmation,Classroom,ClassroomEvent,ClassroomLease,LessonExtension
from apps.profiles.shared_schedule import COLLISIONS,LessonSchedule
from apps.profiles.test_teaching_calendar import calendar_offer_fixture,write  # noqa: F401
from apps.users.tests.factories import UserFactory
from .test_packages import shop  # noqa: F401
from . import scheduling as sched,services as svc
from .delivery import deliver,observed
from .models import Change,Delivery,Movement

pytestmark=pytest.mark.django_db(transaction=True)


@pytest.fixture
def ready(shop):
    o,t,l=shop
    write(o,weekly={i:[(540,720)] for i in range(7)})
    p=svc.quote(l,o.pk,1,1,uuid4())
    svc.confirm_local(p.pk,uuid4(),True)
    starts=[s for s,e in sched.choices(p,timezone.now()) if s>timezone.now()+timedelta(days=3)][:4]
    assert len(starts)==4
    return o,t,l,p,starts


def trial(o,l,start):
    return TrialBooking.objects.create(learner=l,instructor=o.instructor,offer=o,teacher_name=o.display_name,
        start=start,end=start+timedelta(minutes=30),teacher_timezone="UTC",learner_timezone="UTC",
        currency="USD",price=0,offer_revision=o.revision,minutes=30)


def race(first,second):
    gate=Barrier(2)
    def worker(f):
        close_old_connections()
        try:
            gate.wait(10)
            with transaction.atomic():f()
            return "ok"
        except IntegrityError as exc:
            if getattr(exc.__cause__.diag,"constraint_name",None) not in COLLISIONS:
                raise
            return "rejected"
        except ValidationError:
            return "rejected"
        finally:
            connections.close_all()
    with ThreadPoolExecutor(2) as pool:
        a,b=pool.submit(worker,first),pool.submit(worker,second)
        return sorted([a.result(30),b.result(30)])


def test_atomic_actions_credit_and_history(ready):
    o,t,l,p,starts=ready
    k=uuid4()
    with pytest.raises(Http404):
        sched.reserve(UserFactory(role="student"),p.pk,starts[0],uuid4())
    with pytest.raises(PermissionDenied):
        sched.reserve(t,p.pk,starts[0],uuid4())
    with patch.object(Change.objects,"create",side_effect=RuntimeError("fixture rollback")),pytest.raises(RuntimeError):
        sched.reserve(l,p.pk,starts[0],k)
    assert svc.balance(p)["available"]==1 and not LessonSchedule.objects.exists()
    m=sched.reserve(l,p.pk,starts[0],k)
    assert sched.reserve(l,p.pk,starts[0],k)==m
    s=m.schedule
    pr=sched.change(t,s.pk,"propose",uuid4(),start=starts[1])
    with pytest.raises(ValidationError):
        sched.change(t,s.pk,"accept",uuid4(),proposal=pr.pk)
    sched.change(l,s.pk,"decline",uuid4(),proposal=pr.pk)
    s.refresh_from_db()
    assert s.begins==starts[0]
    pr=sched.change(t,s.pk,"propose",uuid4(),start=starts[1])
    blocker=trial(o,UserFactory(role="student"),starts[1])
    with pytest.raises(ValidationError):
        sched.change(l,s.pk,"accept",uuid4(),proposal=pr.pk)
    s.refresh_from_db()
    assert s.begins==starts[0] and svc.balance(p)["reserved"]==1
    blocker.status="cancelled";blocker.save(update_fields=["status"])
    sched.change(l,s.pk,"accept",uuid4(),proposal=pr.pk)
    s.refresh_from_db()
    assert s.begins==starts[1] and svc.balance(p)["reserved"]==1
    key=uuid4()
    for _ in range(2):sched.change(l,s.pk,"cancel",key)
    assert svc.balance(p)==dict(allocated=1,reserved=0,consumed=0,available=1)


def test_teacher_history_distinguishes_same_time_and_scopes_counts(ready):
    from apps.profiles.test_trial_booking import client
    from .test_packages import ROOT
    o,t,l,p,starts=ready
    ids=set()
    for _ in range(2):
        m=sched.reserve(l,p.pk,starts[0],uuid4())
        ids.add(str(m.schedule_id))
        sched.change(l,m.schedule_id,"cancel",uuid4())
    query={"status":"cancelled","search":l.full_name,"sort":"earliest"}
    result=client(t).get(ROOT+"lessons/",query).json()["data"]
    assert result["count"]==2 and {x["id"] for x in result["lessons"]}==ids
    assert all([v["kind"] for v in x["changes"]]==["confirmed","cancel"] for x in result["lessons"])
    assert client(t).get(ROOT+"lessons/",{**query,"page":2}).json()["data"]["lessons"]==[]
    assert client(t).get(ROOT+"teaching/").json()["data"]["counts"]["upcoming"]==0
    assert client(UserFactory(role="instructor")).get(ROOT+"lessons/",query).json()["data"]["count"]==0
    assert client(l).get(ROOT+"lessons/",query).status_code==403


def test_race_last_credit_different_slots(ready):
    o,t,l,p,starts=ready
    assert race(lambda:sched.reserve(l,p.pk,starts[0],uuid4()),lambda:sched.reserve(l,p.pk,starts[1],uuid4()))==["ok","rejected"]
    assert svc.balance(p)["reserved"]==1 and LessonSchedule.objects.count()==1


def test_package_http_capabilities_and_timezone(ready):
    from apps.profiles.test_trial_booking import client
    from apps.profiles.models import LearnerLanguageProfile
    from django.urls import Resolver404,resolve
    from .test_packages import ROOT
    o,t,l,p,starts=ready
    LearnerLanguageProfile.objects.update_or_create(user=l,language=o.language,defaults={"timezone":"Asia/Kolkata"})
    m=sched.reserve(l,p.pk,starts[0],uuid4())
    changes=ROOT+f"lessons/{m.schedule_id}/changes/"
    assert client(l).get(changes).data["zone"]=="Asia/Kolkata"
    assert client(t).get(changes).status_code==200
    assert client(UserFactory(role="student")).get(changes).status_code==404
    assert client(UserFactory(role="instructor")).get(changes).status_code==404
    assert client(t).get(ROOT+"purchases/").status_code==403
    assert client(l).get(ROOT+"teaching/").status_code==403
    assert client(l).get(ROOT+"lessons/").status_code==403
    assert client(t).get(ROOT+"lessons/").data["count"]==1
    for path in [changes,ROOT+"teaching/",ROOT+"offers/",ROOT+"purchases/",ROOT+"lessons/"]:
        with pytest.raises(Resolver404):resolve(path,urlconf="config.urls")


def test_late_teacher_cancellation_needs_explicit_urgency(ready):
    _,t,l,p,starts=ready
    s=sched.reserve(l,p.pk,starts[0],uuid4()).schedule
    with patch("django.utils.timezone.now",return_value=s.begins-timedelta(minutes=1)):
        with pytest.raises(ValidationError):sched.change(t,s.pk,"cancel",uuid4(),reason="Urgent")
        with pytest.raises(PermissionDenied):sched.change(l,s.pk,"cancel",uuid4(),urgent=True)
        assert sched.change(t,s.pk,"cancel",uuid4(),reason="Urgent",urgent=True).urgent
    assert svc.balance(p)["reserved"]==1 and not p.movements.filter(kind="consume").exists()


@pytest.mark.parametrize("pair",["trial_trial","trial_regular","regular_regular"])
def test_teacher_overlap_across_learners(ready,pair):
    o,t,l,p,starts=ready
    other=UserFactory(role="student")
    another=svc.quote(other,o.pk,1,1,uuid4())
    svc.confirm_local(another.pk,uuid4(),True)
    a,b=pair.split("_")
    def make(kind,learner,purchase):
        return trial(o,learner,starts[0]) if kind=="trial" else sched.reserve(learner,purchase.pk,starts[0],uuid4())
    assert race(lambda:make(a,l,p),lambda:make(b,other,another))==["ok","rejected"]
    assert LessonSchedule.objects.filter(status="confirmed").count()==1


def test_learner_overlap_and_extension_protection(ready):
    o,t,l,p,starts=ready
    from apps.profiles.models import InstructorProfile
    second,_=InstructorProfile.objects.update_or_create(user=UserFactory(role="instructor"),defaults={"verification_status":"verified"})
    base=trial(o,l,starts[0]-timedelta(minutes=30))
    room=Classroom.objects.create(booking=base,start=base.start,end=base.end)
    LessonExtension.objects.create(room=room,requester=t,responder=l,decided_at=timezone.now(),
        minutes=15,reason="activities",original_end=base.end,proposed_end=base.end+timedelta(minutes=15),status="accepted")
    base.extra_from=starts[0]
    base.extra_until=starts[0]+timedelta(minutes=15)
    base.save(update_fields=["extra_from","extra_until"])
    row=LessonSchedule.objects.get(pk=base.pk)
    assert row.extra_from==base.extra_from and row.begins==base.start
    with pytest.raises(ValidationError):sched.reserve(l,p.pk,starts[0],uuid4())
    with pytest.raises(IntegrityError),transaction.atomic():
        LessonSchedule.objects.create(kind="regular_demo",learner=l,instructor=second,begins=starts[0],
            finishes=starts[0]+timedelta(minutes=45),status="confirmed")
    with pytest.raises(IntegrityError),transaction.atomic():
        LessonSchedule.objects.filter(pk=base.pk).update(status="cancelled")


def test_same_learner_two_teachers_compete(ready):
    from apps.profiles.models import InstructorProfile,LanguageTeachingOffer
    o,t,l,p,starts=ready
    inst,_=InstructorProfile.objects.get_or_create(user=UserFactory(role="instructor"))
    second=LanguageTeachingOffer.objects.create(instructor=inst,language=o.language,currency=o.currency,
        display_name="Second",experience_years=1,levels=["A2"],specializations=["general"],
        trial_minutes=30,price=0,timezone="UTC")
    inserted,at_exclusion=Event(),Event()
    original=sched.record_slot
    def raw_trial():
        trial(second,l,starts[0])
        inserted.set()
        assert at_exclusion.wait(15)
    def regular():
        assert inserted.wait(15)
        sched.reserve(l,p.pk,starts[0],uuid4())
    def before_insert(fn):
        at_exclusion.set()
        return original(fn)
    with patch.object(sched,"record_slot",side_effect=before_insert):
        assert race(raw_trial,regular)==["ok","rejected"]
    assert LessonSchedule.objects.filter(learner=l,status="confirmed").count()==1


def test_concurrent_extension_and_regular_lesson(ready):
    o,t,l,p,starts=ready
    base=trial(o,UserFactory(role="student"),starts[0]-timedelta(minutes=30))
    room=Classroom.objects.create(booking=base,start=base.start,end=base.end)
    def extend():
        LessonExtension.objects.create(room=room,requester=t,responder=base.learner,decided_at=timezone.now(),
            minutes=15,reason="activities",original_end=base.end,proposed_end=base.end+timedelta(minutes=15),status="accepted")
        TrialBooking.objects.filter(pk=base.pk).update(extra_from=base.end,extra_until=base.end+timedelta(minutes=15))
    assert race(extend,lambda:sched.reserve(l,p.pk,starts[0],uuid4()))==["ok","rejected"]
    assert LessonExtension.objects.count()+svc.balance(p)["reserved"]==1


def test_withdrawal_and_expiry_preserve_allocations(ready):
    o,t,l,p,starts=ready
    with patch("django.utils.timezone.now",return_value=p.confirmation.at+timedelta(days=90)):
        assert sched.choices(p,timezone.now())==[]
        view=svc.history(p)
        assert view["balance"]==dict(allocated=1,available=0,reserved=0,consumed=0,restricted=1)
    o.opted_in=False;o.save(update_fields=["opted_in"])
    fresh=type(p).objects.get(pk=p.pk)
    assert "retained" in svc.history(fresh)["restriction"]
    assert fresh.movements.count()==1


def test_orphan_schedule_and_unsanctioned_completion_roll_back(ready):
    o,t,l,p,starts=ready
    with pytest.raises(IntegrityError),transaction.atomic():
        LessonSchedule.objects.create(kind="regular_demo",instructor=o.instructor,learner=l,
            begins=starts[0],finishes=starts[0]+timedelta(minutes=45),status="confirmed")
    assert not LessonSchedule.objects.exists()
    s=sched.reserve(l,p.pk,starts[0],uuid4()).schedule
    with pytest.raises(IntegrityError),transaction.atomic():
        LessonSchedule.objects.filter(pk=s.pk).update(status="completed")
    s.refresh_from_db()
    assert s.status=="confirmed" and svc.balance(p)["reserved"]==1


def test_funded_terms_survive_price_change_and_wrong_language(ready):
    o,t,l,p,starts=ready
    from .test_packages import CONFIG
    svc.configure(t,o.pk,{**CONFIG,"previous":1,"minutes":60,"quantities":[12]})
    m=sched.reserve(l,p.pk,starts[0],uuid4())
    assert m.schedule.finishes-m.schedule.begins==timedelta(minutes=45)
    from apps.geo.models import Language
    fr,_=Language.objects.get_or_create(code="fr",defaults={"name_en":"French"})
    o.language=fr;o.save(update_fields=["language"])
    assert not sched.choices(type(p).objects.get(pk=p.pk),timezone.now())


def test_qa_delivery_requires_correlated_evidence_and_is_atomic(ready):
    check_evidenced_delivery(ready)


def check_evidenced_delivery(ready):
    o,t,l,p,starts=ready
    from apps.payments.models import Subscription
    Subscription.objects.create(user=l,stripe_customer_id="synthetic-local-only",
        stripe_subscription_id=str(uuid4()),current_period_end=timezone.now()+timedelta(days=14))
    pro_before=list(Subscription.objects.values())
    m=sched.reserve(l,p.pk,starts[0],uuid4());s=m.schedule
    operator=UserFactory(role="internal")
    key=uuid4()
    for user in [l,t,operator]:
        with pytest.raises(PermissionDenied):deliver(user.pk,s.pk,key,"QA confirmation")
    operator.user_permissions.add(Permission.objects.get(codename="confirm_demo_delivery"))
    at=s.finishes+timedelta(minutes=1)
    with patch("django.utils.timezone.now",return_value=at):
        with pytest.raises(ValidationError):deliver(operator.pk,s.pk,key,"QA confirmation")
        room=Classroom.objects.create(regular_schedule=s,start=s.begins,end=s.finishes,closed=True)
        for u in [l,t]:
            lease=ClassroomLease.objects.create(room=room,user=u,family="fixture",proof_digest="fixture",auth_until=s.finishes)
            from apps.profiles.classroom import allowed
            assert not allowed(lease,renewing=True)
            event=ClassroomEvent.objects.create(room=room,lease=lease,kind="joined",verified_through=s.finishes)
            ClassroomEvent.objects.filter(pk=event.pk).update(created_at=s.begins)
            if u==l:
                with pytest.raises(ValidationError):deliver(operator.pk,s.pk,key,"QA confirmation")
        with transaction.atomic():
            ClassroomEvent.objects.filter(pk=event.pk).update(verified_through=s.begins+timedelta(seconds=5))
            with pytest.raises(ValidationError):deliver(operator.pk,s.pk,key,"QA confirmation")
            transaction.set_rollback(True)
        with patch.object(Movement.objects,"create",side_effect=RuntimeError("fixture rollback")),pytest.raises(RuntimeError):
            deliver(operator.pk,s.pk,key,"QA confirmation")
        assert not Delivery.objects.exists() and svc.balance(p)["reserved"]==1
        assert race(lambda:deliver(operator.pk,s.pk,key,"QA confirmation"),lambda:deliver(operator.pk,s.pk,key,"QA confirmation"))==["ok","ok"]
        assert Delivery.objects.count()==1 and svc.balance(p)["consumed"]==1 and svc.balance(p)["available"]==p.quantity-1
        AttendanceConfirmation.objects.create(regular_schedule=s,teacher=t,client_id=uuid4(),outcome="partial",
            is_correction=True,local_qa=True,explanation="Synthetic review")
        assert observed(s) is None and svc.balance(p)["consumed"]==1
        assert list(Subscription.objects.values())==pro_before
        with override_settings(DEPLOY_ENVIRONMENT="production"),pytest.raises(Http404):
            deliver(operator.pk,s.pk,key,"QA confirmation")
