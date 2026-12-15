"""Opt-in isolated Windows verification. No Docker, service registration or existing DB."""
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time

import psycopg2

ROOT = Path(__file__).resolve().parents[2]
BASE = Path("D:/T-Career-Development/pg-closure16")
BIN = BASE / "pgsql/bin"
DATA = BASE / "data"
PASS = BASE / "cluster.key"
HOST, PORT = "127.0.0.1", 59880
USER = "role_qa_local"


def pg(program, *args):
    subprocess.run([BIN / (program + ".exe"), *args], check=True, creationflags=subprocess.CREATE_NO_WINDOW)


def start():
    with socket.socket() as probe:
        probe.bind((HOST, PORT))
    if not DATA.exists():
        with PASS.open("x", encoding="ascii") as out:
            out.write(secrets.token_urlsafe(40) + "\n")
        pg("initdb", "-D", DATA, "-U", USER, "--pwfile", PASS, "-A", "scram-sha-256",
           "--encoding=UTF8", "--locale=C")
    if not PASS.is_file() or (DATA / "PG_VERSION").read_text().strip() != "16":
        raise RuntimeError("Unexpected cluster")
    pg("pg_ctl", "-D", DATA, "-l", BASE / "server.log", "-w", "-o",
       f"-h {HOST} -p {PORT} -c shared_buffers=128MB -c timezone=UTC", "start")


def check(bootstrap=False):
    conn = psycopg2.connect(host=HOST, port=PORT, user=USER, dbname="postgres",
                           password=PASS.read_text().strip(), connect_timeout=3)
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute("SHOW data_directory")
        if Path(cur.fetchone()[0]).resolve() != DATA.resolve():
            raise RuntimeError("Not the isolated cluster")
        cur.execute("SHOW listen_addresses")
        if cur.fetchone()[0] != HOST:
            raise RuntimeError("Expected loopback only")
        cur.execute("SELECT name,default_version FROM pg_available_extensions WHERE name IN ('btree_gist','pg_trgm','pgcrypto')")
        print("Local only:", HOST, PORT, conn.server_version, cur.fetchall(), flush=True)
        if bootstrap:
            for name in ("tcareer_classroom_dev", "tcareer_role_integrity_phase2_qa", "role_preview"):
                cur.execute("SELECT 1 FROM pg_database WHERE datname=%s", (name,))
                if not cur.fetchone():
                    cur.execute("CREATE DATABASE " + name)
    conn.close()


def configure(mode):
    if mode == "platform":
        os.environ["LOCALAPPDATA"] = str(BASE / "fixture-home")
        (BASE / "fixture-home/TCareer-Classroom-Private").mkdir(parents=True, exist_ok=True)
    db = {"platform": "tcareer_classroom_dev", "common": "tcareer_role_integrity_phase2_qa",
          "browser": "tcareer_role_integrity_phase2_qa", "preview": "role_preview"}[mode]
    settings = "classroom_settings" if mode == "platform" else "config.settings.test"
    paths = [ROOT / "backend", ROOT / "tools/classroom", ROOT / "docs/audit"]
    os.environ.update(DJANGO_SETTINGS_MODULE=settings, PYTHONPATH=os.pathsep.join(map(str, paths)),
                      DATABASE_URL=f"postgresql://{USER}:{PASS.read_text().strip()}@{HOST}:{PORT}/{db}",
                      SECRET_KEY=secrets.token_urlsafe(48), ALLOWED_HOSTS="localhost,127.0.0.1",
                      CLASSROOM_SECRET=secrets.token_urlsafe(48), CLASSROOM_CONTROL=secrets.token_urlsafe(48),
                      GOOGLE_OAUTH_CLIENT_ID="disabled", GOOGLE_OAUTH_CLIENT_SECRET="disabled",
                      TCAREER_CATALOGUE_QA="1")
    os.chdir(ROOT / "backend")
    sys.path[:0] = list(map(str, paths))
    return settings


