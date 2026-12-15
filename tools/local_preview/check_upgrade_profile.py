"""Offline only. Validate the inactive release settings without .env, mail, DB or network."""
import csv
import importlib
import os
from pathlib import Path
import secrets
import sys
from unittest.mock import patch

import environ
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from django.core.exceptions import ImproperlyConfigured

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
module = "config.settings.free_pilot"


def main():
    evidence = os.getenv("TCAREER_EVIDENCE_DIR")
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048).public_key()
    params = dict(
        DJANGO_SETTINGS_MODULE=module, SECRET_KEY=secrets.token_hex(36), SENTRY_DSN="",
        DATABASE_URL="postgresql://unused@127.0.0.1:1/rehearsal",
        REDIS_URL="redis://:unused@redis:6379/0", GIT_SHA="a"*40,
        GOOGLE_OAUTH_CLIENT_ID="offline", GOOGLE_OAUTH_CLIENT_SECRET="offline",
        TCAREER_FREE_PILOT="1", PILOT_ORIGIN="https://www.example.test",
        PILOT_ACCOUNTS="00000000-0000-0000-0000-000000000001",
        PILOT_MFA_ISSUER="https://identity.example.test",
        PILOT_MFA_PUBLIC_KEY=key.public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo).decode(),
        EMAIL_USE_TLS="true", EMAIL_HOST="mail.example.test", EMAIL_HOST_USER="offline",
        EMAIL_HOST_PASSWORD="unused", AWS_S3_BUCKET_NAME="private", AWS_S3_VERIFICATION_BUCKET="proof",
    )
    with patch.object(environ.Env, "read_env"), patch.dict(os.environ, params, clear=True):
        settings = importlib.import_module(module)
        if settings.PILOT_LIVE or settings.CLASSROOM_LOCAL:
            raise RuntimeError("Unexpected media activation")
        import django
        django.setup()
        from collections import Counter
        from django.core.checks import run_checks, WARNING
        diagnostics = run_checks(include_deployment_checks=True)
        print("Deployment checks:", dict(Counter(d.id for d in diagnostics)))
        if evidence:
            with (Path(evidence) / "checks.csv").open("x", encoding="utf-8", newline="") as output:
                writer = csv.writer(output)
                writer.writerow(["id", "level", "message"])
                writer.writerows((d.id, d.level, d.msg) for d in diagnostics)
        for d in diagnostics:
            if not d.id.startswith("drf_spectacular."):
                print(d.id, d.msg[:160])
        live = dict(PILOT_LIVE="1", CLASSROOM_CONTROL=secrets.token_hex(32),
                    CLASSROOM_SECRET=secrets.token_hex(32), PILOT_TURN_SECRET=secrets.token_hex(32),
                    PILOT_TURN_URL="turns:relay.example.test:5349?transport=tcp")
        os.environ.update(live)
        if not importlib.reload(settings).PILOT_LIVE:
            raise RuntimeError("Missing gated configuration")
        checks = [
            {"PILOT_ORIGIN":"http://www.example.test"}, {"PILOT_ACCOUNTS":""},
            {"TCAREER_LOCAL_QA_CLOCK":"1"}, {"TCAREER_FREE_PILOT":"0"},
            {"CLASSROOM_CONTROL":live["CLASSROOM_SECRET"]}, {"PILOT_MFA_PUBLIC_KEY":"invalid"},
            {"PILOT_TURN_URL":"turn:invalid"},
        ]
        for change in checks:
            with patch.dict(os.environ, change):
                try:
                    importlib.reload(settings)
                except ImproperlyConfigured:
                    continue
                raise RuntimeError("Accepted unsafe " + next(iter(change)))
        production = sys.modules["config.settings.production"]
        # These values are read once in base, not at each profile reload.
        for name in ("GIT_SHA", "STRIPE_SECRET_KEY", "GEMINI_API_KEY", "AI_ENABLE_REAL_PROVIDERS",
                     "AUTH_COOKIE_SECURE", "EMAIL_USE_TLS", "REDIS_URL"):
            with patch.object(production, name, False if name in {"AUTH_COOKIE_SECURE","EMAIL_USE_TLS"} else "invalid"):
                try:
                    importlib.reload(settings)
                except ImproperlyConfigured:
                    continue
                raise RuntimeError("Accepted unsafe " + name)
        importlib.reload(settings)
        print("Offline profiles OK; 14 unsafe configurations rejected.")
        if any(d.level >= WARNING for d in diagnostics):
            raise SystemExit("Strict deployment gate not green; see IDs above.")


if __name__ == "__main__":
    main()
