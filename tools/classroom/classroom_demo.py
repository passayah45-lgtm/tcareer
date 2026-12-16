"""Create only labelled local fixtures; preserve previously accepted records."""
from datetime import timedelta
import json
import secrets
import re

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from apps.geo.models import Currency, Language
from apps.profiles.booking_models import TrialBooking
from apps.profiles.models import InstructorProfile, LanguageTeachingOffer
from apps.users.models import User


@transaction.atomic
def prepare(private, pair_name="", *, identities_only=False):
    assert settings.SETTINGS_MODULE == "classroom_settings" and settings.DATABASES["default"]["NAME"] == "tcareer_classroom_dev"
    if pair_name and not re.fullmatch(r"qa-[a-z0-9]{1,24}", pair_name):
        raise ValueError("Expected a disposable QA pair label")
    suffix = "-" + pair_name if pair_name else ""
    pair = []
    for role, name in [("instructor", "Teacher Demo"), ("student", "Learner Demo")]:
        email = role + suffix + "@classroom.example.test"
        path = private / (role + suffix + ".json")
        if not path.exists():
            with path.open("x") as out:
                json.dump({"email": email, "password": secrets.token_urlsafe(32)}, out)
        password = json.loads(path.read_text())["password"]
        user = User.objects.filter(email=email).first()
        if not user:
            user = User.objects.create_user(email, password=password, role=role, full_name=name)
        if user.role != role or not user.check_password(password):
            raise RuntimeError("Refusing to replace demo identity")
        pair.append(user)
    teacher, learner = pair
    instructor, _ = InstructorProfile.objects.update_or_create(user=teacher, defaults={"verification_status":"verified"})
    en, _ = Language.objects.get_or_create(code="en", defaults={"name_en":"English","is_content_language":True})
    usd, _ = Currency.objects.get_or_create(code="USD",defaults={"name":"US Dollar"})
    offer, _ = LanguageTeachingOffer.objects.get_or_create(instructor=instructor, language=en, defaults={
        "currency":usd,"timezone":"UTC","display_name":"Teacher Demo","levels":["A2"],"specializations":["general"],
        "trial_minutes":30,"price":0,"experience_years":0})
    move = pair_name.startswith("qa-move")
    if move:
        from apps.profiles.models import TeachingCalendar
        from apps.profiles.teaching_calendar import replace_rules
        if offer.state != "published":
            reviewer, _ = User.objects.get_or_create(email="fixture-review@classroom.example.test",
                defaults={"role":"platform_admin","is_active":False})
            offer.state, offer.reviewer, offer.reviewed_at, offer.opted_in = "published", reviewer, timezone.now(), True
            offer.save(update_fields=["state","reviewer","reviewed_at","opted_in"])
        if not TeachingCalendar.objects.filter(instructor=instructor).exists():
            replace_rules(actor=teacher,instructor_id=instructor.pk,expected_revision=0,zone="UTC",
                weekly={i:[(540,720)] for i in range(7)},overrides={},active=True)
    if identities_only:
        return
    now = timezone.now()
    if pair_name == "qa-zonematerials":
        from apps.profiles.models import LearnerLanguageProfile, TeachingCalendar
        TeachingCalendar.objects.get_or_create(instructor=instructor, defaults={"timezone":"Africa/Conakry"})
        LearnerLanguageProfile.objects.get_or_create(user=learner,language=en,
            defaults={"timezone":"Asia/Kolkata","target_level":"B2","goal":"work"})
    booking = TrialBooking.objects.filter(instructor=instructor, learner=learner, status="confirmed",end__gt=now).first()
    if not booking:
        start = now + (timedelta(days=2) if move else
                       timedelta(minutes=-28) if pair_name.startswith("qa-end") else timedelta(minutes=9))
        if pair_name == "qa-zonematerials":
            start=(now+timedelta(days=1)).replace(hour=22,minute=30,second=0,microsecond=0)
        booking = TrialBooking.objects.create(instructor=instructor, learner=learner, offer=offer,
            teacher_name="Teacher Demo",start=start,end=start+timedelta(minutes=30),minutes=30,price=0,
            currency="USD",offer_revision=offer.revision,teacher_timezone="UTC",learner_timezone="UTC")
    print("Disposable lesson:", booking.pk)


@transaction.atomic
def review_demo(private, pair_name, *, fresh_waiting=False, new=False):
    from apps.profiles import qa_timing
    from apps.profiles.booking_models import scheduled
    from django.db.models import Q
    cls = qa_timing.model()
    if not cls or not settings.CLASSROOM_REVIEW_CLOCK or not re.fullmatch(r"qa-[a-z0-9]{1,24}",pair_name):
        raise RuntimeError("Enable the local QA clock and specify an existing demo pair.")
    pair=[]
    for role in ("instructor","student"):
        cred=json.loads((private / f"{role}-{pair_name}.json").read_text())
        email=f"{role}-{pair_name}@classroom.example.test"
        user=User.objects.select_for_update().get(email=email,role=role,is_active=True)
        if cred["email"]!=email or not user.check_password(cred["password"]):
            raise RuntimeError("Demo credentials do not match; no records changed.")
        pair.append(user)
    instructor=InstructorProfile.objects.get(user=pair[0],verification_status="verified")
    learner=pair[1]
    offer=LanguageTeachingOffer.objects.get(instructor=instructor,language__code="en",price=0,trial_minutes=30)
    now=timezone.now()
    clocks=cls.objects.filter(booking__instructor=instructor,booking__learner=learner,booking__status="confirmed",
                             revoked=False).exclude(qa_timing.expired("",now))
    clock=clocks.filter(extension_case="").order_by("-wait_until").first()
    separate_after=None
    if fresh_waiting:
        from apps.profiles.classroom_models import ClassroomLease
        leases=ClassroomLease.objects.filter(room__booking__in=clocks.values("booking_id"))
        if clocks.filter(started_at__isnull=False).exists():
            raise RuntimeError("A QA session is active. Preserve it and try again after it ends.")
        if clock and leases.filter(room__booking_id=clock.booking_id).exists():
            # Never let the new nominal fixture interval interrupt an earlier waiting
            # room, even if its second participant arrives just before its deadline.
            separate_after=clock.wait_until+qa_timing.DURATION
            clock=None  # Preserve the old, used waiting room and its audit trail.
    if new:clock=None
    if not clock:
        # Keep the nominal fixture interval disjoint. Never retime an existing booking.
        last=scheduled().filter(Q(instructor=instructor)|Q(learner=learner), status="confirmed").order_by("-finishes").first()
        start=max(now,last.finishes if last else now,separate_after or now)+timedelta(minutes=1)
        booking=TrialBooking.objects.create(instructor=instructor,learner=learner,offer=offer,teacher_name="Teacher Demo",
            start=start,end=start+qa_timing.DURATION,minutes=30,price=0,currency=offer.currency.code,
            offer_revision=offer.revision,teacher_timezone="UTC",learner_timezone="UTC")
        clock=cls.objects.create(booking=booking,wait_until=now+timedelta(hours=settings.CLASSROOM_REVIEW_WAIT_HOURS))
    print("Local QA lesson:",clock.booking_id,"waiting deadline:",clock.wait_until.isoformat(),"started:",clock.started_at)
