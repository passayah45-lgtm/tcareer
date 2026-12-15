"""Explicit, fail-closed deployment profile. No QA applications or fixtures."""
import re
from urllib.parse import urlsplit
from uuid import UUID

from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from .production import *  # noqa: F401,F403


def require(value, label):
    if not value:
        raise ImproperlyConfigured("Invalid free-pilot configuration: " + label)


FREE_PILOT = True
require(env("TCAREER_FREE_PILOT", default="") == "1", "profile opt-in")
require(not DEBUG and DEPLOY_ENVIRONMENT == "production" and SECURE_SSL_REDIRECT
        and AUTH_COOKIE_SECURE and SESSION_COOKIE_SECURE and CSRF_COOKIE_SECURE
        and SECURE_HSTS_SECONDS > 0, "TLS")
require(not env.bool("TCAREER_LOCAL_QA_CLOCK", default=False)
        and not env.bool("TCAREER_CORE_PREVIEW", default=False)
        and not set(INSTALLED_APPS).intersection({"qa_clock", "package_demo"}), "QA isolation")
require(not any((STRIPE_SECRET_KEY, STRIPE_WEBHOOK_SECRET, STRIPE_PUBLISHABLE_KEY,
                 AI_ENABLE_REAL_PROVIDERS, AI_AUTHORIZED_PROVIDER_TYPES, OPENAI_API_KEY,
                 ANTHROPIC_API_KEY, GEMINI_API_KEY, AZURE_OPENAI_API_KEY)), "provider holds")
require(len(SECRET_KEY) >= 50 and re.fullmatch("[a-f0-9]{40}", GIT_SHA), "release identity")
require(DATABASES["default"]["ENGINE"].endswith("postgresql")
        and DATABASES["default"]["NAME"] not in {"tcareer_classroom_dev", "l10_package_demo"}
        and not DATABASES["default"]["NAME"].startswith("test_"), "isolated database")
for endpoint in (REDIS_URL, DJANGO_CACHE_LOCATION, CELERY_BROKER_URL, CELERY_RESULT_BACKEND):
    parsed = urlsplit(endpoint)
    require(parsed.scheme == "rediss" or (parsed.scheme == "redis" and
            parsed.hostname in {"localhost", "127.0.0.1", "::1", "redis"} and parsed.password),
            "authenticated private Compose Redis or TLS")

FRONTEND_URL = env("PILOT_ORIGIN")
site = urlsplit(FRONTEND_URL)
require(site.hostname and re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", site.hostname)
        and FRONTEND_URL == "https://" + site.hostname, "single HTTPS site")
ALLOWED_HOSTS = [site.hostname, "localhost", "127.0.0.1"]
CSRF_TRUSTED_ORIGINS = CORS_ALLOWED_ORIGINS = [FRONTEND_URL]
# Only internal, machine-authenticated callbacks. The edge rejects these paths.
SECURE_REDIRECT_EXEMPT = [r"^api/v1/english/classroom/(media-gate|document-store)/$"]
MIDDLEWARE = [*MIDDLEWARE, "common.free_pilot.PilotBoundary"]
PILOT_ACCOUNTS = frozenset(str(UUID(v)) for v in env.list("PILOT_ACCOUNTS", default=[]))
require(PILOT_ACCOUNTS, "approved cohort")
PILOT_MFA_ISSUER = env("PILOT_MFA_ISSUER", default="")
PILOT_MFA_PUBLIC_KEY = env("PILOT_MFA_PUBLIC_KEY", default="").replace("\\n", "\n")
require(PILOT_MFA_ISSUER.startswith("https://") and
        PILOT_MFA_PUBLIC_KEY.startswith("-----BEGIN PUBLIC KEY-----"), "trusted MFA issuer")
try:
    PILOT_MFA_PUBLIC_KEY = load_pem_public_key(PILOT_MFA_PUBLIC_KEY.encode())
except ValueError:
    raise ImproperlyConfigured("Invalid pilot MFA key") from None
require(isinstance(PILOT_MFA_PUBLIC_KEY, RSAPublicKey) and PILOT_MFA_PUBLIC_KEY.key_size >= 2048,
        "RSA verification key")
require(AWS_S3_BUCKET_NAME and AWS_S3_VERIFICATION_BUCKET
        and AWS_S3_VERIFICATION_BUCKET != AWS_S3_BUCKET_NAME
        and not AWS_S3_CUSTOM_DOMAIN, "distinct private buckets")
EMAIL_BACKEND = "common.free_pilot.PilotMail"
require(EMAIL_HOST not in ("", "localhost") and EMAIL_USE_TLS and EMAIL_HOST_USER
        and EMAIL_HOST_PASSWORD and not EMAIL_WEBHOOK_ALLOW_SHARED_SECRET, "approved SMTP/TLS")

PILOT_LIVE = env.bool("PILOT_LIVE", default=False)
CLASSROOM_LOCAL = CLASSROOM_REVIEW_CLOCK = False
if PILOT_LIVE:
    CLASSROOM_SECRET = env("CLASSROOM_SECRET")
    CLASSROOM_CONTROL = env("CLASSROOM_CONTROL")
    CLASSROOM_ISSUER = "tcareer-pilot"
    CLASSROOM_SIGNAL_URL = "wss://" + site.hostname
    PILOT_TURN_URL = env("PILOT_TURN_URL")
    PILOT_TURN_SECRET = env("PILOT_TURN_SECRET")
    keys = {CLASSROOM_SECRET, CLASSROOM_CONTROL, PILOT_TURN_SECRET}
    require(len(keys) == 3 and SECRET_KEY not in keys and all(
        re.fullmatch("[a-f0-9]{64}", key) for key in keys), "independent service keys")
    require(re.fullmatch(r"turns:[a-z0-9.-]+:(443|5349)\?transport=tcp", PILOT_TURN_URL),
            "TLS relay address")
