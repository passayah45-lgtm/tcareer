"""Optional real browser/API journey; requires a built frontend, Playwright and Chrome."""
import os
import json
from pathlib import Path
import subprocess
import secrets
import sys
import traceback

import pytest
from django.core.signals import got_request_exception
from django.db import connection
from rest_framework_simplejwt.tokens import RefreshToken

from apps.geo.models import Language
from apps.profiles.models import LearnerLanguageProfile
from apps.users.tests.factories import UserFactory
from apps.profiles.test_teaching_calendar import calendar_offer_fixture, write  # noqa: F401


@pytest.mark.skipif(os.environ.get("TCAREER_BROWSER_TEST") != "1", reason="opt-in real Chrome")
@pytest.mark.django_db(transaction=True)
def test_free_trial_browser(live_server, offer):
    from apps.profiles.booking_models import TrialBooking
    write(offer, weekly={day: [(540, 720)] for day in range(7)})
    fixture = {"offer": str(offer.pk)}
    for label in ("booking-learner", "booking-peer"):
        password = secrets.token_urlsafe(30)
        user = UserFactory(role="student", password=password)
        fixture[label] = {"email": user.email, "password": password}
    subprocess.run(
        ["node", "--test", "tests/language-learning.mjs"],
        cwd=Path(__file__).resolve().parents[3] / "frontend", check=True, timeout=180,
        env={**os.environ, "TCAREER_TEST_API": live_server.url, "TCAREER_TEST_AUTH_MODE": "trial-booking",
             "TCAREER_BOOKING_FIXTURE": json.dumps(fixture)},
    )
    bookings = TrialBooking.objects.filter(offer=offer, status="confirmed")
    assert bookings.count() == 2
    assert set(bookings.values_list("learner__email", flat=True)) == {fixture["booking-learner"]["email"]}


@pytest.fixture(scope="session")
def live_server(django_db_setup, request):
    # Resolve the parent fixture only after Django has switched to its test DB.
    server = request.getfixturevalue("live_server")
    if connection.vendor == "sqlite" and server.thread.connections_override:
        pytest.fail("Threaded browser tests need independent SQLite connections.")
    return server


@pytest.mark.skipif(os.environ.get("TCAREER_BROWSER_TEST") != "1", reason="opt-in local browser integration")
@pytest.mark.django_db(transaction=True)
def test_language_browser(live_server, request):
    # Errors at transaction commit are outside DRF's exception handler.
    def trace_failure(sender, request, **kwargs):
        error = sys.exc_info()[1]
        if error is not None:
            frames = traceback.extract_tb(error.__traceback__)
            print("Local backend exception", getattr(request, "trace_id", None),
                  type(error).__name__, getattr(error.__cause__, "sqlite_errorname", None),
                  frames[-1].name if frames else None, flush=True)

    got_request_exception.connect(trace_failure, weak=False)
    request.addfinalizer(lambda: got_request_exception.disconnect(trace_failure))
    Language.objects.get_or_create(code="en", defaults={
        "name_en": "English", "name_local": "English", "is_content_language": True,
    })
    password = secrets.token_urlsafe(30)
    learner = UserFactory(password=password)
    frontend = Path(__file__).resolve().parents[3] / "frontend"
    subprocess.run(
        ["node", "--test", "tests/language-learning.mjs"], cwd=frontend, check=True, timeout=110,
        env={**os.environ, "TCAREER_TEST_API": live_server.url,
             "TCAREER_TEST_EMAIL": learner.email, "TCAREER_TEST_PASSWORD": password,
             "TCAREER_TEST_REFRESH": ",".join(str(RefreshToken.for_user(learner)) for _ in range(2))},
    )
    profile = LearnerLanguageProfile.objects.get(user=learner)
    assert (profile.target_level, profile.schedule, profile.timezone) == ("B2", "Tuesday evenings", "Asia/Kolkata")


