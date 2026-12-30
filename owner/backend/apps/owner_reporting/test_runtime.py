"""Reporting-only WSGI boundary, no live grant, network or mail."""
from dataclasses import asdict
from hashlib import sha256
import secrets
import time

import pytest

from apps.owner_reporting import runtime, proofs
from apps.owner_reporting.models import Seat, Decision
from apps.owner_reporting.test_service import lab  # noqa: F401
from apps.owner_reporting.test_enrollment import browser, advance, finish, post, START, CALLBACK  # noqa: F401

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def grant(lab, browser, settings, monkeypatch):
    token = runtime._grant.set(None)
    release = "b" * 40
    authority = runtime.Authority(release)
    conf = runtime.options(secrets.token_hex(32), authority)
    assert conf["CORE_PRIVILEGE_HOLD"] and not conf["OWNER_REGISTRATION_DELIVERY"]
    assert conf["INSTALLED_APPS"] == ["django.contrib.sessions", "apps.owner_reporting"]
    assert conf["EMAIL_BACKEND"].endswith(".dummy.EmailBackend")
    assert conf["OWNER_INBOX_VERIFIER"].authority is authority
    assert "OWNER_REGISTRATION_HANDOFF" not in conf
    settings.CACHES = {**settings.CACHES, "owner_limits": conf["CACHES"]["owner_limits"]}
    settings.OWNER_CURRENT_RELEASE = authority.allows
    settings.OWNER_ENROLLMENT_ADMISSION = authority.enrollment
    settings.OWNER_REPORTING_ADMISSION = authority.reporting
    session = browser.session
    secret = secrets.token_hex(32)
    session["owner_admission"] = secret
    session.save()
    now = int(time.time())
    state = dict(checked=now, until=now + 300, policy=lab.policy.pin, release=release,
                 hold=False, purpose="enrollment",
                 binding=sha256(f"tc-owner-v1:enrollment:{lab.policy.pin}:{secret}".encode()).hexdigest())
    monkeypatch.setattr(runtime, "current", lambda: state)
    try:
        yield state
    finally:
        runtime._grant.reset(token)


@pytest.mark.parametrize("fault", ["hold", "policy", "release", "purpose", "binding", "expired",
                                   "old", "future", "extra", "missing", "rate"])
def test_authority_refusals(grant, browser, fault, settings, lab, monkeypatch):
    if fault == "rate":
        monkeypatch.setattr(time, "time", lambda: grant["checked"])
        for _ in range(40):
            assert settings.OWNER_ENROLLMENT_ADMISSION(browser, lab.policy.pin)
    elif fault == "expired":
        grant["until"] = int(time.time())
    elif fault == "old":
        grant["checked"] -= 30
    elif fault == "future":
        grant["checked"] += 60
    elif fault == "hold":
        grant["hold"] = True
    elif fault == "missing":
        grant.clear()
    elif fault == "purpose":
        grant["purpose"] = "reporting"
    else:
        grant[fault] = "0" * len(grant.get(fault, "extra"))
    assert post(browser, START, {}).status_code == 403
    assert not Seat.objects.get().pending


@pytest.mark.parametrize("case", ["success", "hold", "replace", "revoke_failed"])
def test_release_rechecked_after_github(grant, browser, lab, monkeypatch, case):
    reference, query = advance(browser, lab)
    assert browser.get(CALLBACK, query, secure=True).status_code == 200
    transport = proofs.github_request
    calls = []
    def check(host, path, **kwargs):
        calls.append(path)
        if "revoke" in kwargs:
            if case == "hold":
                grant["hold"] = True
            if case == "replace":
                grant["binding"] = secrets.token_hex(32)
            if case == "revoke_failed":
                raise proofs.PermissionDenied
        return transport(host, path, **kwargs)
    monkeypatch.setattr(proofs, "github_request", check)
    response = finish(browser, reference)
    assert calls == ["/login/oauth/access_token", "/user", "/repositories/61",
                     f"/applications/{lab.policy.client_id}/token"]
    assert response.status_code == (200 if case == "success" else 403)
    assert bool(Seat.objects.get().activated) == (case == "success")
    assert Decision.objects.count() == int(case == "success")


def test_pin_and_client_binding(lab):
    values = asdict(lab.policy)
    values.update(deployment_key=lab.policy.deployment_key.hex(), receipt_key=lab.policy.receipt_key.hex(),
                  credentials=[item.hex() for item in lab.policy.credentials])
    assert runtime.policy_from(values, lab.policy.client_id.encode()).pin == lab.policy.pin
    with pytest.raises(ValueError):
        runtime.policy_from(values, b"x" * 20)
    with pytest.raises(ValueError):
        runtime.document(b'{"hold":true,"hold":false}')


@pytest.mark.parametrize("change", [
    {"HTTP_HOST": "elsewhere.invalid"}, {"wsgi.url_scheme": "http"}, {"PATH_INFO": "/admin/"},
    {"QUERY_STRING": "code=hidden"}, {"HTTP_AUTHORIZATION": "Bearer ignored"},
    {"HTTP_FORWARDED": "proto=https"}, {"SCRIPT_NAME": "/old"},
])
def test_socket_boundary(change):
    request = dict(HTTP_HOST=runtime.HOST, PATH_INFO="/owner/reporting/dashboard")
    request["wsgi.url_scheme"] = "https"
    result = []
    runtime.boundary(lambda *_: pytest.fail("request leaked"))(
        {**request, **change}, lambda status, _: result.append(status))
    assert result == ["403 Forbidden"]
