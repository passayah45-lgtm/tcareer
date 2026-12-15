"""Explicit local acceptance fixtures. Not installed in the production settings."""
import json
import os
import secrets
from pathlib import Path
from datetime import datetime,timedelta,timezone
from uuid import uuid5,NAMESPACE_URL
from django.conf import settings
from django.contrib.auth.models import Permission
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from rest_framework.test import APIRequestFactory,force_authenticate
from apps.profiles.academics import Desk,PERMISSIONS,approved_audio
from apps.profiles.education_models import AcademicItem
from apps.users.models import User
from apps.profiles.booking_models import TrialBooking
from apps.profiles.models import LanguageTeachingOffer
from qa_clock.models import ReviewClock
from classroom_demo import prepare


class Command(BaseCommand):
    @transaction.atomic
    def handle(self,*args,**kwargs):
        db=settings.DATABASES["default"]
        if (settings.SETTINGS_MODULE,settings.CLASSROOM_REVIEW_CLOCK,db["NAME"],db["HOST"])!=(
                "classroom_settings",True,"tcareer_classroom_dev","127.0.0.1"):
            raise CommandError("Use the designated local academic acceptance database.")
        private=Path(os.environ["LOCALAPPDATA"])/"TCareer-Classroom-Private"
        prepare(private,"qa-suiteacademic",identities_only=True)
        teacher=User.objects.get(email="instructor-qa-suiteacademic@classroom.example.test",role="instructor")
        learner=User.objects.get(email="student-qa-suiteacademic@classroom.example.test",role="student")
        offer=LanguageTeachingOffer.objects.get(instructor__user=teacher,language_id="en",price=0)
        start=datetime(2026,11,1,10,tzinfo=timezone.utc)
        booking,created=TrialBooking.objects.get_or_create(pk=uuid5(NAMESPACE_URL,"tcareer:demo:batch3-homework"),
            defaults=dict(offer=offer,instructor=offer.instructor,learner=learner,teacher_name=offer.display_name,
                start=start,end=start+timedelta(minutes=30),minutes=30,price=0,currency=offer.currency_id,
                teacher_timezone="UTC",learner_timezone="UTC",status="completed",offer_revision=offer.revision))
        if booking.learner_id!=learner.pk or booking.instructor_id!=offer.instructor_id:
            raise CommandError("Existing lesson is not the designated academic fixture.")
        if created:ReviewClock.objects.create(booking=booking,started_at=start,wait_until=booking.end)
        self.stdout.write(f"Local homework demonstration lesson: {booking.pk}")
        people={}
        for k,permission in PERMISSIONS.items():
            name="academic-"+k+"-qa";email=name+"@classroom.example.test";file=private/(name+".json")
            if not file.exists():
                if User.objects.filter(email=email).exists():raise CommandError("Refusing to replace an existing identity.")
                with file.open("x") as f:json.dump(dict(email=email,password=secrets.token_urlsafe(32)),f)
            cred=json.loads(file.read_text())
            if cred["email"]!=email:raise CommandError("The fixture identity does not match.")
            user=User.objects.filter(email=email).first()
            if not user:
                user=User.objects.create_user(email,password=cred["password"],role="content_moderator",is_staff=True,full_name="Demo academic "+k)
                user.user_permissions.add(Permission.objects.get(content_type__app_label="profiles",codename=permission.split(".")[1]))
            if not user.is_staff or not user.check_password(cred["password"]) or not user.has_perm(permission):
                raise CommandError("Refusing to change existing staff access.")
            people[k]=user
        def post(role,body,pk=None):
            req=APIRequestFactory().post("/api/v1/english/study/academic/desk/",body,format="json")
            force_authenticate(req,user=people[role])
            res=Desk.as_view()(req,**({"pk":pk} if pk else {}))
            if res.status_code not in (200,201):raise CommandError("Fixture failed academic validation: "+str(res.data))
            return res.data
        def material(kind,title,level,path,skill,obj,extra,publish=True):
            title="Demo: "+title
            existing=AcademicItem.objects.filter(author=people["author"],local_qa=True,kind=kind,decisions__action="create",
                decisions__snapshot__title=title).first()
            if existing:return existing
            d=dict(title=title,level=level,pathway=path,skills=[skill],topic=obj,objective=obj,
                description="Local demonstration framework, pending independent academic validation.",
                source="Original T-Career QA example",licence="Internal demonstration only",**extra)
            i=post("author",dict(kind=kind,content=d))
            if publish:
                for who,action in (("author","submit"),("review","approve"),("publish","publish")):
                    i=post(who,dict(action=action,token=i["token"]),i["id"])
            return AcademicItem.objects.get(pk=i["id"])
        question=dict(kind="blank",prompt="I __ a new student.",expected=["am"],explanation="Use am with I.")
        bank=material("question","First-person be","A1","general","grammar","Choose a first-person verb.",
            dict(question=question,difficulty="introductory"))
        examples=[
            ("A1","general","grammar","Introducing yourself","Use be to introduce yourself.","grammar",
             dict(questions=[dict(kind="blank",prompt="We __ classmates.",expected=["are"])]),
             dict(rules="Use am with I, are with we.",examples="I am Mina. We are classmates.",bank=[str(bank.live_id)])),
            ("A2","conversation","vocabulary","A change of plan","Use reschedule in everyday conversation.","flashcards",
             dict(cards=[dict(word="reschedule",definition="Arrange a different time.",example="Can we reschedule our walk?")]),dict(part_of_speech="Verb")),
            ("B1","business","reading","A workshop update","Find a practical detail in a short workplace message.","reading",
             dict(passage_title="Change of venue",passage="Our workshop will begin in the library because the studio is being painted. Please bring your notebook.",
                  questions=[dict(kind="choice",prompt="Where will the workshop begin?",choices=["Library","Studio"],expected=["Library"],explanation="The studio is being painted.")]),{}),
            ("B2","interviews","speaking","Explain a decision","Give a supported answer in a job interview.","speaking",
             dict(topic="Describe a choice you made when a deadline changed.",criteria="Teacher review: clarity, relevance and support.",duration_minutes=3),{}),
            ("C1","academic","writing","Compare two interpretations","Distinguish evidence from inference in a paragraph.","quiz",
             dict(questions=[dict(kind="short",prompt="A library extended its hours and loans rose. Explain two possible reasons without claiming causation.")]),{}),
            ("C2","ielts","pronunciation","Stress and contrast","Use contrastive stress to clarify a nuanced claim.","speaking",
             dict(topic="Say 'I suggested a trial, not a rule.' twice, shifting the contrast. Explain how the listener's interpretation changes.",
                  duration_minutes=3,criteria="Teacher review of emphasis and intelligibility; not an exam score."),{}),
            ("B2","toefl","reading","Interpret a seminar notice","Identify a constraint in an academic notice.","reading",
             dict(passage_title="Seminar sign-up",passage="Anyone may attend the discussion. Only those who register by Friday can borrow a headset.",
                  questions=[dict(kind="choice",prompt="What requires advance registration?",choices=["Attending","Borrowing a headset"],expected=["Borrowing a headset"])]),{}),
            ("B2","toefl","listening","Follow a seminar announcement","Identify the reason for a schedule change.","quiz",
             dict(questions=[dict(kind="short",prompt="What changed and why?")]),dict(transcript="Our seminar will meet on Tuesday so that the visiting speaker can join us."))]
        if approved_audio("qa-seminar-invitation"):
            examples.append(("B1","academic","listening","Before the seminar","Distinguish the setup time from the start time.","quiz",
                dict(questions=[dict(kind="choice",prompt="When should someone needing projector help arrive?",
                    choices=["Nine thirty","Ten"],expected=["Nine thirty"],explanation="The seminar begins at ten, after setup.")]),
                dict(audio="qa-seminar-invitation",transcript="Our seminar starts at ten. Please arrive at nine thirty if you need help setting up the projector.")))
        for lvl,path,skill,title,obj,kind,content,extra in examples:
            r=material("resource",title,lvl,path,skill,obj,dict(definition=dict(title=title,kind=kind,instructions=obj,content=content),**extra),skill!="listening" or bool(extra.get("audio")))
            if not r.live_id:continue
            material("curriculum",lvl+" · "+title,lvl,path,skill,obj,dict(audience="English learners exploring "+path+" English.",
                entry_level=lvl,completion="Finish the linked practice and review your response. This demo does not award a qualification.",
                modules=[dict(title=title,objective=obj,resources=[str(r.live.practice_id)])]))
        self.stdout.write("Local academic fixtures ready. Existing decisions were preserved.")
