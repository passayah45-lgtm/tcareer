"""Loopback-only staff fixtures; never use the application's configured database."""
from datetime import timedelta
import os
from pathlib import Path
import secrets
import sys

import learning_gate as seed
import portable_role_gate as qa


HOME = qa.BASE.parent / "g3-staff-1213"
DB = "g3_staff_1213"
ORIGIN = "http://127.0.0.1:3578"


def main(action):
    if not Path(os.environ["TCAREER_EVIDENCE_DIR"]).resolve().is_relative_to(qa.BASE.parent / "evidence"):
        raise RuntimeError("Development storage required")
    if action in ("preview", "before"):
        from certification_gate import preview
        return preview(HOME if action == "preview" else HOME/"before", 3578, 3579, 8298, __file__)
    if action == "init":
        seed.create_database(DB)
    seed.configure(DB)
    from django.conf import settings
    from django.core.management import call_command
    from django.db import transaction
    from django.utils import timezone
    from apps.users import governance as g
    from apps.users.models import User
    settings.CSRF_TRUSTED_ORIGINS = [ORIGIN]
    settings.FRONTEND_URL = ORIGIN
    settings.MEDIA_ROOT = HOME / "media"
    if action == "serve":
        return call_command("runserver", "127.0.0.1:8298", use_reloader=False, verbosity=0)
    if action == "init":
        call_command("migrate", "users", "0012", interactive=False, verbosity=0)
        from django.db import connection
        from django.db.migrations.executor import MigrationExecutor
        previous = MigrationExecutor(connection).loader.project_state([("users","0012_restore_reset_token_store")]).apps
        old_user = previous.get_model("users","User")
        old_post = previous.get_model("users","StaffAppointment")
        historical = old_user.objects.create(email="history@g3.example.test",role="internal",
                                             full_name="Historical fixture", is_active=False, password="!")
        past = old_post.objects.create(department_id="academic",holder=historical,
                                       role="academic_author",state="revoked")
        original = old_post.objects.values().get(pk=past.pk)
    if action in ("init", "upgrade"):
        call_command("migrate", interactive=False, verbosity=0)
        if action == "upgrade":
            return
        saved = g.StaffAppointment.objects.values().get(pk=past.pk)
        if any(saved[k] != v for k,v in original.items()) or saved["ends_at"] or saved["starts_at"]:
            raise RuntimeError("Historical appointment changed")
        print("Historical appointment preserved:",len(original),"fields",flush=True)
    else:
        raise ValueError("Unknown action")
    private = Path(os.environ["LOCALAPPDATA"]) / "TCareer-Classroom-Private" / DB
    private.mkdir(parents=True, exist_ok=False)
    with transaction.atomic():
        people = {}
        for label, name in (("requester","Avery Lane"),("approver","Rowan Brooks"),
                            ("director","Jordan Bell"),("editor","Nina Park"),
                            ("candidate","Ellis Shah"),("successor","Remy Jones"),("qa","Taylor Dean")):
            root = label in ("requester","approver")
            password = secrets.token_urlsafe(28)
            with (private / (label+".txt")).open("x", encoding="ascii") as stream:
                stream.write(password)
            person = User.objects.create_user(email=label+"@g3.example.test", password=password,
                full_name=name, role="admin" if root else "instructor" if label=="editor" else "internal",
                is_staff=root, is_superuser=root, is_email_verified=True, is_verified=True)
            people[label] = person
            if not root:
                g.attest(people["requester"],person.pk,"verified","qa_fixture","Synthetic local G3")
        for label, role in (("director","academic_director"),("editor","academic_author")):
            g.StaffAppointment.objects.create(department_id="academic",holder=people[label],
                role=role,issuer=people["requester"],state="active",accepted_at=timezone.now()-timedelta(days=1))
    print("Private fixtures:",private)


if __name__ == "__main__":
    main(sys.argv[1])
