"""Explicit fixtures for the guarded local calendar preview. No deployment hooks."""

import json
import os
import secrets
from pathlib import Path
from uuid import UUID

from apps.profiles.models import (
    InstructorProfile,
    LanguageTeachingOffer,
    LearnerLanguageProfile,
)
from apps.profiles.teaching_calendar import replace_rules
from apps.users.models import User
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from preview import OFFER

BOOKING_DEMO = UUID("d993f341-083d-4825-91f0-6d038849f241")


@transaction.atomic
def prepare():
    if (
        settings.SETTINGS_MODULE != "calendar_editor_settings"
        or settings.DATABASES["default"]["NAME"] != "tcareer_s3_calendar_preview"
    ):
        raise RuntimeError("Local calendar preview required.")
    folder = Path(os.environ["LOCALAPPDATA"]) / "TCareer-Calendar-Private"
    if not folder.is_dir():
        raise RuntimeError("Prepare the private preview folder first.")
    source = LanguageTeachingOffer.objects.get(pk=OFFER)
    if not LanguageTeachingOffer.objects.filter(pk=BOOKING_DEMO).exists():
        owner = User.objects.create_user(
            "booking-teacher@sprint3.example.test",
            role="instructor",
            full_name="Trial Booking Demo",
        )
        instructor, _ = InstructorProfile.objects.update_or_create(
            user=owner, defaults={"verification_status": "verified"}
        )
        LanguageTeachingOffer.objects.create(
            pk=BOOKING_DEMO,
            instructor=instructor,
            display_name="Trial Booking Demo",
            language=source.language,
            currency=source.currency,
            price=0,
            trial_minutes=30,
            timezone="UTC",
            state="published",
            opted_in=True,
            reviewer=source.reviewer,
            reviewed_at=timezone.now(),
            experience_years=0,
            levels=["A2"],
            specializations=["general"],
        )
        replace_rules(
            actor=owner,
            instructor_id=instructor.pk,
            expected_revision=0,
            zone="UTC",
            active=True,
            weekly={d: [(540, 720), (780, 960)] for d in range(7)},
            overrides={},
        )
    for label in ("booking-learner", "booking-peer"):
        email = label + "@sprint3.example.test"
        path = folder / (label + ".json")
        if path.exists():
            cred = json.loads(path.read_text())
            if cred["email"] != email or not User.objects.get(
                email=email, role="student"
            ).check_password(cred["password"]):
                raise RuntimeError("Existing fixture credentials do not match.")
            continue
        password = secrets.token_urlsafe(32)
        learner = User.objects.create_user(
            email, password=password, role="student", full_name="Booking Learner Demo"
        )
        LearnerLanguageProfile.objects.create(
            user=learner,
            language=source.language,
            timezone="Asia/Kolkata",
            current_level="A2",
            target_level="B1",
            goal="conversation",
            skills=["speaking"],
        )
        with path.open("x") as stream:
            json.dump({"email": email, "password": password}, stream)
