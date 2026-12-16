"""Manual Windows preview fixture. Never imported by Django or packaged in its image."""
import argparse
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import quote
from uuid import NAMESPACE_URL, uuid5


def container(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


def main(action):
    from django.conf import settings
    import django

    name = "tcareer-english-s2-qa"
    ports = container("port", name, "5432/tcp").splitlines()
    if not any(p in {"127.0.0.1:59880", "0.0.0.0:59880"} for p in ports):
        raise SystemExit("Expected local disposable QA container and port not found.")
    if os.environ.get("DOCKER_HOST") or os.environ.get("DATABASE_URL"):
        raise SystemExit("Run in a clean local shell without a database or Docker host override.")
    endpoint = container("context", "inspect", "--format", "{{.Endpoints.docker.Host}}")
    if not endpoint.startswith("npipe:"):
        raise SystemExit("Only the local Windows Docker engine is permitted.")
    pw = container("exec", name, "printenv", "POSTGRES_PASSWORD")
    os.environ.update(DJANGO_SETTINGS_MODULE="config.settings.test",
                      DATABASE_URL="postgresql://postgres:" + quote(pw, safe="") + "@127.0.0.1:59880/postgres",
                      SECRET_KEY="local-stage-four-fixture-key-not-for-application-use",
                      GOOGLE_OAUTH_CLIENT_ID="local", GOOGLE_OAUTH_CLIENT_SECRET="local",
                      CELERY_BROKER_URL="memory://", CELERY_RESULT_BACKEND="cache+memory://")
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
    django.setup()
    from django.db import connection, transaction
    from apps.users.models import User
    from apps.courses.models import Course, Enrollment
    from apps.certificates.models import Certificate

    system_id = container("exec", name, "psql", "-U", "postgres", "-d", "postgres", "-Atc",
                          "select system_identifier from pg_control_system()")
    rows = []

    def row(model, key, **fields):
        pk = uuid5(NAMESPACE_URL, "https://example.test/tcareer/stage4a/" + key)
        rows.append((model, pk, fields))
        return pk

    def demo_user(role):
        return row(User, role, email=f"stage4a-demo-{role}@example.test", password="!stage4a-demo-disabled",
                   full_name=f"Stage 4A Demo {role.title()}", is_active=False, is_staff=False,
                   is_superuser=False, is_public_profile=False, role=role)

    instructor, student = demo_user("instructor"), demo_user("student")
    for key, level in [("foundations", "beginner"), ("analysis", "intermediate"), ("private", "advanced")]:
        course = row(Course, key, title="Stage 4A Demo: " + key.title(), slug="stage4a-demo-" + key,
                     instructor_id=instructor, status="draft" if key == "private" else "published",
                     level=level, short_description="Disposable demo only. Not a credential or an enrolment offer.",
                     tags=["stage4a-local-demo"], price=0)
        if key != "private":
            enrollment = row(Enrollment, key + "-enrollment", course_id=course, user_id=student, status="expired")
            revoked = key == "analysis"
            row(Certificate, key + "-verification", course_id=course, enrollment_id=enrollment,
                user_id=student, cert_number="DEMO-4A-" + ("REVOKED" if revoked else "VALID"),
                is_revoked=revoked, pdf_url="", revoked_reason="Demo internal note" if revoked else "")

    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("select current_database(), system_identifier::text from pg_control_system()")
        if cursor.fetchone() != ("postgres", system_id) or settings.EMAIL_BACKEND != "django.core.mail.backends.locmem.EmailBackend":
            raise SystemExit("Database identity or email safety guard failed.")
        cursor.execute("select pg_advisory_xact_lock(44918277)")
        if Certificate.objects.filter(cert_number="DEMO-4A-UNKNOWN").exists():
            raise SystemExit("The unknown sample collides with an existing number. No changes made.")
        for model, pk, fields in (reversed(rows) if action == "remove" else rows):
            existing = model.objects.select_for_update().filter(pk=pk).first()
            if existing and any(getattr(existing, k) != v for k, v in fields.items()):
                raise SystemExit("A fixture no longer matches the manifest. No changes made.")
            if action == "add" and not existing:
                # Bulk insert intentionally bypasses identity provisioning, issuance and mail signals.
                model.objects.bulk_create([model(id=pk, **fields)])
                # auto_now_add is applied during bulk insert; pin fixture dates and ordering.
                stamp = datetime(2026, 1, 15, tzinfo=timezone.utc) + timedelta(seconds=pk.int % 86400)
                dates = {"created_at": stamp, "updated_at": stamp}
                if model is Certificate:
                    dates["issued_at"] = stamp
                model.objects.filter(pk=pk).update(**dates)
            elif action == "remove" and existing:
                table = model._meta.db_table
                # No ORM cascading: extra dependants must block the transaction, never be removed.
                cursor.execute("select exists(select 1 from pg_constraint where confrelid=%s::regclass "
                               "and contype='f' and confdeltype not in ('a','r'))", [table])
                if cursor.fetchone()[0]:
                    raise SystemExit("Unsafe database delete rule. No changes made.")
                cursor.execute("delete from " + connection.ops.quote_name(table) + " where id=%s", [pk])
        cursor.execute("set constraints all immediate")
    print("Stage 4A Demo: " + action + " finished. No credentials, PDFs or emails issued.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["add", "remove"])
    main(parser.parse_args().action)
