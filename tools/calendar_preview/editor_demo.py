"""Explicit local-only provisioning. Never change an existing teacher's password or offer."""

import json
import os
import secrets
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils import timezone


def prepare():
    from apps.profiles.models import InstructorProfile, LanguageTeachingOffer
    from apps.users.models import User
    from preview import OFFER

    if settings.SETTINGS_MODULE != "calendar_editor_settings":
        raise RuntimeError("Use the dedicated calendar editor settings.")
    directory = Path(os.environ["LOCALAPPDATA"]) / "TCareer-Calendar-Private"
    if not directory.is_dir():
        raise RuntimeError("Create a private credential directory first.")
    source = LanguageTeachingOffer.objects.get(pk=OFFER, price=0, state="published")
    for name in ("calendar-editor", "calendar-qa-desktop", "calendar-qa-mobile"):
        path = directory / (name + ".json")
        email = name + "@sprint3.example.test"
        if path.exists():
            data = json.loads(path.read_text())
            if data["email"] != email or not User.objects.get(
                email=email
            ).check_password(data["password"]):
                raise RuntimeError(
                    "Existing fixture credentials do not match; refusing to overwrite."
                )
            continue
        password = secrets.token_urlsafe(32)
        with transaction.atomic():
            user = User.objects.create_user(
                email,
                password=password,
                full_name="Calendar Editor Demo",
                role="instructor",
            )
            instructor, _ = InstructorProfile.objects.update_or_create(
                user=user, defaults={"verification_status": "verified"}
            )
            LanguageTeachingOffer.objects.create(
                instructor=instructor,
                reviewer=source.reviewer,
                reviewed_at=timezone.now(),
                language=source.language,
                currency=source.currency,
                price=0,
                trial_minutes=30,
                timezone="UTC",
                display_name="Calendar Editor Demo",
                state="published",
                opted_in=True,
                experience_years=0,
                levels=["A2"],
                specializations=["general"],
            )
            with path.open("x") as output:
                json.dump({"email": email, "password": password}, output)
