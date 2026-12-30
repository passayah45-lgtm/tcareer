"""Isolated WSGI entry point for the reporting socket. No shared project settings."""
import json
from contextvars import ContextVar
import os
import re
import secrets
import stat
import time
from hashlib import sha256

from . import github_storage, private_mail

AUTHORITY = "/run/tcareer-owner-authority"
HOST = "tcareerjobs.com"
_grant = ContextVar("owner_grant", default=None)


def pair_browser(session, pin):
    approved_pin, window, nonce, until = _grant.get()
    check(pin == approved_pin and window in ("pair-reporting", "pair-enrollment") and time.time() < until)
    purpose = window.removeprefix("pair-")
    value = secrets.token_hex(32)
    candidate = sha256(f"tc-owner-v1:{purpose}:{pin}:{value}".encode("ascii")).hexdigest()
    reference = sha256(f"tc-pair-v1:{window}:{pin}:{nonce}:{candidate}".encode("ascii")).hexdigest()
    session.flush()
    session["owner_admission"] = value
    session.set_expiry(1800)
    return dict(purpose=purpose, candidate=candidate, reference=reference, until=until)


def check(ok):
    if not ok:
        raise ValueError("Reporting runtime unavailable")


def document(raw):
    def unique(pairs):
        values = dict(pairs)
        check(len(pairs) == len(values))
        return values

    data = json.loads(raw.decode("ascii"), object_pairs_hook=unique)
    check(type(data) is dict)
    return data


def current():
    """Root publishes by atomic replacement. The app cannot create or refresh this grant."""
    return read_snapshot(AUTHORITY)


def read_snapshot(location):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    directory = os.open(location, flags | os.O_DIRECTORY)
    try:
        meta = os.fstat(directory)
        check(meta.st_uid == 0 and not meta.st_mode & 0o022)
        fd = os.open("active.json", flags, dir_fd=directory)
        try:
            meta = os.fstat(fd)
            check(stat.S_ISREG(meta.st_mode) and meta.st_uid == 0 and meta.st_gid == os.getegid()
                  and stat.S_IMODE(meta.st_mode) == 0o640 and meta.st_nlink == 1
                  and 0 < meta.st_size <= 2048)
            raw = os.read(fd, 2049)
            check(len(raw) == meta.st_size)
            return document(raw)
        finally:
            os.close(fd)
    finally:
        os.close(directory)


class Authority:
    def __init__(self, release):
        check(re.fullmatch("[0-9a-f]{40}", release))
        self.release = release

    def identity(self, pin):
        state = current()
        now = int(time.time())
        check(set(state) == {"release", "policy", "checked", "hold", "purpose", "binding", "until"})
        check(state["release"] == self.release and state["policy"] == pin and state["hold"] is False)
        check(type(state["checked"]) is int and 0 <= now - state["checked"] < 30)
        check(type(state["until"]) is int and now < state["until"] <= state["checked"] + 1800)
        check(state["purpose"] in ("enrollment", "reporting", "pair-enrollment", "pair-reporting")
              and re.fullmatch("[0-9a-f]{64}", state["binding"]))
        identity = (pin, state["purpose"], state["binding"], state["until"])
        check(_grant.get() in (None, identity))
        return identity

    def reporting_binding(self, pin, *, browser=False):
        identity = self.identity(pin)
        check(identity[1] == "reporting" and (not browser or _grant.get() == identity))
        return identity[2]

    def allows(self, pin, request=None, purpose=None):
        try:
            identity = self.identity(pin)
            _, scope, expected, until = identity
            now = int(time.time())
            if request is not None:
                pairing = purpose == "pair"
                if pairing:
                    check(scope.startswith("pair-") and until <= now + 120)
                else:
                    check(purpose == scope)
                    value = request.session.get("owner_admission")
                    check(isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value))
                    binding = sha256(f"tc-owner-v1:{purpose}:{pin}:{value}".encode("ascii")).hexdigest()
                    check(secrets.compare_digest(binding, expected))
                from django.core.cache import caches
                cache = caches["owner_limits"]
                key = f"{expected}:{now // 60}"
                check(cache.add(key, 1, timeout=65) or cache.incr(key) <= (8 if pairing else 40))
                _grant.set(identity)
            return True
        except (OSError, ValueError, TypeError, KeyError, RecursionError):
            return False

    def enrollment(self, request, pin):
        return self.allows(pin, request, "enrollment")

    def pairing(self, request, pin):
        return self.allows(pin, request, "pair")

    def reporting(self, request, pin):
        return self.allows(pin, request, "reporting")