@pytest.mark.skipif(os.environ.get("TCAREER_BROWSER_TEST") != "1", reason="opt-in local browser integration")
@pytest.mark.django_db(transaction=True)
def test_new_registration_creates_usable_account(live_server):
    Language.objects.get_or_create(code="en", defaults={
        "name_en": "English", "name_local": "English", "is_content_language": True,
    })
    subprocess.run(
        ["node", "--test", "tests/language-learning.mjs"],
        cwd=Path(__file__).resolve().parents[3] / "frontend", check=True, timeout=110,
        env={**os.environ, "TCAREER_TEST_API": live_server.url, "TCAREER_TEST_AUTH_MODE": "register"},
    )
    assert sorted(LearnerLanguageProfile.objects.filter(
        user__full_name="Compatibility Learner", user__role="student",
        target_level="B2", timezone="Asia/Kolkata",
    ).values_list("schedule", flat=True)) == ["New learner 1280", "New learner 390"]


@pytest.mark.skipif(os.environ.get("TCAREER_BROWSER_TEST") != "1", reason="opt-in local Chrome regression")
@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("mode", ["teacher-reset-preview", "teacher-search-preview", "english-friendly-errors", "account-session"])
def test_directory_and_signed_out_browser(live_server, settings, mode):
    from django.utils import timezone
    from apps.geo.models import Currency
    from apps.profiles.models import InstructorProfile, LanguageTeachingOffer

    # Separate visitors from other test files without changing any rate or expiry.
    settings.CACHES = {"default": {**settings.CACHES["default"], "LOCATION": "isolated-" + mode}}
    en, _ = Language.objects.get_or_create(code="en", defaults={"name_en": "English", "is_content_language": True})
    usd, _ = Currency.objects.get_or_create(code="USD", defaults={"name": "US Dollar"})
    Currency.objects.get_or_create(code="GNF", defaults={"name": "Guinean Franc", "decimal_places": 0})
    password = secrets.token_urlsafe(30)
    instructor = UserFactory(role="instructor", email="test-teacher@sprint2.example.test", full_name="Teacher Fixture", password=password)
    reviewer = UserFactory(role="platform_admin", email="test-reviewer@sprint2.example.test", full_name="Review Fixture", password=password)
    for name, price, owner in [("Maya Ellis (Demo)", 12, UserFactory(role="instructor")),
                               ("Robin Ellis (Decision Demo)", 10, UserFactory(role="instructor")),
                               ("Workspace Fixture", 10, instructor)]:
        profile, _ = InstructorProfile.objects.update_or_create(user=owner, defaults={"verification_status": "verified"})
        published = owner != instructor
        LanguageTeachingOffer.objects.create(
            language=en, instructor=profile, currency=usd, display_name=name, price=price,
            biography="Practice speaking up at work.", qualifications="English teaching diploma",
            levels=["A2", "B1", "B2"], specializations=["conversation", "business"], experience_years=6,
            trial_minutes=25, timezone="Asia/Kolkata", opted_in=True,
            state="published" if published else "draft", reviewer=reviewer if published else None,
            reviewed_at=timezone.now() if published else None,
        )
    subprocess.run(["node", "--test", "tests/language-learning.mjs"], check=True, timeout=110,
                   cwd=Path(__file__).resolve().parents[3] / "frontend",
                   env={**os.environ, "TCAREER_TEST_AUTH_MODE": mode, "TCAREER_TEST_API": live_server.url,
                        "FIRST_EMAIL": instructor.email, "FIRST_PASSWORD": password,
                        "SECOND_EMAIL": reviewer.email, "SECOND_PASSWORD": password})


@pytest.mark.skipif(os.environ.get("TCAREER_BROWSER_TEST") != "1", reason="opt-in real Chrome")
@pytest.mark.django_db(transaction=True)
def test_empty_english_directory_browser(live_server):
    from apps.profiles.models import LanguageTeachingOffer

    Language.objects.get_or_create(code="en", defaults={"name_en": "English", "is_content_language": True})
    assert not LanguageTeachingOffer.objects.exists()
    subprocess.run(
        ["node", "--test", "tests/language-learning.mjs"],
        cwd=Path(__file__).resolve().parents[3] / "frontend", check=True, timeout=110,
        env={**os.environ, "TCAREER_TEST_API": live_server.url, "TCAREER_TEST_AUTH_MODE": "empty-directory"},
    )


