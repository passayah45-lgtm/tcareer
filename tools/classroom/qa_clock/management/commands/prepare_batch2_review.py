"""Opt-in, create-only local acceptance fixtures; never installed by production."""
from datetime import datetime,timedelta,timezone as utc

from uuid import uuid5,NAMESPACE_URL
from django.conf import settings
from django.core.management.base import BaseCommand,CommandError
from django.db import transaction
from django.utils import timezone
from apps.users.models import User
from apps.geo.models import Currency
from apps.profiles.models import InstructorProfile,LanguageTeachingOffer
from apps.profiles.booking_models import TrialBooking

from apps.profiles.lesson_insights import finalize
from qa_clock.models import ReviewClock

def key(label):
    return uuid5(NAMESPACE_URL,"tcareer:qa:batch2:"+label)

class Command(BaseCommand):
    @transaction.atomic
    def handle(self,*args,**options):
        if not(settings.SETTINGS_MODULE=="classroom_settings" and settings.CLASSROOM_REVIEW_CLOCK
               and settings.DATABASES["default"]["NAME"]=="tcareer_classroom_dev"
               and settings.DATABASES["default"]["HOST"]=="127.0.0.1"):
            raise CommandError("This command requires the isolated local review database.")
        teacher=User.objects.get(email="instructor-qa-canvasowner@classroom.example.test",role="instructor")
        learner=User.objects.get(email="student-qa-canvasowner@classroom.example.test",role="student")
        free=LanguageTeachingOffer.objects.get(instructor__user=teacher,language_id="en",price=0)
        reviewer=User.objects.get(email="fixture-review@classroom.example.test")
        for currency,price in [("GNF",108000),("USD",12)]:
            cur,_=Currency.objects.get_or_create(code=currency,defaults={"name":"Guinean franc" if currency=="GNF" else "US dollar","decimal_places":0 if currency=="GNF" else 2})
            email="batch2-display-"+currency.lower()+"@classroom.example.test"
            user,created=User.objects.get_or_create(email=email,defaults={"role":"instructor","full_name":"Display Demo "+currency})
            if created:
                user.set_unusable_password();user.save(update_fields=["password"])
            elif user.has_usable_password() or user.role!="instructor":
                raise CommandError("Refusing to reuse a non-fixture identity.")
            profile,_=InstructorProfile.objects.get_or_create(user=user,defaults={"verification_status":"verified"})
            offer,_=LanguageTeachingOffer.objects.get_or_create(pk=key(currency),defaults=dict(
                instructor=profile,language_id="en",currency=cur,price=price,state="published",opted_in=True,
                reviewed_at=timezone.now(),reviewer=reviewer,display_name="Batch 2 Demo "+currency,
                timezone="UTC",experience_years=0,biography="Local currency display fixture.",trial_minutes=30,levels=["B1"],specializations=["general"]))
            if offer.instructor_id!=profile.pk or offer.price!=price or offer.currency_id!=currency:
                raise CommandError("An existing fixture differs; no records changed.")
            self.stdout.write(f"{currency} offer: {offer.pk}")
        for i,kind in enumerate(("available","used")):
            start=datetime(2026,11,1,10+i,tzinfo=utc.utc);end=start+timedelta(minutes=30)
            b,created=TrialBooking.objects.get_or_create(pk=key(kind),defaults=dict(learner=learner,instructor=free.instructor,
                offer=free,teacher_name=free.display_name,start=start,end=end,minutes=30,price=0,currency=free.currency_id,
                teacher_timezone="UTC",learner_timezone="UTC",offer_revision=free.revision,status="completed"))
            if (b.learner_id,b.instructor_id,b.offer_id)!=(learner.pk,free.instructor_id,free.pk):
                raise CommandError("Unexpected existing lesson; no records changed.")
            if created:
                ReviewClock.objects.create(booking=b,started_at=start,wait_until=end)
                finding=finalize(b.pk)
                if not finding:raise CommandError("The sample lesson is not closed.")
                if kind=="used":
                    b.attendance_reviews.create(teacher=teacher,local_qa=True,client_id=key("decision"),is_correction=True,
                        outcome="technical" if finding.outcome!="technical" else "early_finish",
                        explanation="Local demonstration of a reviewed interruption.")
            self.stdout.write(f"{kind} correction sample: {b.pk}")

