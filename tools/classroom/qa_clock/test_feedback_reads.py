"""Exercise the built frontend with temporary credentials and reports, never the owner's records."""
import os
import secrets
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from django.db import connection
from django.utils import timezone
from apps.profiles.postlesson_models import FeedbackReadReceipt, LessonReportVersion
from apps.profiles.test_classroom import booked_lesson_fixture, calendar_offer_fixture  # noqa: F401


@pytest.mark.django_db(transaction=True)
def test_learner_opens_feedback_across_chrome_sessions(setup, monkeypatch, request):
    assert connection.vendor == "postgresql" and connection.settings_dict["NAME"].startswith("test_")
    b, learner, teacher, _ = setup
    monkeypatch.setattr(timezone, "now", lambda: datetime.now(UTC))
    password = secrets.token_urlsafe(32)
    learner.set_password(password)
    learner.save(update_fields=["password"])
    pub = LessonReportVersion.objects.create(booking=b, author=teacher, sequence=1, request_id=uuid4(),
                                             published=True, content={"summary":"Browser receipt verification"})
    LessonReportVersion.objects.filter(pk=pub.pk).update(created_at=timezone.now()-timedelta(days=90))
    server = request.getfixturevalue("live_server")
    subprocess.run(["node", "tests/feedback-read-journey.mjs"], timeout=150, check=True,
                   cwd=Path(__file__).resolve().parents[3]/"frontend",
                   env={**os.environ, "RECEIPT_API":server.url, "RECEIPT_EMAIL":learner.email, "RECEIPT_PASSWORD":password})
    assert FeedbackReadReceipt.objects.get().revision_id == pub.pk
