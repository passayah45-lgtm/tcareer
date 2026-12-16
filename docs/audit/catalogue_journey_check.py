"""Opt-in Chrome gate. Only synthetic users and the pytest-owned PostgreSQL database."""
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import time
from urllib.request import urlopen

import pytest
from django.db import connection


@pytest.mark.django_db(transaction=True)
def test_public_catalogues_and_candidate_actions(live_server):
    from apps.jobs.models import JobListing, SavedJob, JobApplication, RecentlyViewedJob
    from apps.tracks.models import CareerTrack, UserTrackEnrollment
    from apps.courses.models import AcademicReviewerProfile
    from apps.courses.tests.factories import FreeCourseFactory, LessonFactory
    from apps.careers.models import Portfolio
    from apps.users.models import User
    from apps.organizations.models import Organization
    assert connection.settings_dict["NAME"] == "test_tcareer_role_integrity_phase2_qa"
    assert connection.settings_dict["HOST"] == "127.0.0.1"
    org=Organization.objects.create(name="Demo company",organization_type="company",status="active")
    job=JobListing.objects.create(title="Demo analyst vacancy",organization=org,company_name=org.name,is_active=True)
    track=CareerTrack.objects.create(title="Demo business track",slug="demo-business",is_active=True)
    course=FreeCourseFactory(title="Demo public writing",slug="demo-public-writing")
    LessonFactory(course=course,lesson_type="text",title="Demo public sample",is_free_preview=True,
                  content="<p>One public paragraph.</p>")
    LessonFactory(course=course,lesson_type="text",title="Enrolled lesson",is_free_preview=False,
                  content="Nonpublic paragraph.")
    credentials={}
    people={}
    for role in ["internal","student"]:
        password=secrets.token_urlsafe(24)
        u=User.objects.create_user(role+"@catalogue.example.test",password,role=role)
        AcademicReviewerProfile.objects.create(user=u,reviewer_role="course_reviewer")
        people[role]=u
        credentials[role]=[u.email,password]
    origin="http://127.0.0.1:3531"
    with socket.socket() as sock:
        assert sock.connect_ex(("127.0.0.1",3531)) != 0, "Reserved test port is occupied"
    build=Path("D:/T-Career-Development/catalogue-role-acceptance/frontend")
    api=live_server.url.replace("localhost","127.0.0.1")
    assert api.startswith("http://127.0.0.1:")
    with subprocess.Popen(["node","node_modules/next/dist/bin/next","start","-H","127.0.0.1","-p","3531"],
            cwd=build,env={**os.environ,"INTERNAL_API_URL":api+"/api/v1","NEXT_PUBLIC_API_URL":"/api/v1"},
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) as server:
        try:
            for _ in range(40):
                assert server.poll() is None
                try:
                    with urlopen(origin+"/login",timeout=2) as r:
                        if r.status==200:break
                except OSError:time.sleep(.25)
            subprocess.run(["node","tests/catalogue-actions.mjs"],cwd=Path(__file__).resolve().parents[2]/"frontend",
                env={**os.environ,"TCAREER_TEST_API":api,"CATALOGUE_ACCOUNTS":json.dumps(credentials),
                     "DEMO_JOB":str(job.pk),"DEMO_TRACK":track.slug},timeout=150,check=True)
        finally:
            server.terminate()
    assert SavedJob.objects.filter(user=people["student"],job=job).exists()
    assert UserTrackEnrollment.objects.filter(user=people["student"],track=track).exists()
    assert not SavedJob.objects.filter(user=people["internal"]).exists()
    assert not JobApplication.objects.filter(candidate=people["internal"]).exists()
    assert not Portfolio.objects.filter(user=people["internal"]).exists()
    assert not RecentlyViewedJob.objects.filter(user=people["internal"]).exists()
