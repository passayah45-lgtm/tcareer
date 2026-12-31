"""No external monitor, provider, mail credentials, or network. Disposable owner database."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from io import BytesIO
import json
import re
import time
from threading import Event

import pytest
from django.core.exceptions import PermissionDenied
from apps.owner_reporting import enrollment_startup, first_use, runtime, service
from apps.owner_reporting.first_use_http import PATH
from apps.owner_reporting.models import Decision, Seat
from apps.owner_reporting.test_first_use import lab, registration, register  # noqa: F401
from apps.owner_reporting.test_service import prepare, record
from first_use_window import Window
from apps.owner_reporting.first_use_worker import Worker
from apps.owner_reporting.held_handoff import Review

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def session(lab, registration, tmp_path, monkeypatch):
    target, _, _, previous = registration
    previous.registration.close()
    monitor = dict(release=target.release, target=target.reference, checked=int(time.time()), hold=False)
    window = Window(target, monitor.copy)
    ticket = window.claim()
    snapshot = window.snapshot()
    review = Review(target.reference, snapshot["binding"], snapshot["until"], lab.policy.pin)

    def read(location):
        assert location == first_use.AUTHORITY
        return window.snapshot()

    monkeypatch.setattr(runtime, "read_snapshot", read)
    worker = Worker(target, ticket, tmp_path, window.close)
    csrf = ""

    def request(action="", data=None, status=200):
        raw = json.dumps(data).encode() if data else b""
        env = {"wsgi.input": BytesIO(raw), "wsgi.multithread": False, "wsgi.multiprocess": False,
               "PATH_INFO": PATH + ("/" + action if action else ""), "CONTENT_LENGTH": str(len(raw)),
               "HTTP_X_FORWARDED_PROTO": "https", "HTTP_HOST": "tcareerjobs.com",
               "HTTP_ORIGIN": first_use.ORIGIN, "HTTP_COOKIE": "__Host-pair=" + ticket,
               "HTTP_X_CSRFTOKEN": csrf, "REQUEST_METHOD": "POST" if action else "GET",
               "CONTENT_TYPE": "application/json"}
        results = []
        body, = worker(env, lambda code, fields: results.append((int(code[:3]), dict(fields))))
        (code, headers), = results
        assert code == status and headers["Cache-Control"] == "no-store"
        if code == 403:
            assert headers["Content-Type"] == "application/json" and body == b"{}"
            assert headers["X-Content-Type-Options"] == "nosniff"
        assert "Set-Cookie" not in headers and ticket.encode() not in body and review.pin.encode() not in body
        return json.loads(body) if body and action else body

    csrf = re.search(rb'pair-csrf" content="([0-9a-f]{64})"', request())[1].decode()
    try:
        yield window, worker, monitor, review, request
    finally:
        worker.close()


@pytest.mark.parametrize("role,subject", [
    ("student", "New student registration"), ("instructor", "New instructor registration"),
    ("recruiter", "New organisation registration"),
])
def test_single_review_then_separate_enrollment(session, lab, mailoutbox, role, subject):
    window, worker, _, review, request = session
    with pytest.raises(PermissionError):
        window.claim()
    register(lab, request)
    assert worker.pending_pin() == review.pin
    request("begin", {"step": 0}, 403)
    held = window.finish(worker, review)
    with pytest.raises(ValueError):
        enrollment_startup.configuration(json.dumps(held).encode())
    with pytest.raises(PermissionError):
        window.finish(worker, review)
    assert not Decision.objects.exists() and not Seat.objects.get().activated
    assert runtime.policy_from(held["policy"], lab.policy.client_id.encode()).pin == lab.policy.pin

    # This pre-admitted, independent fixture uses simulated GitHub, VPS and inbox proofs.
    assert service.complete(**prepare(lab, "enroll")) is None
    lab.handle = service.complete(**prepare(lab, "login"))
    before = record(role)
    with pytest.raises(PermissionDenied):
        prepare(lab, "on:" + role)
    service.complete(**prepare(lab, "mailbox"))
    verified_only = record(role)
    service.complete(**prepare(lab, "on:" + role))
    after = record(role)
    service.logout(lab.handle)
    unselected = [record(other) for other in ("student", "instructor", "recruiter") if other != role]
    for event in (before, verified_only, *unselected):
        with pytest.raises(PermissionDenied):
            service.reserve_notice(event)
    assert service.reserve_notice(after) == (lab.policy.gmail, subject)
    with pytest.raises(PermissionDenied):
        service.reserve_notice(after)
    assert not mailoutbox


def test_cancel_is_terminal(session):
    window, _, _, _, request = session
    assert request("cancel", {"step": 0}) == {"cancelled": True}
    with pytest.raises(PermissionError):
        window.snapshot()
    request("begin", {"step": 0}, 403)


def test_review_race(session, lab, monkeypatch):
    window, worker, _, review, request = session
    register(lab, request)
    collect = worker.collect
    entered, resume = Event(), Event()

    def pause(approval):
        entered.set()
        assert resume.wait(5)
        return collect(approval)

    monkeypatch.setattr(worker, "collect", pause)
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(window.finish, worker, review)
        try:
            assert entered.wait(5)
            with pytest.raises(PermissionError):
                window.finish(worker, review)
        finally:
            resume.set()
        assert first.result(timeout=5)["hold"] is True
    with pytest.raises(PermissionError):
        worker.pending_pin()


def test_monitor_does_not_renew(session, monkeypatch):
    window, _, monitor, _, _ = session
    start = monitor["checked"]
    clock = time.monotonic()
    deadline = window.snapshot()["until"]
    for elapsed in (20, 29, 30):
        monkeypatch.setattr(time, "time", lambda: start + elapsed)
        monkeypatch.setattr(time, "monotonic", lambda: clock + elapsed)
        if elapsed < 30:
            snapshot = window.snapshot()
            assert snapshot["checked"] == start and snapshot["until"] == deadline
        else:
            with pytest.raises(PermissionError):
                window.snapshot()
    monitor["checked"] = start + 30
    with pytest.raises(PermissionError):
        window.snapshot()


def test_fresh_observations_do_not_extend_window(session, monkeypatch):
    window, _, monitor, _, _ = session
    start, clock = monitor["checked"], time.monotonic()
    deadline = window.snapshot()["until"]
    for elapsed in range(20, 601, 20):
        monitor["checked"] = start + elapsed
        monkeypatch.setattr(time, "time", lambda: start + elapsed)
        monkeypatch.setattr(time, "monotonic", lambda: clock + elapsed)
        if elapsed < 600:
            assert window.snapshot()["until"] == deadline
        else:
            with pytest.raises(PermissionError):
                window.snapshot()


@pytest.mark.parametrize("fault", ["hold", "release", "target", "stale", "future", "shape", "clock"])
def test_transient_drift_closes_window(session, fault, monkeypatch):
    window, _, monitor, _, request = session
    original = monitor.copy()
    if fault == "clock":
        monkeypatch.setattr(time, "monotonic", lambda: window._deadline)
    elif fault in ("stale", "future"):
        monitor["checked"] += -31 if fault == "stale" else 90
    else:
        monitor[fault] = True
    request("begin", {"step": 0}, 403)
    monitor.clear()
    monitor.update(original)
    with pytest.raises(PermissionError):
        window.snapshot()
    request("begin", {"step": 0}, 403)


@pytest.mark.parametrize("fault", ["withdraw", "pin", "enable", "target", "extra", "replace"])
def test_last_moment_changes(session, lab, fault, monkeypatch, mailoutbox):
    window, worker, _, review, request = session
    register(lab, request)
    collect = worker.collect

    def altered(approval):
        result = collect(approval)
        if fault == "withdraw":
            window.close()
        if fault == "enable":
            result["enabled"] = True
        if fault == "target":
            result["policy"]["gmail"] = "differentfixture@gmail.com"
        if fault == "extra":
            result["delivery"] = True
        if fault == "replace":
            result["release"] = "b"*40
        return result

    monkeypatch.setattr(worker, "collect", altered)
    if fault == "pin":
        review = replace(review, pin="0"*64)
    with pytest.raises(PermissionError):
        window.finish(worker, review)
    with pytest.raises(PermissionError):
        window.snapshot()
    assert not mailoutbox and not Decision.objects.exists() and not Seat.objects.get().activated
