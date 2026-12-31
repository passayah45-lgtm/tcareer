"""First-use worker checks with synthetic inputs and no active service or mail."""
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.core.exceptions import PermissionDenied

from apps.owner_reporting import credential_pair, enrollment_startup as startup, proofs
from apps.owner_reporting.models import Seat


def test_only_enrollment_credentials():
    storage = startup.github_storage
    names = ["tcareer-owner.runtime", storage.CLIENT, storage.NAME]
    with patch.dict(startup.os.environ, {"CREDENTIALS_DIRECTORY": storage.RUNTIME}), \
            patch.object(startup.os, "listdir") as files, patch.object(storage, "runtime_inputs") as read:
        for invalid in ([], names[:2], names[1:], names + ["verification-smtp"]):
            files.return_value = invalid
            with pytest.raises(ValueError):
                startup.inputs()
        read.assert_not_called()
        files.return_value = names
        assert startup.inputs() is read.return_value
        startup.os.environ["CREDENTIALS_DIRECTORY"] = storage.DIRECTORY
        with pytest.raises(ValueError):
            startup.inputs()
        read.assert_called_once_with()


@pytest.fixture
def worker():
    cfg = dict(release="d"*40, pin="a"*64, policy={"credentials": ["01", "02"]},
               enabled=True, hold=False, secret_key="b"*64)
    grant = dict(release=cfg["release"], policy=cfg["pin"], binding="c"*64,
                 purpose="pair-enrollment", checked=10000, until=10100, hold=False)
    settings = SimpleNamespace(configured=False)
    settings.configure = lambda **values: vars(settings).update(values, configured=True)
    with (
        patch.dict(startup.os.environ, {}, clear=True),
        patch("django.conf.settings", settings),
        patch("django.setup"),
        patch("django.core.handlers.wsgi.WSGIHandler") as handler,
        patch("django.db.transaction.atomic"),
        patch("django.db.connection"),
        patch.object(startup, "inputs", return_value=(json.dumps(cfg).encode(), b"test-client-00000001")) as inputs,
        patch.object(startup.runtime, "current", return_value=grant),
        patch.object(startup.runtime, "time") as clock,
        patch.object(startup.runtime, "policy_from", return_value=SimpleNamespace(pin=cfg["pin"])) as policy,
        patch.object(credential_pair, "check_role") as role,
        patch.object(credential_pair, "capture_enrollment") as capture,
        patch.object(Seat.objects, "filter") as seats,
        patch.object(proofs, "github_secret") as secret,
    ):
        clock.time.return_value = grant["checked"]
        seats.return_value.exists.return_value = True
        yield SimpleNamespace(settings=settings, grant=grant, cfg=cfg, policy=policy, inputs=inputs,
                              role=role, seats=seats, secret=secret, handler=handler.return_value, capture=capture)


def test_reject_implicit_activation_and_unknown_fields(worker):
    for change in (dict(hold=0), dict(enabled=1), dict(hold=True), dict(enabled=False),
                   dict(pin=""), dict(policy={}), dict(delivery=True)):
        with pytest.raises(ValueError):
            startup.configuration(json.dumps(dict(worker.cfg, **change)).encode())
    with pytest.raises(ValueError):
        startup.configuration(b'{"hold":true,' + json.dumps(worker.cfg).encode()[1:])


def test_refuse_environment_overrides(worker):
    for name in ("OWNER_GITHUB_CLIENT_SECRET", "PGPASSWORD", "PGSERVICE", "PGHOSTADDR",
                 "PGOPTIONS", "PGPASSFILE", "DJANGO_SETTINGS_MODULE", "GUNICORN_CMD_ARGS"):
        with patch.dict(startup.os.environ, {name: "unused"}), pytest.raises(ValueError):
            startup.create()
    worker.inputs.assert_not_called()


def test_requires_current_enrollment_pairing_at_startup(worker):
    initial = worker.grant.copy()
    for change in (dict(purpose="pair-reporting"), dict(purpose="reporting"), dict(purpose="enrollment"),
                   dict(hold=True), dict(checked=9970), dict(until=10000), dict(policy="f"*64)):
        worker.grant.update(initial, **change)
        with pytest.raises(ValueError):
            startup.create()
        assert not worker.settings.configured
    worker.secret.assert_not_called()


def test_wrong_policy_refused_before_database_check(worker):
    worker.policy.return_value.pin = "f"*64
    with pytest.raises(ValueError):
        startup.create()
    worker.role.assert_not_called()
    worker.secret.assert_not_called()


def test_wrong_database_role_refused(worker):
    worker.role.side_effect = PermissionDenied
    with pytest.raises(PermissionDenied):
        startup.create()
    worker.seats.assert_not_called()
    worker.secret.assert_not_called()


def test_only_dormant_matching_seat(worker):
    worker.seats.return_value.exists.return_value = False
    with pytest.raises(ValueError):
        startup.create()
    worker.seats.assert_called_once_with(pk=1, policy=worker.cfg["pin"], activated__isnull=True,
                                         suspended=False, revision=0)
    worker.secret.assert_not_called()


def test_replaced_grant_keeps_service_closed(worker):
    worker.secret.side_effect = lambda _: worker.grant.update(binding="e"*64)
    with pytest.raises(ValueError):
        startup.create()
    assert worker.settings.CORE_PRIVILEGE_HOLD is True
    assert worker.settings.OWNER_REPORTING_ENABLED is False
    assert not hasattr(worker.settings, "OWNER_REPORTING_POLICY")


def test_capture_is_request_scoped_and_cannot_start_reporting(worker):
    app = startup.create()
    settings = worker.settings
    assert settings.DATABASES["default"]["USER"] == "tc_owner_enroll"
    assert worker.role.call_args.args[1] == "tc_owner_enroll"
    assert settings.OWNER_REPORTING_ADMISSION is None
    assert not hasattr(settings, "OWNER_INBOX_VERIFIER")
    assert not hasattr(settings, "OWNER_REGISTRATION_HANDOFF")
    assert settings.OWNER_REGISTRATION_DELIVERY is False
    env = {"PATH_INFO": "/owner/enrollment/start", "HTTP_HOST": startup.runtime.HOST,
           "wsgi.url_scheme": "https", "wsgi.multithread": True}
    with pytest.raises(ValueError):
        app(env, None)
    worker.capture.assert_not_called()
    env["wsgi.multithread"] = False
    worker.handler.side_effect = RuntimeError("aborted")
    with pytest.raises(RuntimeError, match="aborted"):
        app(env, None)
    worker.capture.assert_called_once()
    authority, pin = worker.capture.call_args.args
    assert pin == worker.cfg["pin"]
    worker.capture.return_value.__exit__.assert_called_once()
    assert startup.runtime._grant.get() is None
    worker.grant["purpose"] = "enrollment"
    assert authority.allows(pin)
    for purpose in ("reporting", "pair-reporting"):
        worker.grant["purpose"] = purpose
        assert not authority.allows(pin)
