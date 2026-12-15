"""Standalone local-only package evaluation. Never inherit from production settings."""
import os
from config.settings.test import *  # noqa: F403,F401

_db = DATABASES["default"]
_review=os.environ.get("L10_PACKAGE_REVIEW")=="1"
_ux=os.environ.get("L10_CHECKOUT_UX")=="1"
_cd1=os.environ.get("TCAREER_CD1_PREVIEW")=="1"
_name="l10_checkout_ux" if _ux else "l10_package_review" if _review else "l10_package_demo"
if _cd1:
    _name="cd1_learner_1214"
_core=os.environ.get("TCAREER_CORE_PREVIEW")=="1"
if _core:
    _name="core_learning_1214"
if (_db["HOST"],str(_db["PORT"]),_db["NAME"]) != ("127.0.0.1","59880",_name):
    raise RuntimeError("Use the dedicated local L10 database")
_db["TEST"] = {"NAME":"test_"+_name}
INSTALLED_APPS = [*INSTALLED_APPS,"package_demo"]
ROOT_URLCONF = "package_demo.urls"
LEARNER_DEMO_SUMMARY = "package_demo.services.dashboard_summary"
L10_DEMO_VALIDITY_DAYS = 90
FRONTEND_URL = "http://127.0.0.1:3566" if os.environ.get("L10_DEMO_FINAL")=="1" else "http://127.0.0.1:3564"
CSRF_TRUSTED_ORIGINS = [FRONTEND_URL]
if _review:
    FRONTEND_URL="http://127.0.0.1:3574" if os.environ.get("L10_DEMO_FINAL")=="1" else "http://127.0.0.1:3570"
    CSRF_TRUSTED_ORIGINS=[FRONTEND_URL]
if _ux:
    FRONTEND_URL="http://127.0.0.1:3576"
    CSRF_TRUSTED_ORIGINS=[FRONTEND_URL]
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.PBKDF2PasswordHasher"]
MEDIA_ROOT = "D:/T-Career-Development/l10-phase-b-1213/qa-media"
if _cd1:
    FRONTEND_URL="http://127.0.0.1:3586"
    CSRF_TRUSTED_ORIGINS=[FRONTEND_URL]
    MEDIA_ROOT="D:/T-Career-Development/cd1-1214/media"
if _core:
    FRONTEND_URL="http://127.0.0.1:3588"
    CSRF_TRUSTED_ORIGINS=[FRONTEND_URL]
    CLASSROOM_LOCAL=True  # local staff identity decisions, not production attestations
    MEDIA_ROOT="D:/T-Career-Development/core-1214/media"
    STATICFILES_DIRS=[*globals().get("STATICFILES_DIRS", []), "D:/T-Career-Development/core-1214/fixtures"]
