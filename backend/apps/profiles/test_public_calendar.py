from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest
from django.core.cache.backends.locmem import LocMemCache
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework.throttling import AnonRateThrottle, SimpleRateThrottle, UserRateThrottle

from apps.profiles.public_calendar import PublicAvailability
from apps.profiles.test_teaching_calendar import calendar_offer_fixture, write  # noqa: F401

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def isolated_visitor_quota(monkeypatch):
    monkeypatch.setattr(SimpleRateThrottle, "cache", LocMemCache(str(uuid4()), {}))


def test_public_schedule_throttle_returns_safe_retry(offer, monkeypatch):
    # Isolate this anonymous visitor without changing application throttle settings.
    monkeypatch.setattr(AnonRateThrottle, "rate", "1/min", raising=False)
    ident = "192.0.2.47"
    c = APIClient()
    assert c.get(url(offer.pk), REMOTE_ADDR=ident).status_code == 200
    limited = c.get(url(offer.pk), REMOTE_ADDR=ident)
    assert limited.status_code == 429 and limited.json()["data"] is None
    assert "Please wait" in limited.json()["errors"]["detail"]


def url(pk):
    return f"/api/v1/english/teachers/{pk}/availability/"


def test_anonymous_week_local_dates_and_exact_contract(offer, monkeypatch):
    now = datetime(2026, 11, 16, 0, tzinfo=UTC)
    monkeypatch.setattr(timezone, "now", lambda: now)
    # Monday evening belongs to Tuesday in India; a short window cannot fit a trial.
    write(
        offer,
        weekly={0: [(540, 550), (1380, 1440)], 1: [(1380, 1440)]},
        overrides={date(2026, 11, 17): []},
        notice_hours=1,
    )
    client = APIClient()
    res = client.get(url(offer.pk), {"timezone": "Asia/Kolkata"})
    assert res.status_code == 200 and "no-store" in res["Cache-Control"]
    week = res.json()["data"]
    assert (
        set(week) == {"trial", "days", "has_next", "terms"}
        and week["trial"] == "free"
        and week["has_next"]
    )
    assert len(week["days"]) == 7
    assert len(week["terms"]) == 64
    assert all(set(d) == {"date", "slots"} for d in week["days"])
    tue = week["days"][1]
    assert tue == {
        "date": "2026-11-17",
        "slots": [
            {"start": "2026-11-16T23:00:00Z", "end": "2026-11-16T23:30:00Z"},
            {"start": "2026-11-16T23:30:00Z", "end": "2026-11-17T00:00:00Z"},
        ],
    }
    assert sum(len(d["slots"]) for d in week["days"]) == 2
    last = client.get(url(offer.pk), {"week": 4}).json()["data"]
    assert not last["has_next"] and last["days"][-1]["date"] == "2026-12-16"
    assert all(
        datetime.fromisoformat(s["start"]) <= now + timedelta(days=30)
        for d in last["days"]
        for s in d["slots"]
    )
    for params in (
        {"week": 5},
        {"week": -1},
        {"timezone": "Invalid/City"},
        {"instructor_id": "other"},
        {"days": 100},
    ):
        assert client.get(url(offer.pk), params).status_code == 400
    for method in ("post", "put", "delete"):
        assert getattr(client, method)(url(offer.pk)).status_code == 405
    assert {AnonRateThrottle, UserRateThrottle} <= set(PublicAvailability.throttle_classes)


@pytest.mark.parametrize(
    "state",
    [
        "draft",
        "approved",
        "pending",
        "rejected",
        "opted_out",
        "suspended",
        "expired",
        "disabled_user",
    ],
)
def test_hidden_indistinguishable_from_unknown(offer, state):
    write(offer)
    if state == "opted_out":
        offer.opted_in = False
        offer.save()
    elif state == "disabled_user":
        owner = offer.instructor.user
        owner.is_active = False
        owner.save()
    elif state in ("suspended", "pending", "expired"):
        instructor = offer.instructor
        if state != "expired":
            instructor.verification_status = state
        else:
            instructor.verified_until = timezone.localdate() - timedelta(days=1)
        instructor.save()
    else:
        offer.state = state
        offer.save()
    c = APIClient()
    hidden, missing = c.get(url(offer.pk)), c.get(url(uuid4()))
    assert hidden.status_code == missing.status_code == 404 and hidden.json() == missing.json()


def test_empty_and_paid_do_not_disclose_calendar(offer):
    c = APIClient()
    empty = c.get(url(offer.pk)).json()["data"]
    assert len(empty["days"]) == 7 and not any(d["slots"] for d in empty["days"])
    write(offer)
    offer.price = 12
    offer.save()
    assert c.get(url(offer.pk)).json()["data"] == {"trial": "paid", "days": [], "has_next": False}
    assert c.get("/api/v1/english/teaching-calendar/").status_code == 401


def test_public_minimum_notice_and_dst_fold(offer, monkeypatch):
    now = datetime(2026, 11, 1, 4, tzinfo=UTC)
    monkeypatch.setattr(timezone, "now", lambda: now)
    write(offer, zone="America/New_York", weekly={6: [(0, 240)]}, notice_hours=1)
    day = APIClient().get(url(offer.pk), {"timezone": "America/New_York"}).json()["data"]["days"][0]
    assert day["date"] == "2026-11-01"
    assert [s["start"][11:16] for s in day["slots"]] == ["07:00", "07:30", "08:00", "08:30"]