@pytest.mark.skipif(os.environ.get("TCAREER_BROWSER_TEST") != "1", reason="opt-in real Chrome")
@pytest.mark.django_db(transaction=True)
def test_english_pilot_browser(live_server, settings, tmp_path):
    from django.utils import timezone
    from apps.assessments.models import PlacementAttempt, PlacementForm
    from apps.assessments.test_english_placement import development_bank
    from apps.geo.models import Currency
    from apps.notifications.models import EmailDelivery, NotificationType
    from apps.profiles.models import InstructorProfile, LanguageTeachingOffer

    settings.EMAIL_BACKEND = "django.core.mail.backends.filebased.EmailBackend"
    settings.EMAIL_FILE_PATH = str(tmp_path)
    # Independent visitor history, with the same throttles as the other journeys.
    settings.CACHES = {"default": {**settings.CACHES["default"], "LOCATION": "english-pilot-browser"}}
    language, _ = Language.objects.get_or_create(code="en", defaults={"name_en":"English","is_content_language":True})
    currency, _ = Currency.objects.get_or_create(code="USD", defaults={"name":"US Dollar"})
    password = secrets.token_urlsafe(28)
    learner, instructor = UserFactory(password=password), UserFactory(role="instructor",password=password)
    Currency.objects.get_or_create(code="GNF", defaults={"name":"Guinean Franc","decimal_places":0})
    eur, _ = Currency.objects.get_or_create(code="EUR", defaults={"name":"Euro"})
    old_profile, _ = InstructorProfile.objects.get_or_create(user=instructor)
    LanguageTeachingOffer.objects.create(language=language, instructor=old_profile, currency=eur,
                                         display_name="Legacy fixture", price="19.75", state="draft",
                                         experience_years=0, levels=[], specializations=[], trial_minutes=25, timezone="UTC")
    published_teacher = UserFactory(role="instructor", password=password)
    profile, _ = InstructorProfile.objects.update_or_create(user=published_teacher, defaults={"verification_status":"verified"})
    from django.contrib.auth.models import Permission
    reviewer = UserFactory(role="platform_admin",password=password)
    reviewer.user_permissions.add(Permission.objects.get(content_type__app_label="assessments",codename="review_english_placement"))
    author = UserFactory(role="platform_admin",password=password)
    LanguageTeachingOffer.objects.create(language=language,instructor=profile,currency=currency,display_name="Pilot Teacher",
        biography="Fixture", qualifications="Teaching diploma", experience_years=4, levels=["B1"],specializations=["business"],
        trial_minutes=25,price=10,timezone="UTC",state="published",opted_in=True,reviewer=reviewer,reviewed_at=timezone.now())
    PlacementForm.objects.create(language=language,state="active",author=instructor,reviewer=reviewer,
        reviewed_at=timezone.now(),answer_key_approved=True,**development_bank())
    subprocess.run(["node","--test","tests/language-learning.mjs"],cwd=Path(__file__).resolve().parents[3]/"frontend",
        check=True,timeout=115,env={**os.environ,"TCAREER_TEST_AUTH_MODE":"english-pilot","TCAREER_TEST_API":live_server.url,
        "TCAREER_TEST_EMAIL":learner.email,"TCAREER_TEST_PASSWORD":password,"TCAREER_TEST_INSTRUCTOR":instructor.email,
        "TCAREER_TEST_AUTHOR":author.email,"TCAREER_TEST_REVIEWER":reviewer.email,
        "TCAREER_TEST_PUBLISHED_TEACHER":published_teacher.email})
    assert LanguageTeachingOffer.objects.filter(instructor=profile, state="draft", opted_in=True, revision=2,
                                               biography="Revised English introduction.").exists()
    assert PlacementAttempt.objects.filter(learner=learner,submitted_at__isnull=False).count() == 2
    receipts = EmailDelivery.objects.filter(template_key=NotificationType.TEACHER_APPLICATION_RECEIVED)
    assert list(receipts.values_list("recipient_id", "status")) == [(published_teacher.pk, "sent")]
    from email.parser import BytesParser
    captured = [BytesParser().parsebytes(path.read_bytes()) for path in tmp_path.glob("*.log")]
    stored = receipts.get()
    messages = [msg for msg in captured if msg["Subject"] == stored.subject]
    assert [msg["To"] for msg in messages] == [published_teacher.email]
    plain, = [part for part in messages[0].walk() if part.get_content_type() == "text/plain"]
    assert plain.get_payload(decode=True).decode(plain.get_content_charset()).splitlines() == stored.body.splitlines()
    url = stored.metadata["workspace_url"]
    assert url in stored.body.splitlines()
    html, = [part for part in messages[0].walk() if part.get_content_type() == "text/html"]
    formatted = html.get_payload(decode=True).decode(html.get_content_charset())
    assert formatted.count("<a ") == formatted.count(url) == 1
    assert formatted.index("The T-Career Team") < formatted.index(f'<a href="{url}">Open Teacher Workspace</a>')
    assert LanguageTeachingOffer.objects.filter(instructor__user=instructor,state="draft",opted_in=False,
                                               exam_codes=[],specializations=["business"],currency_id="USD",price="12.34").exists()
    assert PlacementForm.objects.filter(version="ui-test-only",state="active",author=author,reviewer=reviewer,
                                        answer_key_approved=True,reviewed_at__isnull=False).exists()


