"""Explicit local-only owner review scenarios. Never imported by a production entry point."""
from datetime import timedelta
import json
import re

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from apps.profiles import qa_timing
from apps.profiles.booking_models import TrialBooking,scheduled
from apps.profiles.models import LanguageTeachingOffer
from apps.users.models import User

CASES=("teacher-accept","learner-accept","decline","expire","conflict","closure")


@transaction.atomic
def create(private,pair,*chosen):
    cls=qa_timing.model()
    if not cls or not settings.CLASSROOM_REVIEW_CLOCK or not re.fullmatch(r"qa-[a-z0-9]{1,24}",pair):
        raise ValueError("Only local classroom review accounts are supported.")
    users=[]
    for role in ("student","instructor"):
        credentials=json.loads((private/f"{role}-{pair}.json").read_text())
        email=f"{role}-{pair}@classroom.example.test"
        user=User.objects.select_for_update().get(email=email,role=role,is_active=True)
        if email!=credentials["email"] or not user.check_password(credentials["password"]):
            raise ValueError("Local review account mismatch.")
        users.append(user)
    learner,teacher=users
    offer=LanguageTeachingOffer.objects.get(instructor__user=teacher,language__code="en",price=0,trial_minutes=30)
    if pair.startswith("qa-suite"):
        # Independent, freshly allocated browser-test identities only, never owner accounts.
        from apps.profiles.models import LearnerLanguageProfile, TeachingCalendar
        TeachingCalendar.objects.get_or_create(instructor=offer.instructor,defaults={"timezone":"Africa/Conakry"})
        LearnerLanguageProfile.objects.get_or_create(user=learner,language=offer.language,
            defaults={"timezone":"Asia/Kolkata","target_level":"B2","goal":"work"})
    wait=timezone.now()+timedelta(days=2)
    latest=scheduled().filter(Q(learner=learner)|Q(instructor=offer.instructor),status="confirmed").order_by("-finishes").first()
    start=max(wait+timedelta(days=1),latest.finishes if latest else wait)+timedelta(minutes=1)
    for case in chosen or CASES:
        if case not in (*CASES,"reminders"):raise ValueError("Unknown local scenario")
        b=TrialBooking.objects.create(learner=learner,instructor=offer.instructor,offer=offer,
            teacher_name=offer.display_name,price=0,currency=offer.currency_id,offer_revision=offer.revision,
            teacher_timezone=offer.timezone,learner_timezone="UTC",minutes=30,start=start,end=start+qa_timing.DURATION)
        cls.objects.create(booking=b,wait_until=wait,extension_case=case)
        print(case,"lesson:",b.pk)
        start=b.end+timedelta(minutes=1)


def adjacent_demo(bid,now):
    b=TrialBooking.objects.get(pk=bid)
    start=now+timedelta(minutes=6)
    try:
        with transaction.atomic():
            TrialBooking.objects.create(instructor=b.instructor,learner=b.learner,offer=b.offer,teacher_name=b.teacher_name,
                start=start,end=start+timedelta(minutes=5),minutes=5,price=0,currency=b.currency,
                offer_revision=b.offer_revision,teacher_timezone=b.teacher_timezone,learner_timezone=b.learner_timezone)
    except IntegrityError as exc:
        if getattr(getattr(exc.__cause__,"diag",None),"constraint_name",None) not in {
                "trial_instructor_confirmed_disjoint","trial_learner_confirmed_disjoint","trial_instructor_extended_disjoint","trial_learner_extended_disjoint"}:
            raise
