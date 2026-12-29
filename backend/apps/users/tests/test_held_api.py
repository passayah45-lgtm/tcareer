"""Production contracts with generated keys, private SQLite and disposable users."""
import importlib.util
from pathlib import Path
import secrets
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from unittest.mock import patch

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ed25519, rsa
from django.urls import reverse
from rest_framework.test import APIClient

from apps.users import held_api
from apps.users.models import HeldEnrollment
from apps.users.session_security import SessionRefreshToken
from apps.users.tests.factories import UserFactory
from apps.users.tests.test_held_enrollment import Case, Device, ORIGIN
from apps.users.tests.test_issuer_host import synthetic_release

pytestmark = pytest.mark.django_db(transaction=True)
source = Path(__file__).resolve().parents[4] / "tools/security/enrollment_issuer.py"
spec = importlib.util.spec_from_file_location("enrollment_issuer", source)
authority = importlib.util.module_from_spec(spec)
spec.loader.exec_module(authority)


@pytest.fixture
def flow(settings, tmp_path):
    c = Case(settings)
    c.signer = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    c.policy.update(socket="/run/tcareer-enrollment/issuer.sock", public_key=c.signer.public_key())
    c.ledger = tmp_path / "control.sqlite3"
    with closing(sqlite3.connect(c.ledger)) as db, db:
        db.executescript(authority.SCHEMA)
        db.execute("INSERT INTO custody VALUES (?,?,0,0)", (str(c.user.pk), c.policy["binding"]))
    c.keys = {k: ed25519.Ed25519PrivateKey.generate() for k in authority.FACTORS}
    release = synthetic_release()
    c.issuer = authority.Issuer(
        running=release["running"]["digest"], fallback=release["fallback"]["digest"],
        owner=str(c.user.pk), binding=c.policy["binding"], origin=ORIGIN,
        issuer=c.policy["issuer"], signing_key=c.signer, ledger=c.ledger,
        observers={k: v.public_key() for k, v in c.keys.items()})
    settings.ALLOWED_HOSTS = ["tcareerjobs.com", "testserver"]
    c.client = APIClient(enforce_csrf_checks=True)
    c.client.cookies[settings.AUTH_REFRESH_COOKIE_NAME] = str(c.refresh)
    csrf = secrets.token_hex(16)
    c.client.cookies[settings.AUTH_CSRF_COOKIE_NAME] = csrf
    c.headers = dict(HTTP_HOST="tcareerjobs.com", HTTP_ORIGIN=ORIGIN, HTTP_SEC_FETCH_SITE="same-origin",
                     HTTP_X_CSRFTOKEN=csrf, HTTP_AUTHORIZATION="Bearer " + str(c.refresh.access_token))
    c.url = reverse("users:held-enrollment")
    c.begin_data = {"action": "begin", "password": c.password}
    c.context = dict(sub=str(c.user.pk), sid=c.refresh["sid"], origin=ORIGIN, binding=c.policy["binding"],
                     action="begin", version=0, nonce=secrets.token_urlsafe(32))
    return c


def observations(flow, context):
    stamp = int(time.time())
    checks = {"vps": dict(release=synthetic_release(), external_next_version=context["version"]),
              "contact": dict(recovery_bound=True, disputed=False)}
    return {name: jwt.encode(dict(context, **checks.get(name, {}), iss=name, aud=authority.AUDIENCE + ":evidence",
                                  verified=True, user_verified=True, phishing_resistant=True,
                                  auth_time=stamp, iat=stamp, exp=stamp+60), key, algorithm="EdDSA")
            for name, key in flow.keys.items()}


def post(flow, data=None):
    return flow.client.post(flow.url, flow.begin_data if data is None else data,
                            secure=True, format="json", **flow.headers)