@pytest.mark.skipif(os.environ.get("TCAREER_BROWSER_TEST") != "1", reason="opt-in real Chrome")
@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("mode",["teacher-decisions","teacher-corrections"])
def test_teacher_decisions_browser(live_server, settings, tmp_path, mode):
    from email.parser import BytesParser
    from apps.geo.models import Currency
    from apps.notifications.models import EmailDelivery, TEACHER_DECISIONS
    from apps.profiles.models import InstructorProfile, LanguageTeachingOffer

    settings.EMAIL_BACKEND = "django.core.mail.backends.filebased.EmailBackend"
    settings.EMAIL_FILE_PATH = str(tmp_path)
    settings.CACHES = {"default": {**settings.CACHES["default"], "LOCATION": mode+"-browser"}}
    language, _ = Language.objects.get_or_create(code="en", defaults={"name_en":"English","is_content_language":True})
    currency, _ = Currency.objects.get_or_create(code="USD", defaults={"name":"US Dollar"})
    password = secrets.token_urlsafe(28)
    reviewer = UserFactory(role="platform_admin", password=password)
    accounts = {}
    for decision in ("approve","reject"):
        teacher = UserFactory(role="instructor", password=password)
        profile, _ = InstructorProfile.objects.update_or_create(user=teacher, defaults={"verification_status":"verified"})
        LanguageTeachingOffer.objects.create(language=language, instructor=profile, currency=currency,
            display_name="Fixture "+decision, biography="Demo lessons", qualifications="Diploma", experience_years=1,
            levels=["B1"],specializations=["business"],trial_minutes=25,price=10,timezone="UTC",opted_in=True)
        accounts["TCAREER_TEST_"+decision.upper()] = teacher.email
    subprocess.run(["node","--test","tests/language-learning.mjs"],cwd=Path(__file__).resolve().parents[3]/"frontend",
        check=True,timeout=105,env={**os.environ,**accounts,"TCAREER_TEST_AUTH_MODE":mode,
        "TCAREER_TEST_API":live_server.url,"TCAREER_TEST_PASSWORD":password,"TCAREER_TEST_REVIEWER":reviewer.email})
    assert set(LanguageTeachingOffer.objects.values_list("state",flat=True)) == ({"approved","rejected"} if mode=="teacher-decisions" else {"approved"})
    rows = EmailDelivery.objects.filter(template_key__in=TEACHER_DECISIONS, status="sent")
    captured = [BytesParser().parsebytes(p.read_bytes()) for p in tmp_path.glob("*.log")]
    assert len(captured) == (2 if mode=="teacher-decisions" else 6)
    assert rows.count() == (2 if mode=="teacher-decisions" else 4)
    for row in rows:
        msg, = [m for m in captured if m["Subject"] == row.subject and m["To"] == row.recipient_email]
        assert msg["To"] == row.recipient_email
        html, = [part for part in msg.walk() if part.get_content_type()=="text/html"]
        formatted = html.get_payload(decode=True).decode(html.get_content_charset())
        assert formatted.count("<a ") == 1
        assert formatted.index("The T-Career Team") < formatted.index('>Open Teacher Workspace</a>')
        assert "Review-only fixture note" not in formatted and "Specify your teaching diploma" not in formatted
