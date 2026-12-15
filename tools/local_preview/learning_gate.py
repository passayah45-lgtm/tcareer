"""Local-only L21 demo. No connection to acceptance, Docker, providers or media."""
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time

import portable_role_gate as qa

DB = "learning_l21_qa_1211"
HOME = qa.BASE.parent / "learning-l21-1211"
PRIVATE = HOME / "private"
PORTS = (3544, 3545, 8272)


def configure(database=DB):
    qa.check()
    qa.configure("common")
    os.environ["DATABASE_URL"] = os.environ["DATABASE_URL"].rsplit("/", 1)[0] + "/" + database
    import django
    django.setup()
    from django.conf import settings
    from django.db import connection
    if (connection.settings_dict["NAME"], connection.settings_dict["HOST"], str(connection.settings_dict["PORT"])) != (
            database, qa.HOST, str(qa.PORT)):
        raise RuntimeError("L21 isolated cluster required")
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.PBKDF2PasswordHasher"]
    settings.CSRF_TRUSTED_ORIGINS = ["http://127.0.0.1:3544"]
    settings.CLASSROOM_LOCAL = True
    settings.MEDIA_ROOT = HOME / "qa-media"


def create_database(database):
    qa.check()
    conn = qa.psycopg2.connect(host=qa.HOST, port=qa.PORT, user=qa.USER, dbname="postgres",
                               password=qa.PASS.read_text().strip())
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_database WHERE datname=%s", (database,))
        if not cur.fetchone():
            from psycopg2.sql import SQL, Identifier
            cur.execute(SQL("CREATE DATABASE {}").format(Identifier(database)))
        elif database != DB:
            raise RuntimeError("Migration rehearsal requires an empty database.")
    conn.close()


def rehearse():
    database = "qa_l21_migration_" + secrets.token_hex(6)
    create_database(database)
    configure(database)
    from django.core.management import call_command
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor

    old = ("profiles", "0038_professional_category_icon")
    call_command("migrate", *old, interactive=False, verbosity=0)
    apps = MigrationExecutor(connection).loader.project_state([old]).apps
    student = apps.get_model("users", "User").objects.create(email="migration@l21.example.test",
                                                            role="student", password="!")
    apps.get_model("geo", "Language").objects.get_or_create(code="en", defaults={"name_en":"English"})
    records = apps.get_model("profiles", "LearnerLanguageProfile").objects
    row = records.create(user_id=student.pk, language_id="en", current_level="A2", target_level="B2",
                         goal="business", skills=["reading"], preferences=[], schedule="Weekends", timezone="UTC")
    before = records.values().get(pk=row.pk)
    call_command("migrate", interactive=False, verbosity=0)
    from apps.profiles.models import LearnerLanguageProfile
    call_command("initialize_learning_languages")
    after = LearnerLanguageProfile.objects.values().get(pk=row.pk)
    assert all(after[key] == value for key, value in before.items())
    assert not after["is_primary"] and after["weekly_sessions"] is None
    print(database, "0038 to latest: retained", len(before), "original fields; no preference inferred.")