def test_enrollment_does_not_grant_administration(flow):
    def exchange(context):
        assert set(context) == set(flow.context)
        return flow.issuer.issue(context, observations(flow, context))

    with patch.object(held_api, "exchange", exchange):
        assert post(flow, {"action": "status"}).json() == {"result": "begin"}
        assert not HeldEnrollment.objects.exists()
        result = post(flow)
        assert result.status_code == 200
        assert "no-store" in result["Cache-Control"]
        assert post(flow, {"action": "status"}).json() == {"result": "pending"}
        device = Device()
        response = device.reply(result.json()["result"])
        result = post(flow, {"action": "register", "response": response})
        assert result.status_code == 200
        response = device.reply(result.json()["result"])
        assert post(flow, {"action": "prove", "response": response}).status_code == 200
    assert flow.state()["version"] == 3
    assert flow.client.get(reverse("platform-management-dashboard"), secure=True,
                           **flow.headers).status_code == 403


@pytest.mark.parametrize("condition", ["disabled", "wrong_owner", "hold_off", "cross_origin",
                                        "no_cookie", "wrong_family", "no_csrf", "untrusted_proof"])
def test_denied_before_issuer(flow, settings, condition):
    if condition == "disabled":
        settings.HELD_MFA_POLICY = None
    if condition == "wrong_owner":
        user = UserFactory(role="super_admin", is_staff=True, is_superuser=True,
                           is_verified=True, is_email_verified=True)
        refresh = SessionRefreshToken.for_user(user)
        flow.headers["HTTP_AUTHORIZATION"] = "Bearer " + str(refresh.access_token)
        flow.client.cookies[settings.AUTH_REFRESH_COOKIE_NAME] = str(refresh)
    if condition == "hold_off":
        settings.CORE_PRIVILEGE_HOLD = False
    if condition == "cross_origin":
        flow.headers["HTTP_ORIGIN"] = "https://tcareer-check.localhost"
    if condition == "no_cookie":
        flow.client.cookies.clear()
    if condition == "wrong_family":
        flow.client.cookies[settings.AUTH_REFRESH_COOKIE_NAME] = str(SessionRefreshToken.for_user(flow.user))
    if condition == "no_csrf":
        del flow.headers["HTTP_X_CSRFTOKEN"]
    if condition == "untrusted_proof":
        flow.begin_data["proof"] = "not a control receipt"
    with patch.object(held_api, "exchange") as gateway:
        result = post(flow)
    assert result.status_code == 403 and "no-store" in result["Cache-Control"]
    gateway.assert_not_called()
    assert not HeldEnrollment.objects.exists()


def test_issuer_unavailable(flow):
    with patch.object(held_api, "exchange", side_effect=OSError("private error")):
        result = post(flow)
    assert result.status_code == 503 and "private" not in result.content.decode()
    assert not HeldEnrollment.objects.exists()


@pytest.mark.parametrize("missing", authority.FACTORS)
def test_every_observer_required(flow, missing):
    signed = observations(flow, flow.context)
    del signed[missing]
    with pytest.raises(ValueError):
        flow.issuer.issue(flow.context, signed)


def test_changed_challenge_and_repeat_after_restore(flow):
    context = flow.context
    changed = dict(context, nonce=secrets.token_urlsafe(32))
    with pytest.raises(ValueError):
        flow.issuer.issue(changed, observations(flow, context))
    flow.issuer.issue(context, observations(flow, context))
    with pytest.raises(ValueError):
        flow.issuer.issue(changed, observations(flow, changed))
    with closing(sqlite3.connect(flow.ledger)) as db:
        assert db.execute("SELECT count(*) FROM issued").fetchone()[0] == 1


def test_parallel_issuer_attempts(flow):
    signed = observations(flow, flow.context)

    def attempt():
        try:
            flow.issuer.issue(flow.context, signed)
            return True
        except ValueError:
            return False

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = [executor.submit(attempt) for _ in range(2)]
        assert sum(r.result(timeout=10) for r in results) == 1
