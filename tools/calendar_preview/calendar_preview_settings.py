"""Loopback-only, disposable Step 1 preview, never included in normal application URLs."""

from django.core.exceptions import ImproperlyConfigured

from config.settings.test import *  # noqa: F403,F401

db = DATABASES["default"]  # noqa: F405
if (
    db["ENGINE"] != "django.db.backends.postgresql"
    or db["HOST"] not in ("127.0.0.1", "localhost")
    or db["NAME"] != "tcareer_s3_calendar_preview"
):
    raise ImproperlyConfigured("A dedicated local calendar preview database is required.")
ROOT_URLCONF = "preview"
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
CELERY_BROKER_URL = "memory://"
CELERY_RESULT_BACKEND = "cache+memory://"
