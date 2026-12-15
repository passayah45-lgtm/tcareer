"""Opt-in observation for the isolated platform investigation; not a Django app."""
from collections import Counter, deque
import json
import os
from pathlib import Path
import re
import threading

import pytest


WATCH = {
    "test_directory_order_visibility_ties_and_pagination", "test_course_access",
    "test_discovery_in_chrome", "test_request_changes_lifecycle_and_private_history",
    "test_sorted_pagination_browser", "test_directory_and_signed_out_browser[teacher-reset-preview]",
    "test_empty_english_directory_browser", "test_english_pilot_browser",
    "test_committed_account_verification_and_rotating_session", "test_concurrent_retries",
    "test_private_video_lifecycle[mp4]", "test_language_browser",
}
case = ""
rates, responses, sources, browser_lines, reset_evidence = {}, Counter(), {}, {}, []
lock = threading.Lock()


def pytest_sessionstart(session):
    from django.conf import settings
    from django.core.handlers.base import BaseHandler
    from rest_framework.throttling import SimpleRateThrottle
    if settings.SETTINGS_MODULE != "classroom_settings" or settings.DATABASES["default"]["HOST"] != "127.0.0.1":
        raise RuntimeError("Use isolated loopback classroom test settings.")
    throttle = SimpleRateThrottle.allow_request
    handle = BaseHandler.get_response

    def observed(self, request, view):
        allowed = throttle(self, request, view)
        if getattr(self, "key", None):
            with lock:
                history = sources.setdefault(self.key, deque(maxlen=140))
                if not allowed and case in WATCH:
                    key = (case, type(view).__name__, self.scope, self.rate)
                    if key not in rates:
                        prior = Counter(n for at,n in history if at > self.now-self.duration and n != case)
                        rates[key] = dict(used=len(self.history), prior_tests=len(prior),
                                          prior_requests=sum(prior.values()), examples=list(prior)[-3:])
                if allowed:
                    history.append((self.now, case))
        return allowed

    def response(self, request):
        result = handle(self, request)
        if case in WATCH and request.path.startswith("/api/"):
            match = request.resolver_match
            with lock:
                responses[(case, request.method, match.view_name if match else "(unresolved)", result.status_code)] += 1
        return result

    SimpleRateThrottle.allow_request = observed
    BaseHandler.get_response = response


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_protocol(item, nextitem):
    global case
    case = item.name
    yield
    case = ""


def pytest_runtest_logreport(report):
    name = report.nodeid.split("::")[-1]
    if name in WATCH and report.failed:
        output = report.capstdout + report.capstderr
        if name.endswith("[teacher-reset-preview]"):
            for line in output.splitlines():
                if "Filter reset evidence " in line:
                    reset_evidence.append(line.split("Filter reset evidence ", 1)[1][:6000])
                elif re.match(r"^\s*(?:#\s*)*(?:expected|actual|operator|error):",line,re.I):
                    reset_evidence.append(line.strip()[:240])
        lines = [s.strip()[:260] for s in output.splitlines() if any(mark in s for mark in
                 ("waiting for ", "TimeoutError", "strict mode violation", ".mjs:", "Expected values", "Test frontend did not start",
                  "Loopback test upstream", "not ok ", "Local test API unavailable"))]
        browser_lines[name] = [re.sub(r"(?:[A-Za-z0-9_-]{28,}|[\w.+-]+@[\w.-]+)", "[redacted]", s)
                               for s in lines[-24:]]


def pytest_sessionfinish(session, exitstatus):
    # No keys, identities, URLs, request bodies, headers or tokens in receipts.
    Path(os.environ["TCAREER_PROBE_RECEIPT"]).write_text(json.dumps({
        "exit":exitstatus, "rates":[[*k,v] for k,v in rates.items()],
        "requests":[[*k,v] for k,v in responses.items()], "browser":browser_lines,
        "filter_reset":reset_evidence,
    }, indent=2))
