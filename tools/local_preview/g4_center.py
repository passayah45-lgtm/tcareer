"""Dedicated, one-use synthetic Control Center environment. No production settings."""
import os
from pathlib import Path
import secrets
import sys
from datetime import timedelta

import learning_gate as seed
import portable_role_gate as qa

DB = "g4_center_1213"
HOME = qa.BASE.parent / "g4-center-1213"


def main(action):
    if not Path(os.environ["TCAREER_EVIDENCE_DIR"]).resolve().is_relative_to(qa.BASE.parent / "evidence"):
        raise RuntimeError("Use development storage")
    if action == "preview":
        from certification_gate import preview
        return preview(HOME, 3580, 3581, 8300, __file__)
    if action == "init":
        seed.create_database(DB)
    seed.configure(DB)
    from django.conf import settings
    from django.core.management import call_command
    from django.db import transaction
    from django.utils import timezone
    from apps.users import governance as g, lifecycle
    from apps.users.models import User

    settings.FRONTEND_URL = "http://127.0.0.1:3580"
    settings.CSRF_TRUSTED_ORIGINS = [settings.FRONTEND_URL]
    settings.MEDIA_ROOT = HOME / "media"
    if action == "serve":
        return call_command("runserver", "127.0.0.1:8300", use_reloader=False, verbosity=0)
    if action != "init":
        raise ValueError(action)
    call_command("migrate", interactive=False, verbosity=0)
    private = Path(os.environ["LOCALAPPDATA"]) / "TCareer-Classroom-Private" / DB
    private.mkdir(parents=True,exist_ok=False)
    with transaction.atomic():
        people = {}
        for label, name in (("requester","Avery Lane"),("approver","Rowan Brooks"),
                            ("director","Jordan Bell"),("editor","Nina Park")):
            password = secrets.token_urlsafe(28)
            with (private / (label+".txt")).open("x",encoding="ascii") as stream:
                stream.write(password)
            manager = User.objects.create_superuser if label in ("requester","approver") else User.objects.create_user
            people[label] = manager(email=label+"@g4.example.test",password=password,full_name=name,
                                    is_email_verified=True,role="admin" if label in ("requester","approver") else "internal")
        root, second, director, editor = people.values()
        for holder, role in [(director,"academic_director"),(editor,"academic_author")]:
            g.attest(root,holder.pk,"verified","qa_fixture","Isolated G4 demonstration")
            row = g.invite(root,holder.pk,"academic",role,"general",[],reason="G4 synthetic onboarding",
                ends_at=timezone.now()+timedelta(days=14) if holder==editor else None)
            lifecycle.decide(second,row.requests.get().pk,"approve","Checked teaching scope")
            _,challenge=g.invitation(holder,row.pk)
            post,_=g.invitation(holder,row.pk,challenge)
            if holder==director:
                lead=post
        lifecycle.change(root,dict(post=post.pk,token=post.version,kind="reporting",lead=lead.pk,
                                   responsibility="General English resources",reason="Teaching allocation"))
        lifecycle.change(root,dict(post=post.pk,token=post.version,kind="review",reason="Review academic access"))
        lifecycle.change(root,dict(post=lead.pk,token=lead.version,kind="delegate",roles=["academic_reviewer"],
                                   ends_at=timezone.now()+timedelta(days=5),reason="Cover reviewer appointments"))
        for name,kind in [("Sam Lee","academic_reviewer"),("Ari West","academic_publisher")]:
            holder = User.objects.create_user(email=kind+"@g4.example.test",password=None,full_name=name,
                                              is_email_verified=True,role="internal")
            g.attest(root,holder.pk,"verified","qa_fixture","Local only")
            g.invite(root,holder.pk,"academic",kind,"general" if name=="Sam Lee" else "business",[],
                     reason="Editorial capacity review")
    print("Local G4 fixtures ready:",private)


if __name__=="__main__":
    main(sys.argv[1])