def options(secret, authority, *, inbox_uid=None):
    # One sync worker only. Restart discards in-flight OAuth challenges, not database decisions.
    check(re.fullmatch("[0-9a-f]{64}", secret))
    return dict(
        SECRET_KEY=secret, DEBUG=False, USE_TZ=True, ALLOWED_HOSTS=[HOST],
        INSTALLED_APPS=["django.contrib.sessions", "apps.owner_reporting"],
        ROOT_URLCONF="apps.owner_reporting.enrollment",
        MIDDLEWARE=["django.contrib.sessions.middleware.SessionMiddleware",
                    "django.middleware.csrf.CsrfViewMiddleware"],
        DEFAULT_AUTO_FIELD="django.db.models.BigAutoField",
        DATABASES={"default": dict(ENGINE="django.db.backends.postgresql",
                                   NAME="tc_owner_reporting", USER="tc_owner_runtime",
                                   HOST="/run/postgresql", OPTIONS={"connect_timeout": 3})},
        CACHES={alias: dict(BACKEND="django.core.cache.backends.locmem.LocMemCache",
                            LOCATION="tc-owner-v1-" + alias)
                for alias in ("default", "owner_enrollment", "owner_limits")},
        SESSION_ENGINE="django.contrib.sessions.backends.db", SESSION_COOKIE_AGE=1800,
        SESSION_COOKIE_NAME="__Host-tc-owner", SESSION_COOKIE_SECURE=True,
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
        CSRF_COOKIE_NAME="__Host-tc-owner-csrf", CSRF_COOKIE_SECURE=True, CSRF_COOKIE_SAMESITE="Lax",
        DATA_UPLOAD_MAX_MEMORY_SIZE=32768, DATA_UPLOAD_MAX_NUMBER_FIELDS=8,
        EMAIL_BACKEND="django.core.mail.backends.dummy.EmailBackend",
        OWNER_REGISTRATION_DELIVERY=False, OWNER_REPORTING_ENABLED=False, CORE_PRIVILEGE_HOLD=True,
        OWNER_INBOX_VERIFIER=private_mail.InboxClient(authority, inbox_uid),
        OWNER_ENROLLMENT_ADMISSION=authority.enrollment, OWNER_REPORTING_ADMISSION=authority.reporting,
        OWNER_PAIRING_ADMISSION=authority.pairing,
        OWNER_CURRENT_RELEASE=authority.allows, LOGGING_CONFIG=None,
    )


def policy_from(values, client):
    from .proofs import Policy
    check(type(values) is dict and set(values) == set(Policy.__dataclass_fields__))
    check(values["client_id"] == client.decode("ascii") and re.fullmatch(rb"[A-Za-z0-9_-]{20}", client))
    check(type(values["credentials"]) is list and len(values["credentials"]) == 2)
    decoded = dict(values)
    decoded["credentials"] = tuple(bytes.fromhex(item) for item in values["credentials"])
    for name in ("deployment_key", "receipt_key"):
        decoded[name] = bytes.fromhex(values[name])
    policy = Policy(**decoded)
    policy.validate()
    return policy


def create():
    import django
    from django.conf import settings
    from django.core.handlers.wsgi import WSGIHandler

    check(not settings.configured and not any(key in os.environ for key in (
        "DJANGO_SETTINGS_MODULE", "OWNER_GITHUB_CLIENT_SECRET", "GUNICORN_CMD_ARGS", "PGSERVICE")))
    raw, client = github_storage.runtime_inputs()
    config = document(raw)
    check(set(config) == {"secret_key", "release", "policy", "hold", "enabled"})
    check(config["enabled"] is True and config["hold"] is False)
    authority = Authority(config["release"])
    settings.configure(**options(config["secret_key"], authority))
    django.setup()
    policy = policy_from(config["policy"], client)
    check(authority.allows(policy.pin))
    from .proofs import github_secret
    github_secret(policy)
    settings.OWNER_REPORTING_POLICY = policy
    settings.CORE_PRIVILEGE_HOLD = config["hold"]
    settings.OWNER_REPORTING_ENABLED = config["enabled"]
    return boundary(WSGIHandler())


def boundary(application):
    def serve(environ, start_response):
        path = environ.get("PATH_INFO", "")
        if (environ.get("HTTP_HOST") != HOST or environ.get("wsgi.url_scheme") != "https"
                or not path.startswith("/owner/") or environ.get("SCRIPT_NAME")
                or (environ.get("QUERY_STRING") and path != "/owner/github/callback")
                or any(k in environ for k in ("HTTP_AUTHORIZATION", "HTTP_X_FORWARDED_HOST",
                                               "HTTP_FORWARDED", "HTTP_X_ORIGINAL_URL"))):
            start_response("403 Forbidden", [("Cache-Control", "no-store"), ("Content-Length", "0")])
            return [b""]
        token = _grant.set(None)
        try:
            return application(environ, start_response)
        finally:
            _grant.reset(token)
    return serve
