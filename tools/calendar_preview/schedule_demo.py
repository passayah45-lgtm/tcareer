"""Explicit, loopback-only Step 3 fixtures. Do not alter existing offers or calendars."""

import json
import os
import secrets
from pathlib import Path
from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.utils import timezone

PAID = UUID("fc15a393-d86e-47bc-b60c-9ea3018722ab")
EMPTY = UUID("3d595c04-26c9-4612-9127-47ebf5d69431")


@transaction.atomic
def prepare():
    from apps.profiles.models import (
        InstructorProfile,
        LanguageTeachingOffer,
        LearnerLanguageProfile,
    )
    from apps.users.models import User
    from preview import OFFER

    if settings.SETTINGS_MODULE != "calendar_editor_settings":
        raise RuntimeError(
            "The isolated calendar database and editor settings are required."
        )
    directory = Path(os.environ["LOCALAPPDATA"]) / "TCareer-Calendar-Private"
    if not directory.is_dir():
        raise RuntimeError("Prepare the private editor credential folder first.")
    source = LanguageTeachingOffer.objects.get(pk=OFFER, price=0, state="published")
    for pk, name, label, price in (
        (PAID, "paid", "Paid Schedule Demo", 12),
        (EMPTY, "empty", "No Hours Schedule Demo", 0),
    ):
        if LanguageTeachingOffer.objects.filter(pk=pk).exists():
            continue
        teacher = User.objects.create_user(
            f"schedule-{name}@sprint3.example.test",
            role="instructor",
            full_name=label,
        )
        instructor, _ = InstructorProfile.objects.update_or_create(
            user=teacher, defaults={"verification_status": "verified"}
        )
        LanguageTeachingOffer.objects.create(
            pk=pk,
            instructor=instructor,
            reviewer=source.reviewer,
            reviewed_at=timezone.now(),
            language=source.language,
            currency=source.currency,
            price=price,
            trial_minutes=30,
            timezone="UTC",
            display_name=label,
            state="published",
            opted_in=True,
            experience_years=0,
            levels=["A2"],
            specializations=["general"],
        )
    email = "schedule-learner@sprint3.example.test"
    path = directory / "schedule-learner.json"
    if path.exists():
        data = json.loads(path.read_text())
        if data["email"] != email or not User.objects.get(
            email=email, role="student"
        ).check_password(data["password"]):
            raise RuntimeError("Refusing to overwrite existing credentials.")
        return
    password = secrets.token_urlsafe(32)
    learner = User.objects.create_user(
        email, password=password, role="student", full_name="Schedule Learner Demo"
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
    with path.open("x") as file:
        json.dump({"email": email, "password": password}, file)
