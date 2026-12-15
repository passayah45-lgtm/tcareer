"""Dedicated loopback L17 demo database and application. Never start/stop shared services."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

import learning_gate as seed
import portable_role_gate as qa

FINAL = os.environ.get("TCAREER_L17_FINAL_QA") == "1"
DB = "l17_final_qa_1212" if FINAL else "l17_certification_qa_1211"
HOME = qa.BASE.parent / ("l17-final-1212" if FINAL else "l17-qa-1211")
PORT, UI, API = (3556, 3557, 8278) if FINAL else (3550, 3551, 8276)
QUALITY = os.environ.get("TCAREER_L19_QA") == "1"
if QUALITY:
    DB, HOME = "l19_quality_qa_1212", qa.BASE.parent / "l19-qa-1212"
    PORT, UI, API = 3558, 3559, 8279
ORIGIN = f"http://127.0.0.1:{PORT}"


def prepare():
    seed.prepare(DB, HOME / "private")
    from django.contrib.auth.models import Permission
    from django.db import transaction
    from django.db.migrations.executor import MigrationExecutor
    from django.db import connection
    from apps.users.models import User
    assert connection.settings_dict["NAME"] == DB
    executor = MigrationExecutor(connection)
    assert not executor.migration_plan(executor.loader.graph.leaf_nodes())
    with transaction.atomic():
        for role, actions in {"author":["author"], "reviewer":["review","evaluate"],
                              "publisher":["publish","issue","revoke"]}.items():
            actor = User.objects.get(email=role+"@l17.example.test")
            for action in actions:
                actor.user_permissions.add(Permission.objects.get(content_type__app_label="certificates",
                                            codename="certify_"+action))
        from certification_mandates import confirm_qa
        confirm_qa(fresh=True)
        if QUALITY:
            from rest_framework.test import APIClient
            from apps.geo.models import Currency
            Currency.objects.get_or_create(code="USD", defaults={"name":"Dollar"})
            clients = []
            for role in ("teacher","reviewer"):
                c = APIClient()
                c.force_authenticate(User.objects.get(email=role+"@l17.example.test"))
                clients.append(c)
            teacher, reviewer = clients
            root = "/api/v1/learning/fr/"
            own = root+"teaching-offer/"
            fields = dict(display_name="Local QA French Teacher", biography="Synthetic teaching profile for local review.",
                qualifications="Sample teacher-reported training", experience_years=1, levels=["Discovery"],
                specializations=["general"], trial_minutes=25, price="12", currency="USD", timezone="UTC", opted_in=True)
            saved = teacher.put(own, fields, format="json")
            if saved.status_code != 200:
                raise RuntimeError(("offer fixture", saved.status_code, list(saved.data)))
            queue = root+"reviews/offers/"
            revision = reviewer.get(queue).data["results"][0]
            approved = reviewer.post(queue+str(saved.data["id"])+"/", {"revision":revision["revision"],"decision":"approve"}, format="json")
            if approved.status_code != 200:
                raise RuntimeError(("offer review", approved.status_code))
            published = teacher.post(own+"publish/", {"edit_token":teacher.get(own).data["edit_token"]}, format="json")
            if published.status_code != 200:
                raise RuntimeError(("offer publication", published.status_code))
            print("Published local synthetic French profile:", saved.data["id"], "(no review or lesson invented)")
    print("Empty migration plan. Synthetic French certification appointments ready.")


def carry_forward():
    seed.configure(DB)
    from django.core.management import call_command
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor
    from apps.certificates.models import (CertificationRevision, CertificationDecision, CertificationStart,
        CertificationSubmission, CertificationResult, LanguageCredential, CredentialRevocation)
    from apps.users.staff_models import StaffAppointment
    from apps.profiles.education_models import LanguageScope
    from certification_mandates import confirm_qa
    from django.conf import settings
    from apps.certificates.standards import grants
    from apps.users.models import User
    from certification_mandates import ACTIONS
    def records():
        return [list(model.objects.order_by("pk").values()) for model in (StaffAppointment, LanguageScope,
            CertificationRevision, CertificationDecision, CertificationStart, CertificationSubmission,
            CertificationResult, LanguageCredential, CredentialRevocation)]
    before = records()
    target = ("certificates", "0003_scoped_certification_mandates")
    if any(back or (m.app_label, m.name) != target
           for m, back in MigrationExecutor(connection).migration_plan([target])):
        raise RuntimeError("Expected only the additive mandate migration")
    call_command("migrate", "certificates", "0003_scoped_certification_mandates", interactive=False)
    confirm_qa()
    if before != records():
        raise RuntimeError("Historical record comparison failed")
    settings.CERTIFICATION_DEMO = True
    settings.FRONTEND_URL = ORIGIN
    for role, actions in ACTIONS.items():
        rights = grants(User.objects.get(email=role+"@l17.example.test"))
        if {k:set(v) for k,v in rights.items()} != {"fr":set(actions)}:
            raise RuntimeError("Unexpected local certification authority")
    print("Documented French mandates verified; historical rows unchanged:", [len(rows) for rows in before])


def serve():
    seed.configure(DB)
    from django.conf import settings
    from django.core.management import call_command
    if settings.DEPLOY_ENVIRONMENT != "test":
        raise RuntimeError("Test settings required")
    settings.FRONTEND_URL = ORIGIN
    settings.CERTIFICATION_DEMO = True
    settings.CSRF_TRUSTED_ORIGINS = [ORIGIN]
    settings.MEDIA_ROOT = HOME/"qa-media"
    call_command("runserver", f"127.0.0.1:{API}", use_reloader=False, verbosity=0)


def preview(home=HOME, port=PORT, ui=UI, api=API, entry=__file__):
    qa.check()
    for listener in (port,ui,api):
        with socket.socket() as probe:
            probe.bind((qa.HOST,listener))
    env = dict(os.environ, HOSTNAME=qa.HOST, PORT=str(ui), NEXT_TELEMETRY_DISABLED="1",
               INTERNAL_API_URL=f"http://127.0.0.1:{api}/api/v1")
    children = []
    try:
        for cwd, cmd in [(home/"candidate/.next/standalone", ["node","server.js"]),
                         (qa.ROOT,[sys.executable,"-B",entry,"serve"]),
                         (qa.ROOT/"frontend",["node","--input-type=module","-e",
                          "import {localOrigin} from './tests/local-origin.mjs'; "
                          f"await localOrigin('http://127.0.0.1:{ui}','http://127.0.0.1:{api}',false,{port})"])]:
            children.append(subprocess.Popen(cmd,cwd=cwd,env=env,creationflags=subprocess.CREATE_NO_WINDOW))
        while all(child.poll() is None for child in children):
            if (home/f"stop-{os.getpid()}").exists():
                return
            time.sleep(1)
        raise RuntimeError("Preview stopped")
    finally:
        for child in reversed(children):
            if child.poll() is None:
                child.terminate()
            child.wait()


if __name__ == "__main__":
    if not Path(os.environ["TCAREER_EVIDENCE_DIR"]).resolve().is_relative_to(qa.BASE.parent / "evidence"):
        raise SystemExit("Use the development storage wrapper.")
    {"prepare":prepare,"serve":serve,"preview":preview,"carry-forward":carry_forward}[sys.argv[1]]()
