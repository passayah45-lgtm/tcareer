"""Startup policy only. No database access, live accounts or SMTP."""
import runpy
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.core.exceptions import ImproperlyConfigured

from apps.notifications import founder
from config.settings import base

KEY = "OWNER_REGISTRATION_SOURCE_PIN"
PIN = "a1" * 32


def load(monkeypatch, pin=None, **overrides):
    monkeypatch.delenv(KEY, raising=False)
    if pin is not None:
        monkeypatch.setenv(KEY, pin)
    values = {
        "FOUNDER_CONTROLLED_ACCOUNTS": "{}",
        "FOUNDER_REGISTRATION_VERIFY_KEY": "",
        "FOUNDER_REGISTRATION_GRANT_ID": "",
        "FOUNDER_ALERT_USER_ID": "",
        "FOUNDER_ALERT_EMAIL": "",
    }
    for name, value in (values | overrides).items():
        monkeypatch.setenv(name, value)
    with patch("environ.Env.read_env"):
        return runpy.run_path(base.__file__)


@pytest.mark.parametrize("pin", [None, ""])
def test_source_defaults_off(monkeypatch, pin):
    assert load(monkeypatch, pin)[KEY] == ""


@pytest.mark.parametrize("pin", [PIN.upper(), PIN[:-1], PIN + "0", PIN + "\n", "$SECRET_KEY", " "])
def test_bad_source_never_falls_back(monkeypatch, pin):
    with pytest.raises(ImproperlyConfigured, match="source policy"):
        load(monkeypatch, pin)


@pytest.mark.parametrize("conflict", [{"FOUNDER_CONTROLLED_ACCOUNTS": " "},
                                      {"FOUNDER_REGISTRATION_VERIFY_KEY": PIN},
                                      {"FOUNDER_REGISTRATION_GRANT_ID": "other"}])
def test_exclusive_source(monkeypatch, conflict):
    with pytest.raises(ImproperlyConfigured, match="exclusive source"):
        load(monkeypatch, PIN, **conflict)


def test_source_cannot_override_hold(monkeypatch, settings):
    config = load(monkeypatch, PIN)
    assert config[KEY] == PIN
    assert "founder-operational-alerts" not in config["CELERY_BEAT_SCHEDULE"]
    settings.OWNER_REGISTRATION_SOURCE_PIN = config[KEY]
    settings.CORE_PRIVILEGE_HOLD = True
    account = SimpleNamespace(role="student", pk=2, is_staff=False, is_superuser=False,
                              is_active=True)
    connection = SimpleNamespace(in_atomic_block=True)
    with patch.object(founder, "controlled_accounts", return_value={1}), \
            patch.object(founder, "registration_route") as fallback, \
            patch.object(founder, "OwnerRegistrationEvent") as event, \
            patch.object(founder.transaction, "get_connection", return_value=connection):
        founder.registration(account, "email")
        founder.registration(account, "Google")
        fallback.assert_not_called()
        event.objects.get_or_create.assert_not_called()