def prepare(database=DB, private=PRIVATE):
    create_database(database)
    configure(database)
    from django.contrib.auth.models import Permission
    from django.core.management import call_command
    from django.db import transaction
    from django.utils import timezone
    from rest_framework.test import APIClient
    from apps.users.models import User
    from apps.users.staff_models import StaffAppointment, StaffDepartment, StaffIdentityDecision
    from apps.profiles.models import InstructorProfile, LearnerLanguageProfile
    from apps.profiles.education_models import LanguageScope, LearningLanguage, ProfessionalCategory

    call_command("migrate", interactive=False, verbosity=0)
    if User.objects.exists():
        raise SystemExit("Existing QA identities retained; refusing to reseed.")
    if not private.is_dir() or private.resolve() != private:
        raise SystemExit("Prepare a private credential directory on D: first.")
    with transaction.atomic():
        call_command("initialize_learning_languages")
        call_command("initialize_professional_categories")
        dept = StaffDepartment.objects.get(code="academic")
        issuer = User.objects.create_user("fixture@l21.example.test", is_active=False)
        staff = {}
        for title in ("author", "reviewer", "publisher", "learner", "teacher", "browser"):
            role = {"learner":"student", "browser":"student", "teacher":"instructor"}.get(title, "mentor")
            password = secrets.token_urlsafe(28)
            label = "l21" if database == DB else "l17"
            person = User.objects.create_user(f"{title}@{label}.example.test", password, full_name="QA "+title.title(),
                                              role=role, is_email_verified=True)
            with (private / (title+".txt")).open("x", encoding="utf-8") as out:
                out.write(person.email+"\n"+password+"\n")
            if role == "instructor":
                InstructorProfile.objects.update_or_create(user=person, defaults={"verification_status":"verified"})
            if role == "student":
                LearnerLanguageProfile.objects.create(user=person, language_id="en", goal="business", target_level="B1",
                    current_level="A2", timezone="UTC", schedule="Weekends", skills=["reading"], is_primary=True)
            if role != "mentor":
                continue
            StaffIdentityDecision.objects.create(holder=person, verifier=issuer, method="in_person",
                status="verified", local_qa=True, remarks="Synthetic QA only; not identity proof.")
            appointment = StaffAppointment.objects.create(holder=person, department=dept, issuer=issuer,
                role="academic_"+title, state="active", accepted_at=timezone.now())
            LanguageScope.objects.create(appointment=appointment, appointment_version=appointment.version,
                programme=LearningLanguage.objects.get(language_id="fr"), review_offers=title=="reviewer")
            if title == "publisher":
                person.user_permissions.add(Permission.objects.get(content_type__app_label="profiles",
                                                                   codename="manage_learning_languages"))
            staff[title] = APIClient()
            staff[title].force_authenticate(person)

        def post(who, path, fields):
            result = staff[who].post("/api/v1/learning/"+path, fields, format="json")
            if result.status_code not in (200, 201):
                raise RuntimeError((who, path, result.status_code, list(result.data)))
            return result.data

        scale = post("publisher", "manage/", dict(name="QA practice scale", levels=["Discovery", "Independent"]))
        config = dict(code="fr", display_name="French", native_name="Français", script="Latin", direction="ltr",
                      description="Local QA demonstration only. Not an academically validated course.",
                      framework_id=scale["id"], position=1, state="preparation",
                      version=str(LearningLanguage.objects.get(language_id="fr").version))
        saved = post("publisher","manage/",config)
        category = str(ProfessionalCategory.objects.get(seed_key="healthcare").pk)
        for code, prompt, choices, title, level in (
            ("fr", "Comment saluer un patient le matin ?", ["Bonjour", "Au revoir"], "QA · À la clinique", "Discovery"),
            ("en", "Choose a morning greeting.", ["Good morning", "Goodbye"], "QA · At the clinic", "A1"),
        ):
            desk = code+"/study/academic/desk/"
            item = post("author",desk,dict(kind="resource",content=dict(title=title, level=level,
                professional_categories=[category], skills=["reading"], pathway="general",
                source="Local QA", licence="Synthetic QA", objective=prompt,
                definition=dict(kind="grammar", title=title, instructions="Choose one answer.",
                    content=dict(questions=[dict(kind="choice", prompt=prompt, choices=choices, expected=choices[:1])])))))
            for who, action in (("author","submit"),("reviewer","approve"),("publisher","publish")):
                item = post(who,desk+str(item["id"])+"/",dict(action=action,token=item["token"]))
        post("publisher","manage/",dict(config,version=str(saved["version"]),state="published"))
        print("Synthetic L21 records ready.")


def serve():
    configure()
    from django.core.management import call_command
    call_command("runserver", "127.0.0.1:8272", use_reloader=False, verbosity=0)


def preview():
    bundle = HOME / "workspace/.next/standalone"
    for port in PORTS:
        with socket.socket() as probe:
            probe.bind((qa.HOST,port))
    qa.check()
    env = dict(os.environ, HOSTNAME=qa.HOST, PORT="3545", NEXT_TELEMETRY_DISABLED="1",
               INTERNAL_API_URL="http://127.0.0.1:8272/api/v1")
    children = []
    try:
        for path, command in [(bundle, ["node","server.js"]),
                              (qa.ROOT,[sys.executable,"-B",__file__,"serve"]),
                              (qa.ROOT/"frontend",["node","--input-type=module","-e",
                                "import {localOrigin} from './tests/local-origin.mjs'; await localOrigin('http://127.0.0.1:3545','http://127.0.0.1:8272',false,3544)"])]:
            children.append(subprocess.Popen(command,cwd=path,env=env,creationflags=subprocess.CREATE_NO_WINDOW))
        print("L21 preview http://127.0.0.1:3544/language-learning/languages",flush=True)
        while all(child.poll() is None for child in children):
            time.sleep(1)
            if (HOME/f"stop-{os.getpid()}").exists():
                return
        raise RuntimeError("Preview process stopped")
    except KeyboardInterrupt:
        pass
    finally:
        for child in reversed(children):
            if child.poll() is None:
                child.terminate()
            child.wait()


if __name__ == "__main__":
    if not Path(os.environ["TCAREER_EVIDENCE_DIR"]).resolve().is_relative_to(qa.BASE.parent / "evidence"):
        raise SystemExit("Use the development storage wrapper.")
    {"rehearse":rehearse, "prepare":prepare, "serve":serve, "preview":preview}[sys.argv[1]]()
