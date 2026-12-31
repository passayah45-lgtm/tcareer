"""Synthetic registrations only. No activation, database writes by the supervisor or SMTP."""
from dataclasses import replace
import json

import pytest
from django.core.exceptions import PermissionDenied
from apps.owner_reporting import enrollment_startup, first_use, service
from apps.owner_reporting.models import Decision, Registration, Seat
from apps.owner_reporting.test_first_use import lab, registration, register  # noqa: F401
from apps.owner_reporting.test_service import record
from apps.owner_reporting.held_handoff import Review, collect_held

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def finished(lab, registration):
    target, state, request, page = registration
    review = Review(target.reference, state["binding"], state["until"], lab.policy.pin)
    register(lab, request)
    return page, review, state


def closed(page, mailoutbox):
    with pytest.raises(PermissionError):
        page.take_candidate()
    assert not mailoutbox and not Decision.objects.exists()
    assert not Seat.objects.filter(activated__isnull=False).exists()
    assert not Seat.objects.filter(mailbox_until__isnull=False).exists()


def test_held_only(finished, mailoutbox):
    page, review, _ = finished
    doc = collect_held(page, review)
    assert doc["enabled"] is False and doc["hold"] is True and doc["pin"] == review.pin
    with pytest.raises(ValueError):
        enrollment_startup.configuration(json.dumps(doc).encode())
    closed(page, mailoutbox)


def test_held_pair_cannot_open_dashboard_or_enable_alerts(finished, lab, mailoutbox):
    page, review, _ = finished
    collect_held(page, review)
    before = Seat.objects.values().get()
    assert before["policy"] == review.pin and not before["session"] and not before["choices"]
    with pytest.raises(PermissionDenied):
        service.dashboard(lab.browser)
    for action in ("login", "mailbox", "on:student", "on:instructor", "on:recruiter"):
        with pytest.raises(PermissionDenied):
            service.begin(action, lab.browser, handle=None if action == "login" else lab.browser)
    for role in ("student", "instructor", "recruiter"):
        with pytest.raises(PermissionDenied):
            record(role)
    assert not Registration.objects.exists() and Seat.objects.values().get() == before
    closed(page, mailoutbox)


@pytest.mark.parametrize("field", ["target", "binding", "until", "pin"])
def test_wrong_review_consumes_page(finished, field, mailoutbox):
    page, review, _ = finished
    wrong = replace(review, **{field: review.until - 1 if field == "until" else "0"*64})
    with pytest.raises(PermissionError):
        collect_held(page, wrong)
    closed(page, mailoutbox)


@pytest.mark.parametrize("field,value", [
    ("hold", True), ("hold", 0), ("purpose", "reporting"), ("checked", 0),
    ("until", 0), ("binding", "a"*64), ("target", "b"*64), ("unexpected", True),
])
def test_revocation_during_handoff(finished, field, value, monkeypatch, mailoutbox):
    page, review, state = finished
    prepare = first_use.held_inputs

    def change(*args):
        doc = prepare(*args)
        state[field] = value
        return doc

    monkeypatch.setattr(first_use, "held_inputs", change)
    with pytest.raises(PermissionError):
        collect_held(page, review)
    closed(page, mailoutbox)
