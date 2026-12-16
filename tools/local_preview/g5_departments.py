"""Dedicated, one-use synthetic department environment. No production settings."""
import os
from pathlib import Path
import secrets
import sys
from datetime import timedelta

import learning_gate as seed
import portable_role_gate as qa

DB = "g5_departments_1213"
INBOX = os.environ.get("TCAREER_G5_INBOX") == "1"
HOME = qa.BASE.parent / ("g5-inbox-review-1214" if INBOX else "g5-departments-1213")
PORT, API = (3584, 8302) if INBOX else (3582, 8301)


def main(action):
    if not Path(os.environ["TCAREER_EVIDENCE_DIR"]).resolve().is_relative_to(qa.BASE.parent / "evidence"):
        raise RuntimeError("Use development storage")
    if action == "preview":
        from certification_gate import preview
        return preview(HOME, PORT, PORT+1, API, __file__)
    if INBOX and action != "serve":
        raise ValueError("The inbox preview reuses existing G5 accounts only.")
    if action == "init":
        seed.create_database(DB)
    seed.configure(DB)
    from django.conf import settings
    from django.core.management import call_command
    from django.db import transaction
    from django.utils import timezone
    from apps.users import governance as g, lifecycle
    from apps.users.models import User

    settings.FRONTEND_URL = f"http://127.0.0.1:{PORT}"
    settings.CSRF_TRUSTED_ORIGINS = [settings.FRONTEND_URL]
    settings.MEDIA_ROOT = HOME / "media"
    if action == "serve":
        return call_command("runserver", f"127.0.0.1:{API}", use_reloader=False, verbosity=0)
    if action != "init":
        raise ValueError(action)
    call_command("migrate", interactive=False, verbosity=0)
    from apps.geo.models import Language
    from rest_framework.test import APIClient
    if User.objects.exists():
        raise SystemExit("Refusing to replace existing accounts")
    private = Path(os.environ["LOCALAPPDATA"]) / "TCareer-Classroom-Private" / DB
    private.mkdir(parents=True,exist_ok=False)
    names={"executive":"Avery Lane","director":"Jordan Bell","author":"Nina Park",
           "reviewer":"Kai Monroe","publisher":"Sofia Reed","dual":"Taylor Dean",
           "operations":"Morgan West","reserved":"Jules Gray"}
    passwords={label:secrets.token_urlsafe(28) for label in names}
    with transaction.atomic():
        Language.objects.update_or_create(code="en",defaults=dict(name_en="English",is_active=True,is_content_language=True))
        people={}
        for label,name in names.items():
            create = User.objects.create_superuser if label=="executive" else User.objects.create_user
            people[label]=create(email=label+"@g5.example.test",password=passwords[label],full_name=name,
                                 is_email_verified=True,role="admin" if label=="executive" else "internal")
        root=people["executive"]
        second=User.objects.create_superuser(email="independent@g5.example.test",full_name="Rowan Brooks",
                                           password=None,is_email_verified=True,role="admin")
        for person in people.values():
            if person!=root:
                g.attest(root,person.pk,"verified","qa_fixture","Isolated demonstration only")

        def appoint(label,title,dept="academic",path="general",**params):
            user=people[label]
            row=g.invite(root,user.pk,dept,title,path,[],reason="Local workspace rehearsal",**params)
            if row.requests.exists():
                lifecycle.decide(second,row.requests.get().pk,"approve","Independent QA approval")
            _,challenge=g.invitation(user,row.pk)
            return g.invitation(user,row.pk,challenge)[0]

        director=appoint("director","academic_director")
        for name in ("author","reviewer","publisher"):
            row=appoint(name,"academic_"+name,reports_to=director,
                        responsibility={"author":"Draft classroom resources","reviewer":"Check lesson quality",
                                        "publisher":"Release approved editions"}[name])
            if name=="author":
                lifecycle.change(root,dict(post=row.pk,token=row.version,kind="review",reason="Routine access review"))
        appoint("dual","academic_director",path="business")
        appoint("dual","academic_reviewer")
        appoint("operations","platform_administrator","operations","")
        appoint("reserved","security_officer","trust","")
        lifecycle.change(root,dict(post=director.pk,token=director.version,kind="delegate",roles=["academic_reviewer"],
                                   ends_at=timezone.now()+timedelta(days=5),reason="Reviewer appointment coverage"))
        lifecycle.decide(second,director.requests.get(kind="delegate").pk,"approve","Temporary reviewer responsibility")
        upcoming=User.objects.create_user(email="candidate@g5.example.test",password=None,
            full_name="Sam Lee",role="internal",is_email_verified=True)
        g.attest(root,upcoming.pk,"verified","qa_fixture","Local only")
        g.invite(root,upcoming.pk,"academic","academic_reviewer","general",[],reason="Review team capacity")

        def send(label,suffix,fields):
            client=APIClient()
            client.force_authenticate(people[label])
            result=client.post("/api/v1/english/study/academic/desk/"+suffix,fields,format="json")
            if result.status_code not in (200,201):
                raise RuntimeError(f"Demo material {label} failed: {result.status_code}")
            return result.data

        for stage,(title,question,answer) in enumerate([
            ("Asking for directions","Which way __ the museum?","is"),
            ("Everyday introductions","What __ your name?","is"),
            ("Talking about yesterday","Yesterday I __ at home.","was"),
            ("Plans for tomorrow","I __ call you tomorrow.","will")]):
            row=send("author","",dict(kind="resource",content=dict(title=title,level="A1",
                skills=["grammar"],pathway="general",objective=title,source="Local QA",licence="Synthetic QA",
                definition=dict(title=title,kind="grammar",instructions="Complete the sentence.",
                    content=dict(questions=[dict(kind="blank",prompt=question,expected=[answer])])))))
            for label,step in [("author","submit"),("reviewer","approve"),("publisher","publish")][:stage]:
                row=send(label,str(row["id"])+"/",dict(action=step,token=str(row["token"])))
        for label,password in passwords.items():
            with (private/(label+".txt")).open("x",encoding="ascii") as stream:
                stream.write(password)
    print("Local G5 fixtures ready:",private)


if __name__=="__main__":
    main(sys.argv[1])
