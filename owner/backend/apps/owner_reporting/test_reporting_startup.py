"""Offline startup guards. Never read a real service credential or authority."""
from contextlib import contextmanager
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from apps.owner_reporting import reporting_startup as startup


class ReportingStartupTests(unittest.TestCase):
    def test_only_the_two_reporting_inputs(self):
        storage = startup.github_storage
        expected = ["tcareer-owner.runtime", storage.CLIENT]
        env = {"CREDENTIALS_DIRECTORY": storage.RUNTIME}
        with patch.dict(startup.os.environ, env), patch.object(startup.os, "listdir") as files, \
                patch.object(storage, "runtime_inputs") as read:
            for names in ([], expected[:1], expected + [storage.NAME], expected + ["other"]):
                files.return_value = names
                with self.subTest(names=names), self.assertRaises(ValueError):
                    startup.inputs()
            read.assert_not_called()
            files.return_value = expected
            self.assertIs(startup.inputs(), read.return_value)
            read.assert_called_once_with()

    def test_wrong_service_rejected_before_read(self):
        with patch.dict(startup.os.environ, {"CREDENTIALS_DIRECTORY": startup.github_storage.DIRECTORY}), \
                patch.object(startup.os, "listdir") as files, self.assertRaises(ValueError):
            startup.inputs()
        files.assert_not_called()

    def test_only_current_reporting_authority(self):
        now = 10000
        state = dict(checked=now, until=now+60, binding="b"*64, policy="a"*64,
                     release="d"*40, purpose="pair-reporting", hold=False)
        authority = startup.ReportingAuthority(state["release"])
        with patch.object(startup.runtime, "current") as current, \
                patch.object(startup.runtime, "time") as clock:
            clock.time.return_value = now
            for purpose in ("pair-reporting", "reporting"):
                current.return_value = dict(state, purpose=purpose)
                self.assertTrue(authority.allows(state["policy"]))
            for change in (dict(purpose="pair-enrollment"), dict(purpose="enrollment"),
                           dict(hold=True), dict(checked=now-30), dict(until=now),
                           dict(release="e"*40), dict(policy="f"*64)):
                current.return_value = dict(state, **change)
                with self.subTest(change=change):
                    self.assertFalse(authority.allows(state["policy"]))

    def test_no_embedded_credentials_or_implicit_activation(self):
        cfg = dict(release="d"*40, pin="a"*64, policy={}, enabled=True, hold=False, secret_key="a"*64)
        raw = json.dumps(cfg).encode()
        self.assertEqual(startup.configuration(raw), cfg)
        with self.assertRaises(ValueError):
            startup.configuration(b'{"hold":true,' + raw[1:])
        for change in (dict(policy={"credentials": []}), dict(hold=0), dict(enabled=1),
                       dict(hold=True), dict(enabled=False), dict(pin=""), dict(notices=True)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                startup.configuration(json.dumps(dict(cfg, **change)).encode())


@contextmanager
def isolated_factory():
    from apps.owner_reporting import credential_pair

    cfg = dict(release="d"*40, pin="a"*64, policy={}, enabled=True, hold=False, secret_key="b"*64)
    grant = dict(release=cfg["release"], policy=cfg["pin"], binding="c"*64, purpose="pair-reporting",
                 checked=10000, until=10100, hold=False)
    settings = SimpleNamespace(configured=False)
    settings.configure = lambda **values: vars(settings).update(values, configured=True)
    with (
        patch.dict(startup.os.environ, {}, clear=True),
        patch("django.conf.settings", settings),
        patch("django.setup"),
        patch("django.core.handlers.wsgi.WSGIHandler"),
        patch.object(startup, "inputs", return_value=(json.dumps(cfg).encode(), b"test-client-00000001")),
        patch.object(startup.runtime, "current", return_value=grant),
        patch.object(startup.runtime, "time") as clock,
        patch.object(credential_pair, "restore_policy") as restore,
        patch.object(startup.github_storage, "read_credential", side_effect=AssertionError("OAuth read")),
    ):
        clock.time.return_value = grant["checked"]
        yield settings, grant, restore


class ReportingFactoryTests(unittest.TestCase):
    def test_startup_requires_pairing_before_reading_credentials(self):
        with isolated_factory() as (settings, grant, restore):
            grant["purpose"] = "reporting"
            with self.assertRaises(ValueError):
                startup.create()
            restore.assert_not_called()
            self.assertFalse(settings.configured)

    def test_replaced_authority_keeps_reporting_closed(self):
        with isolated_factory() as (settings, grant, restore):
            restore.side_effect = lambda *_: grant.update(binding="f"*64)
            with self.assertRaises(ValueError):
                startup.create()
            restore.assert_called_once()
            self.assertTrue(settings.CORE_PRIVILEGE_HOLD)
            self.assertFalse(settings.OWNER_REPORTING_ENABLED)
            self.assertFalse(hasattr(settings, "OWNER_REPORTING_POLICY"))

    def test_reporting_startup_does_not_authorize_enrollment_or_delivery(self):
        with isolated_factory() as (settings, grant, restore):
            self.assertTrue(callable(startup.create()))
            restore.assert_called_once()
            self.assertEqual(restore.call_args.args[1:], (grant["policy"], {}, b"test-client-00000001"))
            self.assertIs(settings.OWNER_REPORTING_POLICY, restore.return_value)
            self.assertTrue(settings.OWNER_REPORTING_ENABLED)
            self.assertIsNone(settings.OWNER_ENROLLMENT_ADMISSION)
            self.assertFalse(settings.OWNER_REGISTRATION_DELIVERY)
            self.assertFalse(hasattr(settings, "OWNER_REGISTRATION_HANDOFF"))
