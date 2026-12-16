"""Isolated, loopback-only, synthetic L10 educational acceptance preview."""
from datetime import timedelta
import json
import os
from pathlib import Path
import secrets
import sys
from uuid import uuid4

from certification_gate import preview
import learning_gate as seed

DB = "l10_continuity_qa_1212"
HOME = seed.qa.BASE.parent / "l10-phase-a-1212"
ORIGIN = "http://127.0.0.1:3560"


def prepare():
    private = HOME / "private"
    if not private.is_dir() or private.resolve() != private or any(private.iterdir()):
        raise RuntimeError("Empty access-controlled private directory required")
    seed.create_database(DB)
    seed.configure(DB)
    from django.core.management import call_command
    from django.db import transaction
    from django.utils import timezone
    from apps.users.models import User
    from apps.geo.models import Language, Currency
    from apps.profiles.models import LanguageTeachingOffer, InstructorProfile, LearnerLanguageProfile
    from apps.profiles.booking_models import TrialBooking
    from apps.profiles.classroom_models import LessonFinding

    call_command("migrate", interactive=False, verbosity=0)
    call_command("initialize_learning_languages")
    with transaction.atomic():
        if User.objects.exists():
            raise RuntimeError("Refusing to change existing identities")
        en = Language.objects.get(pk="en")
        usd, _ = Currency.objects.get_or_create(code="USD", defaults={"name":"US Dollar"})
        password = secrets.token_urlsafe(28)
        learner = User.objects.create_user("learner@continuity.example.test", password, role="student",
            full_name="Continuity Learner", is_email_verified=True)
        LearnerLanguageProfile.objects.create(user=learner, language=en, goal="business", target_level="B1",
            current_level="A2", timezone="UTC", schedule="Weekends", skills=["reading"], is_primary=True)
        reviewer = User.objects.create_user("fixture@continuity.example.test", is_active=False)
        result = {}
        for index, (key, name) in enumerate([("available", "Avery Morgan"), ("withdrawn", "Sam Taylor")], 1):
            teacher = User.objects.create_user(key+"@continuity.example.test", role="instructor", full_name=name)
            profile, _ = InstructorProfile.objects.update_or_create(user=teacher,defaults={"verification_status":"verified"})
            offer = LanguageTeachingOffer.objects.create(instructor=profile, language=en, currency=usd,
                display_name=name, timezone="UTC", biography="Local demonstration teaching profile.",
                qualifications="QA fixture only.", levels=["A2"], specializations=["general"], trial_minutes=30,
                price=0, experience_years=1, reviewer=reviewer, reviewed_at=timezone.now(), opted_in=True,
                state="published" if index == 1 else "suspended")
            start = (timezone.now()-timedelta(days=index)).replace(second=0,microsecond=0)
            booking = TrialBooking.objects.create(instructor=profile, learner=learner, offer=offer, teacher_name=name,
                start=start, end=start+timedelta(minutes=30), teacher_timezone="UTC", learner_timezone="UTC",
                minutes=30, price=0, currency="USD", offer_revision=offer.revision, status="completed")
            LessonFinding.objects.create(booking=booking, scheduled_start=start, closed_at=booking.end,
                policy_percent=70, original_seconds=1800, outcome="attended")
            if index == 2:
                booking.report_versions.create(author=teacher,sequence=1,request_id=uuid4(),published=True,
                    content={"topic":"Conversation practice","summary":"You practiced introducing yourself."})
                booking.homework.create(token=uuid4(),category="grammar",state="assigned",
                    definition={"kind":"grammar","title":"Practice greetings","instructions":"Choose the greeting.",
                                "content":{"questions":[{"kind":"choice","prompt":"A morning greeting?",
                                    "choices":["Good morning","Goodbye"],"expected":["Good morning"]}]}})
            result[key] = {"booking":str(booking.pk),"offer":str(offer.pk)}
        with (private/"learner.txt").open("x", encoding="utf-8") as out:
            out.write(learner.email+"\n"+password+"\n")
    with (HOME/"fixture.json").open("x", encoding="utf-8") as out:
        json.dump(result,out)


def serve():
    seed.configure(DB)
    from django.conf import settings
    from django.core.management import call_command
    if settings.DEPLOY_ENVIRONMENT != "test":
        raise RuntimeError("Test settings required")
    settings.FRONTEND_URL = ORIGIN
    settings.CSRF_TRUSTED_ORIGINS = [ORIGIN]
    settings.MEDIA_ROOT = HOME/"qa-media"
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    call_command("runserver","127.0.0.1:8280",use_reloader=False,verbosity=0)


if __name__ == "__main__":
    if not Path(os.environ["TCAREER_EVIDENCE_DIR"]).resolve().is_relative_to(seed.qa.BASE.parent/"evidence"):
        raise SystemExit("Use project storage configuration")
    {"prepare":prepare,"serve":serve,"preview":lambda:preview(HOME,3560,3561,8280,__file__)}[sys.argv[1]]()
