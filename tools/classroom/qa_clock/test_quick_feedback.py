"""Exercise both roles through Next and Django, exclusively against the temporary test database."""
import json
import os
import secrets
import subprocess
from datetime import timedelta
from pathlib import Path

import pytest
from django.db import connection
from django.utils import timezone
from apps.profiles.booking_models import TrialBooking
from apps.profiles.postlesson_models import FeedbackReadReceipt
from apps.profiles.test_teaching_calendar import calendar_offer_fixture  # noqa: F401
from apps.users.tests.factories import UserFactory


@pytest.mark.parametrize("width", [1280,820,390])
@pytest.mark.django_db(transaction=True)
def test_quick_feedback_journey(width, offer, request):
    assert connection.vendor=="postgresql" and connection.settings_dict["NAME"].startswith("test_")
    learner=UserFactory(role="student",full_name="Feedback Demo Learner")
    teacher=offer.instructor.user
    creds={}
    for actor in (learner,teacher):
        pw=secrets.token_urlsafe(32)
        actor.set_password(pw);actor.save(update_fields=["password"])
        creds[actor.role]=[actor.email,pw]
    start=timezone.now()-timedelta(days=2)
    b=TrialBooking.objects.create(offer=offer,instructor=offer.instructor,learner=learner,teacher_name=offer.display_name,
        start=start,end=start+timedelta(minutes=30),minutes=30,teacher_timezone="UTC",learner_timezone="Asia/Kolkata",
        price=0,currency="USD",offer_revision=offer.revision,status="completed")
    server=request.getfixturevalue("live_server")
    subprocess.run(["node","tests/quick-feedback-journey.mjs",str(width),str(b.pk)],check=True,timeout=190,
        cwd=Path(__file__).resolve().parents[3]/"frontend",
        env={**os.environ,"FEEDBACK_API":server.url,"FEEDBACK_ACCOUNTS":json.dumps(creds)})
    assert b.report_versions.count()==3
    assert b.report_versions.filter(published=True).count()==2
    assert FeedbackReadReceipt.objects.filter(revision__booking=b,learner=learner).count()==2
    assert b.report_versions.get(sequence=1).content["skills"]==[{"skill":"speaking","assessment":"Developing"}]
    assert "summary" not in b.report_versions.get(sequence=3).content
