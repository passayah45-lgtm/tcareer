"""Run only against the isolated local package database. CLI decisions have no network route."""
import os
from pathlib import Path
import sys
from uuid import UUID

import learning_gate as seed
import portable_role_gate as qa

REVIEW=os.environ.get("L10_PACKAGE_REVIEW")=="1"
UX=os.environ.get("L10_CHECKOUT_UX")=="1"
DB="l10_checkout_ux" if UX else "l10_package_review" if REVIEW else "l10_package_demo"
HERE=Path(__file__).resolve().parent
HOME=qa.BASE.parent/("l10-checkout-ux" if UX else "l10-package-review-1213" if REVIEW else "l10-phase-b-1213")
FINAL=os.environ.get("L10_DEMO_FINAL")=="1"


def settings():
    qa.check()
    qa.configure("common")
    os.environ["DATABASE_URL"]=os.environ["DATABASE_URL"].rsplit("/",1)[0]+"/"+DB
    os.environ["PYTHONPATH"]=str(HERE)+os.pathsep+os.environ["PYTHONPATH"]
    os.environ["DJANGO_SETTINGS_MODULE"]="l10_demo_settings"


if __name__=="__main__":
    if not Path(os.environ["TCAREER_EVIDENCE_DIR"]).resolve().is_relative_to(qa.BASE.parent/"evidence"):
        raise SystemExit("Use the D: project storage wrapper.")
    action,*args=sys.argv[1:]
    if action=="preview":
        from certification_gate import preview
        if UX:
            preview(HOME,3576,3577,8296,__file__)
        elif REVIEW and FINAL:
            preview(HOME.with_name(HOME.name+"-acceptance"),3574,3575,8294,__file__)
        elif REVIEW:
            preview(HOME,3570,3571,8290,__file__)
        elif FINAL:
            preview(HOME.with_name(HOME.name+"-final"),3566,3567,8286,__file__)
        else:
            preview(HOME,3564,3565,8284,__file__)
        raise SystemExit(0)
    if action=="init":
        seed.create_database(DB)
    settings()
    import django
    django.setup()
    from django.core.management import call_command
    from package_demo.services import local_only
    local_only()
    if action=="init":
        call_command("migrate",interactive=False)
    elif action=="seed":
        from package_demo.fixture import seed as fixture
        fixture(HOME)
    elif action=="approve" and len(args)==3:
        from apps.users.models import User
        from package_demo.services import publish
        reviewer=User.objects.get(pk=UUID(args[0]),is_active=True)
        print("Approved synthetic revision",publish(reviewer,UUID(args[1]),int(args[2])).number)
    elif action=="monthly-fixture" and (REVIEW or UX):
        from uuid import uuid4
        from package_demo.models import LearningAgreement,Revision
        from package_demo.services import configure,publish
        from package_demo.subscriptions import start,decide
        from apps.users.models import User
        r=Revision.objects.select_related("publication__reviewer","actor","offer").get(
            number=1,actor__email="morgan@packages.example.test")
        if r.offer.demo_package_revisions.count()!=1 or LearningAgreement.objects.exists():
            raise SystemExit("Monthly fixture requires the untouched isolated Phase B offer.")
        from django.db import transaction
        with transaction.atomic():
            new=configure(r.actor,r.offer_id,dict(previous=1,unit=r.unit,minutes=r.minutes,
                quantities=r.quantities,monthly=[4,8,12,16]))
            publish(r.publication.reviewer,r.offer_id,new.number)
            a=start(User.objects.get(email="alex@packages.example.test"),r.offer_id,new.number,4,False,uuid4())
            decide(a.pk,1,uuid4(),True)
        print("One synthetic four-lesson cycle, renewal off; no platform billing.")
    elif UX and action in ("checkout-fixture","pending-edit"):
        from package_demo.checkout_fixture import prepare
        prepare(action=="pending-edit")
    elif action=="calendar":
        from apps.profiles.teaching_calendar import replace_rules
        from package_demo.models import Revision
        r=Revision.objects.get(number=1,actor__email="morgan@packages.example.test")
        replace_rules(actor=r.actor,instructor_id=r.offer.instructor_id,expected_revision=0,zone="UTC",
            weekly={i:[(540,720),(780,990)] for i in range(7)},overrides={},active=True)
    elif action=="serve":
        from django.conf import settings as configured
        configured.PASSWORD_HASHERS=["django.contrib.auth.hashers.PBKDF2PasswordHasher"]
        port=8296 if UX else 8294 if REVIEW and FINAL else 8290 if REVIEW else 8286 if FINAL else 8284
        call_command("runserver",f"127.0.0.1:{port}",use_reloader=False,verbosity=0)
    elif action=="overlap-review":
        from django.db import connection
        with connection.cursor() as cur:
            cur.execute("SELECT first_cycle,second_cycle FROM l10_historical_overlap_review ORDER BY first_cycle,second_cycle")
            for pair in cur.fetchall():print("Review overlapping synthetic cycles:",*pair)
    elif action=="migration":
        call_command("makemigrations","package_demo",interactive=False)
    elif action=="migrate":
        call_command("migrate",interactive=False)
    elif action=="check":
        call_command("check")
        call_command("makemigrations",dry_run=True,check=True)
    elif action=="test":
        import subprocess
        raise SystemExit(subprocess.call([sys.executable,"-B","-m","pytest","--ds=l10_demo_settings",
            "-p","no:cacheprovider","--reuse-db","-q","--tb=short",str(HERE/"package_demo"),
            "--junitxml="+str(Path(os.environ["TCAREER_EVIDENCE_DIR"])/"packages.xml")]))
    elif action=="deliver" and len(args)==4:
        from getpass import getpass
        from django.contrib.auth import authenticate
        from apps.users.models import User
        from package_demo.delivery import deliver
        if not sys.stdin.isatty():
            raise SystemExit("Interactive local QA operator authentication required.")
        operator=User.objects.filter(pk=UUID(args[0]),role="internal",is_active=True).first()
        password=getpass("Local QA operator password: ")
        if operator is None or authenticate(username=operator.email,password=password)!=operator:
            raise SystemExit("Operator authentication failed.")
        print("Synthetic delivery:",deliver(operator.pk,UUID(args[1]),UUID(args[2]),args[3]).pk)
    elif action=="cycle" and len(args)==4 and args[3] in ("confirm","fail"):
        from package_demo.subscriptions import decide
        c=decide(UUID(args[0]),int(args[1]),UUID(args[2]),args[3]=="confirm")
        print("Synthetic cycle:",c.number,"purchase:",c.purchase_id)
    elif action=="decide" and len(args)==3 and args[2] in ("confirm","fail"):
        from package_demo.services import confirm_local
        c=confirm_local(UUID(args[0]),UUID(args[1]),args[2]=="confirm")
        print("Synthetic decision:",c.pk,"accepted:",c.accepted)
    else:
        raise SystemExit("Use init, migration, check, test, or decide PURCHASE KEY confirm|fail.")
