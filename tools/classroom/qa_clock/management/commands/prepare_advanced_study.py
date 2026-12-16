"""Create-only local educational examples; never installed with the production applications."""
from datetime import UTC, datetime, timedelta
import os
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from apps.profiles import qa_timing
from apps.profiles.booking_models import TrialBooking
from apps.profiles.education_models import PracticeAttempt,StudySequence,StudyWord
from apps.profiles.english_study import resources
from apps.profiles.models import LanguageTeachingOffer
from apps.profiles.postlesson_models import LessonReportVersion
from apps.users.models import User
from classroom_demo import prepare
from qa_clock.models import ReviewClock


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("pair",choices=["qa-suiteadvanced","qa-suiteadvancedtest","qa-suiteadvancedempty","qa-suiteadvancedfinal"])

    @transaction.atomic
    def handle(self,pair,**options):
        if not qa_timing.model() or not settings.CLASSROOM_REVIEW_CLOCK or settings.DATABASES["default"]["NAME"]!="tcareer_classroom_dev":
            raise CommandError("Use the guarded local educational preview database.")
        private=Path(os.environ["LOCALAPPDATA"])/"TCareer-Classroom-Private"
        prepare(private,pair,identities_only=True)
        if pair.endswith("empty"):
            return
        learner=User.objects.get(email=f"student-{pair}@classroom.example.test",role="student")
        teacher=User.objects.get(email=f"instructor-{pair}@classroom.example.test",role="instructor")
        offer=LanguageTeachingOffer.objects.get(instructor__user=teacher,language_id="en",price=0)
        start=datetime(2026,11,2,10,tzinfo=UTC)
        booking,new=TrialBooking.objects.get_or_create(pk=uuid5(NAMESPACE_URL,"batch4-lesson:"+pair),defaults={
            "learner":learner,"instructor":offer.instructor,"offer":offer,"offer_revision":offer.revision,"price":0,
            "currency":offer.currency_id,"teacher_name":offer.display_name,"status":"completed","minutes":30,"start":start,
            "end":start+timedelta(minutes=30),"teacher_timezone":"UTC","learner_timezone":"Asia/Kolkata"})
        if (booking.learner_id,booking.instructor_id)!=(learner.pk,offer.instructor_id):
            raise CommandError("Unexpected fixture ownership.")
        if not new:
            return
        ReviewClock.objects.create(booking=booking,started_at=start,wait_until=booking.end)
        LessonReportVersion.objects.create(booking=booking,author=teacher,sequence=1,request_id=uuid5(NAMESPACE_URL,"batch4-report:"+pair),
            published=True,content={"topic":"Demo: introductions","skills":[{"skill":"grammar","assessment":"Developing"}],
                "words":[{"word":"introduce","definition":"Tell someone who a person is.","example":"Let me introduce my colleague."}],
                "corrections":[{"original":"I is here.","corrected":"I am here.","explanation":"Use am with I.",
                    "topic":"Use be to introduce yourself.","practice":"Introduce yourself in one sentence."}]})
        seq,_=StudySequence.objects.get_or_create(learner=learner,local_qa=True,defaults={"priorities":["grammar","writing"]})
        StudyWord.objects.create(sequence=seq,source_key="local-demo:revise",source_label="Local demonstration",
            content={"word":"revise","definition":"Return to something and make changes.","example":"I revise my draft."},
            due=timezone.localdate())
        r=resources().filter(academic_release__isnull=False,category="writing",course=None).order_by("title").first()
        if r:
            PracticeAttempt.objects.create(learner=learner,resource=r,answers=["Demo draft: Longer opening hours may have helped."])
        self.stdout.write("Created local sample feedback, due vocabulary and available writing draft.")
