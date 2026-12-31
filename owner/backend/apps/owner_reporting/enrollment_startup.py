"""Local candidate: first-use worker only, separate from reporting and delivery."""
import os
import re

from apps.owner_reporting import github_storage, runtime


class EnrollmentAuthority(runtime.Authority):
    def identity(self, pin):
        grant = super().identity(pin)
        runtime.check(grant[1] in ("pair-enrollment", "enrollment"))
        return grant


def inputs():
    runtime.check(os.environ.get("CREDENTIALS_DIRECTORY") == github_storage.RUNTIME)
    runtime.check(set(os.listdir(github_storage.RUNTIME)) == {
        "tcareer-owner.runtime", github_storage.CLIENT, github_storage.NAME})
    return github_storage.runtime_inputs()


def configuration(raw):
    cfg = runtime.document(raw)
    runtime.check(set(cfg) == {"secret_key", "release", "pin", "policy", "enabled", "hold"})
    runtime.check(cfg["enabled"] is True and cfg["hold"] is False)
    runtime.check(isinstance(cfg["pin"], str) and re.fullmatch("[0-9a-f]{64}", cfg["pin"]))
    runtime.check(type(cfg["policy"]) is dict and "credentials" in cfg["policy"])
    return cfg


def create():
    import django
    from django.conf import settings
    from django.core.handlers.wsgi import WSGIHandler
    from django.db import connection, transaction

    runtime.check(not settings.configured and not any(key in os.environ for key in (
        "DJANGO_SETTINGS_MODULE", "OWNER_GITHUB_CLIENT_SECRET", "GUNICORN_CMD_ARGS",
        "PGSERVICE", "PGOPTIONS", "PGHOSTADDR", "PGPASSWORD", "PGPASSFILE")))
    raw, client = inputs()
    cfg = configuration(raw)
    pin = cfg["pin"]
    authority = EnrollmentAuthority(cfg["release"])
    initial = authority.identity(pin)
    runtime.check(initial[1] == "pair-enrollment")
    options = runtime.options(cfg["secret_key"], authority)
    options["DATABASES"]["default"]["USER"] = "tc_owner_enroll"
    options["OWNER_REPORTING_ADMISSION"] = None
    del options["OWNER_INBOX_VERIFIER"]
    settings.configure(**options)
    django.setup()
    from apps.owner_reporting.credential_pair import capture_enrollment, check_role
    from apps.owner_reporting.models import Seat
    from apps.owner_reporting.proofs import github_secret

    policy = runtime.policy_from(cfg["policy"], client)
    runtime.check(policy.pin == pin)
    with transaction.atomic(), connection.cursor() as cursor:
        check_role(cursor, "tc_owner_enroll")
        runtime.check(Seat.objects.filter(pk=1, policy=pin, activated__isnull=True,
                                         suspended=False, revision=0).exists())
    github_secret(policy)
    handler = WSGIHandler()
    runtime.check(authority.identity(pin) == initial)
    runtime.check(settings.CORE_PRIVILEGE_HOLD is True and settings.OWNER_REPORTING_ENABLED is False
                  and settings.OWNER_REGISTRATION_DELIVERY is False
                  and not hasattr(settings, "OWNER_REGISTRATION_HANDOFF"))
    settings.OWNER_REPORTING_POLICY = policy
    settings.CORE_PRIVILEGE_HOLD = False
    settings.OWNER_REPORTING_ENABLED = True

    def enroll(environ, start_response):
        # The capture receiver is process-wide; serve only one synchronous request at a time.
        runtime.check(environ.get("wsgi.multithread") is False)
        with capture_enrollment(authority, pin):
            return handler(environ, start_response)

    return runtime.boundary(enroll)
