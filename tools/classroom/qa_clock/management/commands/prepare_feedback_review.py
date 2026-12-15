"""Create-only fixtures for the local quick-feedback acceptance pair. Never installed in production."""
from datetime import datetime, timedelta, timezone
from uuid import NAMESPACE_URL, uuid5
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from apps.profiles.booking_models import TrialBooking
from apps.profiles.lesson_insights import finalize
from apps.profiles.models import LanguageTeachingOffer
from apps.profiles.postlesson_models import LessonReportVersion
from apps.users.models import User
from qa_clock.models import ReviewClock


class Command(BaseCommand):
    @transaction.atomic
    def handle(self, *args, **options):
        db=settings.DATABASES["default"]
        if not (settings.SETTINGS_MODULE=="classroom_settings" and settings.CLASSROOM_REVIEW_CLOCK and
                db["NAME"]=="tcareer_classroom_dev" and db["HOST"]=="127.0.0.1"):
            raise CommandError("Only the designated local QA database is supported.")
        suffix="-qa-suitequickfeedback@classroom.example.test"
        teacher=User.objects.get(email="instructor"+suffix,role="instructor")
        learner=User.objects.get(email="student"+suffix,role="student")
        offer=LanguageTeachingOffer.objects.get(instructor__user=teacher,language_id="en",price=0)
        for i,label in enumerate(("empty","published")):
            key=uuid5(NAMESPACE_URL,"tcareer:qa:quick-feedback:"+label)
            start=datetime(2026,11,1,12+i,tzinfo=timezone.utc)
            lesson,new=TrialBooking.objects.get_or_create(pk=key,defaults=dict(offer=offer,instructor=offer.instructor,
                learner=learner,teacher_name=offer.display_name,start=start,end=start+timedelta(minutes=30),
                minutes=30,price=0,currency=offer.currency_id,teacher_timezone="UTC",learner_timezone="Asia/Kolkata",
                status="completed",offer_revision=offer.revision))
            if (lesson.learner_id,lesson.instructor_id,lesson.offer_id)!=(learner.pk,offer.instructor_id,offer.pk):
                raise CommandError("Refusing to change another lesson.")
            if new:
                ReviewClock.objects.create(booking=lesson,started_at=start,wait_until=lesson.end)
                if not finalize(lesson.pk):
                    raise CommandError("The local fixture has not ended.")
                if label=="published":
                    LessonReportVersion.objects.create(booking=lesson,author=teacher,sequence=1,request_id=key,
                        published=True,content={"topic":"Demo: asking for directions",
                            "skills":[{"skill":"speaking","assessment":"Developing"}],
                            "words":[{"word":"intersection","definition":"Where roads meet.","example":"Turn at the intersection."}],
                            "practice":"Demo task: practise asking for directions to the station."})
            self.stdout.write(f"{label}: {lesson.pk}")
