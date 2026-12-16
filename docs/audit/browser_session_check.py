"""Read existing UI assets; direct browser API calls to pytest's disposable database."""
import os
import secrets
import subprocess
from pathlib import Path

import pytest
from django.db import connection
from apps.users.tests.factories import UserFactory


@pytest.mark.django_db(transaction=True)
def test_existing_session_browser_journey(live_server):
    assert connection.settings_dict["NAME"].startswith("test_arch_review_")
    assert connection.settings_dict["HOST"] == "127.0.0.1"
    env = os.environ.copy()
    for label, role, name in (("FIRST", "instructor", "Teacher Fixture"),
                              ("SECOND", "platform_admin", "Review Fixture")):
        password = secrets.token_urlsafe(32)
        account = UserFactory(email=f"audit-{label.lower()}@sprint2.example.test",
                              full_name=name, role=role, password=password)
        env.update({label + "_EMAIL": account.email, label + "_PASSWORD": password})
    env["TCAREER_TEST_API"] = live_server.url
    script = """
        import {localOrigin} from './tests/local-origin.mjs';
        const proxy=await localOrigin('http://127.0.0.1:3521',process.env.TCAREER_TEST_API);
        process.env.TEST_LOCAL_ORIGIN=proxy.origin;
        try {await import('./tests/account-session.mjs');} finally {await proxy.close();}
    """
    subprocess.run(["node", "--input-type=module", "-e", script], env=env, check=True,
                   timeout=120, cwd=Path(__file__).resolve().parents[2] / "frontend")
