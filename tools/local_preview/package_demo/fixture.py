"""Disposable Phase B data; refuse any database containing users."""
from datetime import timedelta
import json
import secrets
from uuid import uuid4

from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.db import transaction
from django.utils import timezone
from apps.geo.models import Currency,Language
from apps.profiles.models import InstructorProfile,LanguageTeachingOffer,LearnerLanguageProfile
from apps.profiles.booking_models import TrialBooking
from apps.profiles.classroom_models import LessonFinding
from apps.users.models import User
from decimal import Decimal
from .services import configure,publish,quote,confirm_local,local_only


@transaction.atomic
def seed(home):
    local_only()
    private=home/"private"
    if not private.is_dir() or private.resolve()!=private or any(private.iterdir()) or User.objects.exists():
        raise RuntimeError("New isolated database and empty private directory required.")
    call_command("initialize_learning_languages")
    en=Language.objects.get(pk="en")
    usd,_=Currency.objects.get_or_create(code="USD",defaults={"name":"US Dollar"})
    def account(name,role):
        pw=secrets.token_urlsafe(28)
        u=User.objects.create_user(name.lower()+"@packages.example.test",pw,role=role,
            full_name=name,is_email_verified=True)
        with (private/(role+".txt")).open("x",encoding="utf-8") as out:
            out.write(u.email+"\n"+pw+"\n")
        return u
    teacher=account("Morgan","instructor")
    learner=account("Alex","student")
    reviewer=User.objects.create_user("review@packages.example.test",role="internal")
    reviewer.user_permissions.add(Permission.objects.get(codename="review_english_offer"))
    profile,_=InstructorProfile.objects.update_or_create(user=teacher,defaults={"verification_status":"verified"})
    LearnerLanguageProfile.objects.create(user=learner,language=en,is_primary=True,current_level="A2",
        target_level="B1",goal="business",timezone="UTC",schedule="Weekends",skills=["reading"])
    offer=LanguageTeachingOffer.objects.create(instructor=profile,language=en,display_name="Morgan",
        biography="Local English practice demonstration.",qualifications="Synthetic QA profile.",
        experience_years=2,levels=["A2"],specializations=["general"],trial_minutes=30,price=0,
        timezone="UTC",currency=usd,opted_in=True,state="published",reviewer=reviewer,reviewed_at=timezone.now())
    r=configure(teacher,offer.pk,dict(previous=0,unit=Decimal("14"),minutes=45,quantities=[1,4,8,12]))
    publish(reviewer,offer.pk,r.number)
    p=quote(learner,offer.pk,r.number,4,uuid4())
    confirm_local(p.pk,uuid4(),True)
    start=timezone.now()-timedelta(days=1)
    b=TrialBooking.objects.create(learner=learner,offer=offer,instructor=profile,teacher_name="Morgan",
        start=start,end=start+timedelta(minutes=30),teacher_timezone="UTC",learner_timezone="UTC",
        minutes=30,price=0,currency=usd.pk,offer_revision=offer.revision,status="completed")
    LessonFinding.objects.create(booking=b,scheduled_start=start,closed_at=b.end,policy_percent=70,
                                 original_seconds=1800,outcome="attended")
    with (home/"fixture.json").open("x",encoding="utf-8") as out:
        json.dump({"trial":str(b.pk),"offer":str(offer.pk),"purchase":str(p.pk)},out)
