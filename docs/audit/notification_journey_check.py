"""Opt-in signed-in Chrome journey against pytest's temporary database only."""
from pathlib import Path
import os
import secrets
import subprocess

import pytest
from django.db import connection

from apps.users import governance as g, lifecycle
from apps.users.tests.factories import AdminFactory, UserFactory


@pytest.mark.django_db(transaction=True)
def test_inbox_acceptance(live_server, settings):
    assert connection.settings_dict["NAME"].startswith("test_")
    assert connection.settings_dict["HOST"] == "127.0.0.1"
    settings.CLASSROOM_LOCAL = True
    g.StaffDepartment.objects.get_or_create(code="academic", defaults={"name": "Academic"})
    root, peer = AdminFactory(), AdminFactory()
    password = secrets.token_urlsafe(26)
    recipient = UserFactory(email="recipient@inbox.example.test", role="internal",
                            full_name="Casey Lane", password=password, is_email_verified=True)
    g.attest(root, recipient.pk, "verified", "qa_fixture", "Synthetic inbox verification")
    post = g.invite(root, recipient.pk, "academic", "academic_author", "general", [],
                    reason="Synthetic inbox verification")
    lifecycle.decide(peer, post.requests.get().pk, "approve", "Independent synthetic approval")
    assert not g.appointments(recipient).exists()
    subprocess.run(["node", "tests/notifications-g5.mjs", "invited"], check=True, timeout=100,
                   cwd=Path(__file__).resolve().parents[2] / "frontend",
                   env={**os.environ, "TCAREER_TEST_API": live_server.url,
                        "TCAREER_TEST_PASSWORD": password})
    post.refresh_from_db()
    assert post.state == "active" and post.accepted_at
    assert g.appointments(recipient).count() == 1
