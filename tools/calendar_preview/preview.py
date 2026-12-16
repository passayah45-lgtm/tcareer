"""Run 'prepare' once, then 'serve'. No route from the main site or automatic seed."""

import os
import sys
from datetime import timedelta
from pathlib import Path
from uuid import UUID
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.management import call_command
from django.db import transaction
from django.http import HttpResponse
from django.template import engines
from django.urls import path
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

HERE = Path(__file__).resolve().parent
OFFER = UUID("82241591-b873-420a-b814-54c3bf61d318")
ZONES = {"Africa/Conakry": "Conakry", "Asia/Kolkata": "Kolkata", "America/New_York": "New York"}


@transaction.atomic
def seed():
    from apps.geo.models import Currency, Language
    from apps.profiles.models import InstructorProfile, LanguageTeachingOffer
    from apps.profiles.teaching_calendar import replace_rules
    from apps.users.models import User

    if settings.SETTINGS_MODULE != "calendar_preview_settings":
        raise RuntimeError("Preview settings required.")
    if LanguageTeachingOffer.objects.filter(pk=OFFER).exists():
        return
    if LanguageTeachingOffer.objects.exists():
        raise RuntimeError("Refusing to seed a populated marketplace.")
    teacher = User.objects.create_user(
        "calendar-teacher@example.test", full_name="Calendar Demo Teacher", role="instructor"
    )
    reviewer = User.objects.create_user(
        "calendar-review@example.test", full_name="Calendar Demo Reviewer", role="platform_admin"
    )
    instructor, _ = InstructorProfile.objects.update_or_create(
        user=teacher, defaults={"verification_status": "verified"}
    )
    en, _ = Language.objects.get_or_create(
        code="en", defaults={"name_en": "English", "is_content_language": True}
    )
    usd, _ = Currency.objects.get_or_create(code="USD", defaults={"name": "US Dollar"})
    LanguageTeachingOffer.objects.create(
        pk=OFFER,
        instructor=instructor,
        reviewer=reviewer,
        reviewed_at=timezone.now(),
        language=en,
        currency=usd,
        display_name="Calendar Demo Teacher",
        trial_minutes=30,
        price=0,
        experience_years=0,
        timezone="Africa/Conakry",
        levels=["A2"],
        specializations=["general"],
        state="published",
        opted_in=True,
    )
    today = timezone.localdate(timezone=ZoneInfo("Africa/Conakry"))
    replace_rules(
        actor=teacher,
        instructor_id=instructor.pk,
        expected_revision=0,
        zone="Africa/Conakry",
        weekly={i: [(540, 600), (900, 960)] for i in range(7)},
        overrides={today + timedelta(days=2): [], today + timedelta(days=3): [(720, 780)]},
        active=True,
    )


@require_safe
@never_cache
def calendar(request):
    from apps.profiles.teaching_calendar import free_trial_slots

    zone = request.GET.get("zone", "Africa/Conakry")
    if zone not in ZONES:
        return HttpResponse(
            "Choose a listed city to display lesson times.", status=400, content_type="text/plain"
        )
    rows = []
    for a, b in free_trial_slots(OFFER):
        start, end = (x.astimezone(ZoneInfo(zone)) for x in (a, b))
        rows.append(
            {
                "date": start.strftime("%A, %d %B %Y"),
                "utc": a.isoformat(),
                "time": start.strftime("%H:%M") + " - " + end.strftime("%H:%M %Z"),
            }
        )
    template = engines["django"].from_string((HERE / "calendar.html").read_text(encoding="utf-8"))
    return HttpResponse(template.render({"slots": rows, "zone": zone, "zones": ZONES}, request))


urlpatterns = [path("", calendar)]

if __name__ == "__main__":
    import django

    sys.path.insert(0, str(HERE.parents[1] / "backend"))
    os.environ["DJANGO_SETTINGS_MODULE"] = "calendar_preview_settings"
    django.setup()
    if sys.argv[1:] == ["prepare"]:
        call_command("migrate", interactive=False)
        seed()
    elif sys.argv[1:] == ["serve"]:
        call_command("runserver", "127.0.0.1:3437", use_reloader=False)
    else:
        raise SystemExit("Choose prepare or serve.")
