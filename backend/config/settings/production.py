import sentry_sdk
import logging
import os
import sys
from django.db.backends.signals import connection_created
from django.core.exceptions import ImproperlyConfigured
from sentry_sdk.integrations.django import DjangoIntegration
from sentry_sdk.integrations.celery import CeleryIntegration
from sentry_sdk.integrations.redis import RedisIntegration

from .base import *  # noqa: F401, F403
from common.ops import release_metadata, validate_production_redis_settings
from common.core_security import check_runtime_role

DEBUG = False

# Explicit core-only release. Missing bucket settings never opt a deployment in.
_storage_mode = env("TCAREER_OBJECT_STORAGE", default="s3")  # noqa: F405
if _storage_mode not in {"s3", "paused"}:
    raise ImproperlyConfigured("Unknown object storage mode.")
OBJECT_STORAGE_PAUSED = _storage_mode == "paused"
if OBJECT_STORAGE_PAUSED and any((
    AWS_S3_BUCKET_NAME, AWS_S3_VERIFICATION_BUCKET, AWS_S3_CUSTOM_DOMAIN,  # noqa: F405
    AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY,  # noqa: F405
    env("AWS_SESSION_TOKEN", default=""), env("TCAREER_FREE_PILOT", default="") == "1",  # noqa: F405
)):
    raise ImproperlyConfigured("Paused object storage requires an isolated configuration without S3 credentials or buckets.")

# Core release stays restricted even if object storage is later re-enabled.
CORE_PRIVILEGE_HOLD = os.environ.get("DJANGO_SETTINGS_MODULE", __name__) == __name__
if CORE_PRIVILEGE_HOLD:
    MIDDLEWARE = [*MIDDLEWARE, "common.core_security.AdminHold"]  # noqa: F405
    _migration = (os.path.basename(sys.argv[0]) == "manage.py" and sys.argv[1:2] == ["migrate"])
    if not _migration:
        if any(os.environ.get(k) for k in ("POSTGRES_PASSWORD", "POSTGRES_USER", "PGPASSWORD",
                                          "PGPASSFILE", "MIGRATION_DATABASE_URL")):
            raise ImproperlyConfigured("Database administration credentials are forbidden in application processes.")
        if DATABASES["default"]["USER"] != "tcareer_core_runtime":  # noqa: F405
            raise ImproperlyConfigured("Unexpected runtime database user.")
        connection_created.connect(check_runtime_role, dispatch_uid="core.runtime", weak=False)

SECURE_BROWSER_XSS_FILTER = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=31536000)  # noqa: F405
SECURE_HSTS_INCLUDE_SUBDOMAINS = env.bool("SECURE_HSTS_INCLUDE_SUBDOMAINS", default=True)  # noqa: F405
SECURE_HSTS_PRELOAD = env.bool("SECURE_HSTS_PRELOAD", default=True)  # noqa: F405
SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=True)  # noqa: F405
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = env.bool("SESSION_COOKIE_SECURE", default=True)  # noqa: F405
CSRF_COOKIE_SECURE = env.bool("CSRF_COOKIE_SECURE", default=True)  # noqa: F405
X_FRAME_OPTIONS = "DENY"
REFERRER_POLICY = env("REFERRER_POLICY", default="same-origin")  # noqa: F405

CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=[])  # noqa: F405
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])  # noqa: F405

redis_errors = validate_production_redis_settings(globals())
if redis_errors:
    raise ImproperlyConfigured(" ".join(redis_errors))

SENTRY_DSN = env("SENTRY_DSN", default="")  # noqa: F405
SENTRY_ENVIRONMENT = env("SENTRY_ENVIRONMENT", default=DEPLOY_ENVIRONMENT)  # noqa: F405
SENTRY_TRACES_SAMPLE_RATE = env.float("SENTRY_TRACES_SAMPLE_RATE", default=0.1)  # noqa: F405
SENTRY_RELEASE = env("SENTRY_RELEASE", default=APP_VERSION)  # noqa: F405
if SENTRY_DSN:
    sentry_sdk.init(
        dsn=SENTRY_DSN,
        integrations=[
            DjangoIntegration(transaction_style="url"),
            CeleryIntegration(),
            RedisIntegration(),
        ],
        traces_sample_rate=SENTRY_TRACES_SAMPLE_RATE,
        send_default_pii=False,
        environment=SENTRY_ENVIRONMENT,
        release=SENTRY_RELEASE,
    )

LOGGING["handlers"]["console"]["formatter"] = "verbose"  # noqa: F405

logging.getLogger("tcareer.release").info("application_release_metadata", extra=release_metadata(globals()))
