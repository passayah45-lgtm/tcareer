"""Responsive dashboard acceptance with disposable PostgreSQL records; never seed preview users."""
import json
import os
import secrets
import subprocess
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from django.db import connection
from django.utils import timezone
from apps.profiles import qa_timing
from apps.profiles.booking_models import TrialBooking
from apps.profiles.postlesson_models import LessonHomework, LessonReportVersion
from apps.profiles.test_english_education import resource
from apps.profiles.test_teaching_calendar import calendar_offer_fixture  # noqa: F401
from apps.profiles.test_trial_booking import client
from apps.users.tests.factories import UserFactory


@pytest.mark.parametrize("count",[0,1,3])
@pytest.mark.django_db(transaction=True)
def test_dashboard_composition(count, offer, request):
    assert connection.vendor=="postgresql" and connection.settings_dict["NAME"].startswith("test_")
    learner=UserFactory(role="student",full_name="Composition Learner")
    teacher=offer.instructor.user
    now=timezone.now()
    def booking(day):
        start=now+timedelta(days=day)
        return TrialBooking.objects.create(instructor=offer.instructor,learner=learner,offer=offer,
            teacher_name=offer.display_name,start=start,end=start+timedelta(minutes=30),minutes=30,
            teacher_timezone="UTC",learner_timezone="Asia/Kolkata",price=0,currency="USD",offer_revision=offer.revision)
    for i in range(count):
        booking(i+2)
        r=resource(teacher,title="Practice topic "+str(i+1),local_qa=qa_timing.model() is not None)
        assert client(learner).post(f"/api/v1/english/study/practice/{r.pk}/start/").status_code==200
    if count==3:
        for i in range(25):
            lesson=booking(-i-2)
            LessonReportVersion.objects.create(booking=lesson,author=teacher,sequence=1,request_id=uuid4(),
                published=True,content={"summary":"Historical feedback","topic":"Conversation practice"})
            LessonHomework.objects.create(booking=lesson,definition={"title":"Historical assignment"},
                                         state="reviewed",token=uuid4())
    accounts={}
    for actor in (learner,teacher):
        pwd=secrets.token_urlsafe(32)
        actor.set_password(pwd);actor.save(update_fields=["password"])
        accounts[actor.role]=[actor.email,pwd]
    server=request.getfixturevalue("live_server")
    subprocess.run(["node","tests/dashboard-layout-states.mjs",str(count)],check=True,timeout=180,
        cwd=Path(__file__).resolve().parents[3]/"frontend",
        env={**os.environ,"LAYOUT_API":server.url,"LAYOUT_ACCOUNTS":json.dumps(accounts)})
