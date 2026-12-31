"""Uninstalled candidate: reporting only, after a separate enrollment."""
import os
import re

from apps.owner_reporting import github_storage, runtime


class ReportingAuthority(runtime.Authority):
    def identity(self, pin):
        grant = super().identity(pin)
        runtime.check(grant[1] in ("pair-reporting", "reporting"))
        return grant


def inputs():
    # A reporting process must not be provisioned with the enrollment secret.
    runtime.check(os.environ.get("CREDENTIALS_DIRECTORY") == github_storage.RUNTIME)
    runtime.check(set(os.listdir(github_storage.RUNTIME)) == {
        "tcareer-owner.runtime", github_storage.CLIENT})
    return github_storage.runtime_inputs()


def configuration(raw):
    cfg = runtime.document(raw)
    runtime.check(set(cfg) == {"secret_key", "release", "pin", "policy", "enabled", "hold"})
    runtime.check(cfg["enabled"] is True and cfg["hold"] is False)
    runtime.check(type(cfg["policy"]) is dict and "credentials" not in cfg["policy"])
    runtime.check(isinstance(cfg["pin"], str) and re.fullmatch("[0-9a-f]{64}", cfg["pin"]))
    return cfg


def create():
    import django
    from django.conf import settings
    from django.core.handlers.wsgi import WSGIHandler

    runtime.check(not settings.configured and not any(name in os.environ for name in (
        "DJANGO_SETTINGS_MODULE", "OWNER_GITHUB_CLIENT_SECRET", "GUNICORN_CMD_ARGS",
        "PGSERVICE", "PGOPTIONS", "PGHOSTADDR", "PGPASSWORD", "PGPASSFILE")))
    raw, client = inputs()
    cfg = configuration(raw)
    authority = ReportingAuthority(cfg["release"])
    pin = cfg["pin"]
    initial = authority.identity(pin)
    runtime.check(initial[1] == "pair-reporting")
    options = runtime.options(cfg["secret_key"], authority)
    options["OWNER_ENROLLMENT_ADMISSION"] = None
    settings.configure(**options)
    django.setup()

    from apps.owner_reporting.credential_pair import restore_policy
    policy = restore_policy(authority, pin, cfg["policy"], client)
    app = runtime.boundary(WSGIHandler())
    runtime.check(authority.identity(pin) == initial)
    runtime.check(settings.CORE_PRIVILEGE_HOLD is True and settings.OWNER_REPORTING_ENABLED is False
                  and settings.OWNER_REGISTRATION_DELIVERY is False
                  and not hasattr(settings, "OWNER_REGISTRATION_HANDOFF"))
    settings.OWNER_REPORTING_POLICY = policy
    settings.CORE_PRIVILEGE_HOLD = False
    settings.OWNER_REPORTING_ENABLED = True
    return app
