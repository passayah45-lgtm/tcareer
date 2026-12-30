import os
from config.settings.test import *  # noqa: F403

db = DATABASES["default"]
local = (db["HOST"] == "127.0.0.1" and db["USER"] == "tc_drill"
         and str(db["PORT"]) == os.environ.get("TCAREER_DRILL_PORT"))
runner = (os.environ.get("GITHUB_ACTIONS") == "true" and db["HOST"] == "localhost"
          and db["USER"] == "tcareer_test_user" and db["NAME"] == "tcareer_test" and str(db["PORT"]) == "5432")
if not (local or runner) or EMAIL_BACKEND != "django.core.mail.backends.locmem.EmailBackend" or CELERY_BROKER_URL != "memory://":
    raise RuntimeError("Expected a disposable CI environment")
db["TEST"] = {"NAME": "test_owner_candidate"}
if os.environ.get("OWNER_ISOLATED_CI") == "1":
    INSTALLED_APPS = ["django.contrib.sessions", "apps.owner_reporting"]
    MIDDLEWARE = ["django.contrib.sessions.middleware.SessionMiddleware",
                  "django.middleware.csrf.CsrfViewMiddleware"]
    ROOT_URLCONF = "apps.owner_reporting.enrollment"
    AUTH_USER_MODEL = "auth.User"
    LOGGING_CONFIG = None
else:
    INSTALLED_APPS = [*INSTALLED_APPS, "apps.owner_reporting"]
    DATABASES["registration_source"] = dict(db, ATOMIC_REQUESTS=False, TEST={"MIRROR": "default"})
