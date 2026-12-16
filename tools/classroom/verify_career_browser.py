"""Explicit browser gate; mutations are confined to pytest's disposable database."""
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import time
from urllib.request import urlopen

import pytest
from django.core.management import call_command
from django.db import connection
from apps.profiles.test_academic_library import people
from apps.users.tests.factories import InstructorFactory
from qa_clock.management.commands.prepare_career_english import Command


@pytest.mark.django_db(transaction=True)
def test_career_editor_browser(people,live_server):
    assert connection.settings_dict["NAME"]=="test_tcareer_classroom_dev"
    assert connection.settings_dict["HOST"]=="127.0.0.1"
    root=Path(__file__).resolve().parents[2]
    build=Path(os.environ["TCAREER_DESIGN_TEST_BUILD"])
    assert build.resolve().is_relative_to(Path("D:/T-Career-Development").resolve()) and (build/".next/BUILD_ID").is_file()
    accounts={}
    for u,alias in zip(people,("academic-author-qa","academic-review-qa","academic-publish-qa","student-qa-moveeduauto"),strict=True):
        password=secrets.token_urlsafe(30)
        u.email=alias+"@classroom.example.test"
        u.set_password(password)
        u.is_email_verified=True
        u.save()
        accounts[alias]=dict(email=u.email,password=password)
    InstructorFactory(email="instructor-qa-moveeducation@classroom.example.test")
    call_command("initialize_professional_categories")
    Command().prepare_examples()
    with socket.socket() as s:
        s.bind(("127.0.0.1",0))
        port=s.getsockname()[1]
    ui=f"http://127.0.0.1:{port}"
    backend=live_server.url.replace("localhost","127.0.0.1")
    env={**os.environ,"INTERNAL_API_URL":backend+"/api/v1","NEXT_PUBLIC_API_URL":"/api/v1"}
    with (Path(env["TCAREER_EVIDENCE_DIR"])/"test-frontend.log").open("w") as log:
        proc=subprocess.Popen(["node","node_modules/next/dist/bin/next","start","-H","127.0.0.1","-p",str(port)],cwd=build,env=env,stdout=log,stderr=log)
        try:
            for _ in range(60):
                if proc.poll() is not None:pytest.fail("Test frontend stopped before readiness")
                try:
                    with urlopen(ui+"/login",timeout=2) as response:
                        if response.status==200:break
                except OSError:time.sleep(.25)
            else:pytest.fail("Test frontend not ready")
            subprocess.run(["node","frontend/tests/batch9-career.mjs"],cwd=root,env=env,
                input=json.dumps(dict(accounts=accounts,ui=ui,backend=backend)),text=True,check=True,timeout=400)
        finally:
            proc.terminate()
            proc.wait(timeout=20)
