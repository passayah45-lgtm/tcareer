from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.db import close_old_connections, connections
from rest_framework.test import APIClient

from apps.audit.models import AuditLog
from apps.profiles.calendar_models import TeachingCalendar
from apps.profiles.test_teaching_calendar import calendar_offer_fixture  # noqa: F401
from apps.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db
URL = "/api/v1/english/teaching-calendar/"


def client(user):
    result = APIClient()
    result.force_authenticate(user)
    return result


def payload(c):
    return {**c.get(URL).json()["data"], "timezone_confirmed": False}


@pytest.mark.parametrize("submitted", [None, 2, 30, 90])
def test_owner_cannot_control_platform_horizon(offer, submitted):
    c = client(offer.instructor.user)
    body = payload(c)
    del body["horizon_days"]
    if submitted is not None:
        body["horizon_days"] = submitted
    response = c.put(URL, body, format="json")
    assert response.status_code == 200 and response.json()["data"]["horizon_days"] == 30
    cal = TeachingCalendar.objects.get()
    assert cal.horizon_days == 30
    assert AuditLog.objects.get(target_id=str(cal.pk)).metadata["horizon_days"] == 30
    invalid = {**payload(c), "horizon_days": 90, "notice_hours": 721}
    assert c.put(URL, invalid, format="json").status_code == 400
    assert TeachingCalendar.objects.get().revision == 1


def test_pilot_defaults_only_apply_before_first_save(offer):
    c = client(offer.instructor.user)
    fresh = payload(c)
    assert (fresh["notice_hours"], fresh["horizon_days"], fresh["cutoff_hours"]) == (24, 30, 24)
    assert not TeachingCalendar.objects.exists()
    assert (
        c.put(
            URL,
            {**fresh, "notice_hours": 0, "timezone": "Asia/Calcutta", "timezone_confirmed": True},
            format="json",
        ).status_code
        == 200
    )
    saved = payload(c)
    assert saved["notice_hours"] == 0 and saved["timezone"] == "Asia/Calcutta"
    assert c.put(URL, {**saved, "cutoff_hours": 12}, format="json").status_code == 200
    record = TeachingCalendar.objects.get()
    assert (record.notice_hours, record.timezone, record.cutoff_hours) == (0, "Asia/Calcutta", 24)


@pytest.mark.parametrize("historical", [0, 12, 1000])
def test_schedule_edits_preserve_legacy_cutoff(offer, historical):
    c = client(offer.instructor.user)
    first = c.put(URL, {**payload(c), "cutoff_hours": 1}, format="json")
    assert first.status_code == 200 and first.json()["data"]["cutoff_hours"] == 24
    cal = TeachingCalendar.objects.get()
    # Reproduce records saved under older versions, including a longer advance horizon.
    TeachingCalendar.objects.filter(pk=cal.pk).update(cutoff_hours=historical, horizon_days=90)
    for legacy_client in (False, True):
        request = payload(c)
        del request["cutoff_hours"]
        if legacy_client:
            request["cutoff_hours"] = 7
        request.update(weekly=[[[540, 600]]] + [[]] * 6, notice_hours=3, active=True)
        response = c.put(URL, request, format="json")
        assert response.status_code == 200
        actual = c.get(URL).json()["data"]
        assert actual == response.json()["data"]
        assert actual["weekly"] == request["weekly"]
        assert (actual["cutoff_hours"], actual["notice_hours"], actual["horizon_days"]) == (
            historical,
            3,
            30,
        )
        cal.refresh_from_db()
        assert cal.cutoff_hours == historical
        assert (
            AuditLog.objects.filter(target_id=str(cal.pk))
            .latest("created_at")
            .metadata["cutoff_hours"]
            == historical
        )


def test_first_save_reload_audit_and_stale(offer):
    c = client(offer.instructor.user)
    draft = payload(c)
    assert not TeachingCalendar.objects.exists()
    token = draft.pop("edit_token")
    assert c.put(URL, draft, format="json").status_code == 400
    draft.update(
        edit_token=token,
        weekly=[[[540, 600], [600, 660]], [], [], [], [], [], [[1380, 60]]],
        overrides=[{"date": "2030-07-01", "windows": []}],
        active=True,
    )
    result = c.put(URL, draft, format="json")
    assert result.status_code == 200
    saved = result.json()["data"]
    assert saved == c.get(URL).json()["data"] and token != saved["edit_token"]
    assert saved["weekly"][0] == [[0, 60], [540, 600], [600, 660]]
    assert saved["weekly"][6] == [[1380, 1440]] and saved["overrides"] == draft["overrides"]
    assert c.put(URL, draft, format="json").status_code == 409
    assert AuditLog.objects.filter(action="english_calendar_updated").count() == 1
    offer.refresh_from_db()
    assert offer.state == "published" and offer.price == 0


def test_validation_and_zone_confirmation(offer):
    c = client(offer.instructor.user)
    base = payload(c)
    for changes in (
        {"instructor_id": str(offer.instructor_id)},
        {"timezone": "Africa/Guinea"},
        {"timezone": "Asia/Kolkata"},
        {"weekly": [[]]},
        {"notice_hours": 721},
        {"active": "false"},
        {"overrides": [{"date": "2030-01-01", "windows": []}] * 61},
        {"weekly": [[[1, 10], [9, 20]]] + [[]] * 6},
        {"weekly": [[[False, 20]]] + [[]] * 6},
    ):
        assert c.put(URL, {**base, **changes}, format="json").status_code == 400
    assert not TeachingCalendar.objects.exists()
    assert (
        c.put(
            URL, {**base, "timezone": "Asia/Kolkata", "timezone_confirmed": True}, format="json"
        ).status_code
        == 200
    )
    assert payload(c)["timezone"] == "Asia/Kolkata"


def test_privacy_and_eligibility(offer):
    c = client(offer.instructor.user)
    rules = {**payload(c), "weekly": [[[0, 1440]]] * 7, "active": True}
    other = client(UserFactory(role="instructor"))
    assert other.put(URL, rules, format="json").status_code == 409
    assert c.put(URL, rules, format="json").status_code == 200
    url = URL + "preview/"
    assert c.get(url).json()["data"]["slots"]
    for changes in ({"price": 12}, {"price": 0, "state": "draft"}):
        for k, v in changes.items():
            setattr(offer, k, v)
        offer.save()
        result = c.get(url).json()["data"]
        assert result["state"] == "ineligible" and result["slots"] == []
    for path in (URL, url):
        assert APIClient().get(path).status_code == 401
        assert client(UserFactory(role="student")).get(path).status_code == 403
    assert other.get(url).json()["data"]["slots"] == []
    assert c.get(url, {"days": 32}).status_code == 400
    assert c.get(url, {"start": "9999-12-31"}).status_code == 400


@pytest.mark.django_db(transaction=True)
def test_first_put_race(offer):
    user = offer.instructor.user
    data = payload(client(user))
    gate = Barrier(2)

    def writer(hours):
        close_old_connections()
        try:
            c = client(user)
            gate.wait(timeout=10)
            return c.put(URL, {**data, "notice_hours": hours}, format="json").status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(writer, [1, 2])) == [200, 409]
    assert TeachingCalendar.objects.get().revision == 1
