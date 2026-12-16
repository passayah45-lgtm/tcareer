"""Optional pytest evidence plugin. Record route templates, not IDs, payloads or credentials."""
import json
import os
from collections import defaultdict
from pathlib import Path

import pytest
from django.test import Client
from django.urls import Resolver404, resolve

seen = defaultdict(set)
passed = set()


@pytest.fixture(scope="session", autouse=True)
def observe_test_client(django_db_setup):
    from django.conf import settings
    db = settings.DATABASES["default"]
    standard_fixture = (db["NAME"] in {"test_tcareer_classroom_dev", "test_tcareer_role_integrity_phase2_qa"}
                        and db["HOST"] == "127.0.0.1" and str(db["PORT"]) == "59880"
                        and Path(os.environ["TCAREER_EVIDENCE_DIR"]).resolve().is_relative_to(
                            Path("D:/T-Career-Development/evidence").resolve()))
    if not (str(db["NAME"]).startswith("test_arch_review_") or standard_fixture):
        pytest.fail("Route observations require an isolated audit database")
    patch = pytest.MonkeyPatch()
    patch.setattr(settings, "MEDIA_ROOT", Path(os.environ["TMP"]) / "test-media")
    original = Client.request

    def observed(self, **request):
        response = original(self, **request)
        try:
            match = resolve(request["PATH_INFO"])
        except (KeyError, Resolver404):
            return response
        name = os.environ.get("PYTEST_CURRENT_TEST", "").rsplit(" (", 1)[0]
        seen[name].add((match.route, request.get("REQUEST_METHOD", "GET"), response.status_code))
        return response

    patch.setattr(Client, "request", observed)
    yield
    patch.undo()


def pytest_runtest_logreport(report):
    if report.when == "call" and report.passed:
        passed.add(report.nodeid)


def pytest_sessionfinish(session, exitstatus):
    out = Path(os.environ["TCAREER_EVIDENCE_DIR"]) / "test-client-observations.json"
    out.write_text(json.dumps({k: sorted(seen[k]) for k in sorted(passed) if seen[k]},
                              indent=1), encoding="utf-8")
