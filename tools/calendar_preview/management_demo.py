"""Enable login only for the dedicated Step 4 booking teacher; never touch an offer."""

import json
import os
import secrets
from pathlib import Path

from apps.profiles.models import LanguageTeachingOffer
from apps.users.models import User
from booking_demo import BOOKING_DEMO
from django.conf import settings
from django.db import transaction


@transaction.atomic
def prepare():
    if (
        settings.SETTINGS_MODULE != "calendar_editor_settings"
        or settings.DATABASES["default"]["NAME"] != "tcareer_s3_calendar_preview"
    ):
        raise RuntimeError("Isolated calendar preview required.")
    account = LanguageTeachingOffer.objects.get(
        pk=BOOKING_DEMO, instructor__user__email="booking-teacher@sprint3.example.test"
    ).instructor.user
    path = (
        Path(os.environ["LOCALAPPDATA"])
        / "TCareer-Calendar-Private"
        / "booking-teacher.json"
    )
    for width in (1280, 390):
        label = f"lesson-qa-{width}"
        email = label + "@sprint3.example.test"
        key = path.with_name(label + ".json")
        if key.exists():
            if not User.objects.get(email=email, role="student").check_password(
                json.loads(key.read_text())["password"]
            ):
                raise RuntimeError("QA credential mismatch.")
            continue
        password = secrets.token_urlsafe(32)
        User.objects.create_user(
            email, password=password, role="student", full_name=f"Lesson QA {width}"
        )
        with key.open("x") as out:
            json.dump({"email": email, "password": password}, out)
    if path.is_file():
        if not account.check_password(json.loads(path.read_text())["password"]):
            raise RuntimeError("Refusing to replace existing credentials.")
        return
    if account.has_usable_password():
        raise RuntimeError("Refusing to change an existing usable password.")
    password = secrets.token_urlsafe(32)
    account.set_password(password)
    account.save(update_fields=["password"])
    with path.open("x") as out:
        json.dump({"email": account.email, "password": password}, out)