def preview(prepare):
    configure("preview")
    import django
    django.setup()
    from django.conf import settings
    from django.core.management import call_command
    from django.db import connection, transaction
    from django.db.migrations.executor import MigrationExecutor
    from apps.courses.models import AcademicReviewerProfile, ReviewAssignment
    from apps.courses.tests.factories import FreeCourseFactory, LessonFactory
    from apps.users.models import User

    if connection.settings_dict["NAME"] != "role_preview" or connection.settings_dict["HOST"] != HOST:
        raise RuntimeError("Wrong preview database")
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.PBKDF2PasswordHasher"]
    settings.CSRF_TRUSTED_ORIGINS = ["http://127.0.0.1:3526"]
    settings.MEDIA_ROOT = BASE / "qa-media"
    if not prepare:
        call_command("runserver", "127.0.0.1:8263", use_reloader=False)
        return
    call_command("check")
    call_command("makemigrations", check=True, dry_run=True)
    call_command("migrate", interactive=False, verbosity=0)
    executor = MigrationExecutor(connection)
    if executor.migration_plan(executor.loader.graph.leaf_nodes()):
        raise RuntimeError("Pending migrations")
    print("Migrations applied; empty plan.", flush=True)
    if User.objects.exists():
        print("Existing preview retained; no accounts or assignments changed.")
        return
    with transaction.atomic():
        people = {}
        for alias, role in (("lead", "lead_reviewer"), ("reviewer", "course_reviewer")):
            email = f"{alias}@role-audit.example.test"
            password = secrets.token_urlsafe(30)
            with (BASE / (alias + ".txt")).open("x", encoding="ascii") as out:
                out.write(email + "\n" + password + "\n")
            person = User.objects.create_user(email=email, password=password, role="internal",
                                               full_name="Local QA " + alias.title(), is_email_verified=True)
            AcademicReviewerProfile.objects.create(user=person, reviewer_role=role)
            people[alias] = person
        course = FreeCourseFactory(title="Local QA workplace English")
        lesson = LessonFactory(course=course, title="Giving directions", content="<p>Start at the station.</p>")
        ReviewAssignment.objects.create(target_type="lesson", target_id=lesson.pk, lesson=lesson, course=course,
                                        assigned_by=people["lead"], assigned_reviewer=people["reviewer"])
    print("Isolated role fixtures created.")


def local_preview(smoke=False):
    import json
    from shutil import which

    bundle = BASE.parent / "role-same-origin-1211/frontend/.next/standalone"
    if not which("node") or not (bundle / "server.js").is_file() or not (DATA / "PG_VERSION").exists():
        raise RuntimeError("Existing preview build and prepared QA cluster required")
    for port in (3526, 3529, 8263):
        with socket.socket() as probe:
            probe.bind((HOST, port))
    children = []
    start()
    try:
        check()
        env = dict(os.environ, HOSTNAME=HOST, PORT="3529", INTERNAL_API_URL="http://127.0.0.1:8263/api/v1",
                   TCAREER_CATALOGUE_QA="1", TCAREER_INDEPENDENT_REVIEW_QA="1", TCAREER_REVIEW_WORKSPACE="1",
                   NEXT_TELEMETRY_DISABLED="1")
        for path, command in [(bundle, ["node", "server.js"]),
                              (ROOT, [sys.executable, "-B", __file__, "serve"]),
                              (ROOT, ["node", "tools/local_preview/role-security-origin.mjs"])]:
            children.append(subprocess.Popen(command, cwd=path, env=env, creationflags=subprocess.CREATE_NO_WINDOW))
        for _ in range(80):
            if any(child.poll() is not None for child in children):
                raise RuntimeError("A preview service stopped")
            try:
                for port in (3526, 3529, 8263):
                    socket.create_connection((HOST, port), timeout=1).close()
                break
            except OSError:
                time.sleep(.5)
        else:
            raise RuntimeError("Preview services did not start")
        print("http://127.0.0.1:3526/login - press Ctrl+C here to stop", flush=True)
        if smoke:
            accounts = {role: (BASE / (role + ".txt")).read_text().splitlines()
                        for role in ("lead", "reviewer")}
            subprocess.run(["node", "tests/role-preview-smoke.mjs"], cwd=ROOT / "frontend",
                           input=json.dumps(accounts), text=True, timeout=100, check=True)
        else:
            while all(child.poll() is None for child in children):
                time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        for child in reversed(children):
            if child.poll() is None:
                child.terminate()
            child.wait()
        pg("pg_ctl", "-D", DATA, "-m", "fast", "-w", "stop")


if __name__ == "__main__":
    evidence = Path(os.environ["TCAREER_EVIDENCE_DIR"]).resolve()
    if not evidence.is_relative_to(BASE.parent / "evidence") or BASE.resolve() != BASE or DATA.resolve() != DATA:
        raise SystemExit("Use the development storage wrapper and isolated QA directory.")
    action, *args = sys.argv[1:]
    if action == "start":
        start()
        check(bootstrap=True)
    elif action in {"preview", "smoke"}:
        local_preview(action == "smoke")
    elif action == "stop":
        check()
        pg("pg_ctl", "-D", DATA, "-m", "fast", "-w", "stop")
    elif action in {"prepare", "serve"}:
        check()
        preview(action == "prepare")
    elif action in {"platform", "common", "browser"}:
        check()
        settings = configure(action)
        print(evidence, flush=True)
        target = ["--ignore=common/tests"] if action == "platform" else []
        if action == "browser":
            target = [str(ROOT / "docs/audit/role_journey_check.py")]
        sys.exit(subprocess.call([sys.executable, "-B", "-m", "pytest", "--ds=" + settings,
                                  "--reuse-db", "-p", "no:cacheprovider", "-p", "observe_authorization",
                                  "--junitxml=" + str(evidence / (action + ".xml")), *target, *args]))
    else:
        raise SystemExit("Unknown QA command")
