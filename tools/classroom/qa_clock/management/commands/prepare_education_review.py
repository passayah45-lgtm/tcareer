"""Opt-in local acceptance fixtures. Not installed by production settings or migrations."""
from datetime import timedelta
import json
import os
from pathlib import Path
import secrets
from uuid import NAMESPACE_URL, uuid5

from django.conf import settings
from django.contrib.auth.models import Permission
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from apps.courses.models import Course, Lesson
from apps.profiles.activity_content import Definition
from apps.profiles.booking_models import TrialBooking
from apps.profiles.classroom_models import LessonFinding
from apps.profiles.education_models import EnglishResource
from apps.profiles.english_offers import published
from apps.profiles.models import LearnerLanguageProfile
from apps.profiles import qa_timing
from apps.users.models import User
from classroom_demo import prepare


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("--automation", action="store_true")

    @transaction.atomic
    def handle(self, *args, automation=False, **opts):
        clock = qa_timing.model()
        if not clock or settings.DATABASES["default"]["NAME"] != "tcareer_classroom_dev":
            raise CommandError("The isolated local classroom database is required.")
        private = Path(os.environ["LOCALAPPDATA"]) / "TCareer-Classroom-Private"
        pair = "qa-moveeduauto" if automation else "qa-moveeducation"
        ident = lambda name: uuid5(NAMESPACE_URL, "tcareer-local-education/"+pair+"/"+name)
        email = lambda role: f"{role}-{pair}@classroom.example.test"
        if not User.objects.filter(email=email("instructor")).exists():
            prepare(private, pair, identities_only=True)
        teacher = User.objects.get(email=email("instructor"))
        learner = User.objects.get(email=email("student"))
        offer = published().get(instructor__user=teacher,price=0)
        cred = private / f"moderator-{pair}.json"
        if not cred.exists():
            if User.objects.filter(email=email("moderator")).exists():
                raise CommandError("Existing moderator credential missing; refusing to reset it.")
            with cred.open("x") as out:
                json.dump(dict(email=email("moderator"),password=secrets.token_urlsafe(32)),out)
        moderator = User.objects.filter(email=email("moderator")).first()
        if moderator is None:
            moderator = User.objects.create_user(email("moderator"),password=json.loads(cred.read_text())["password"],
                role="student",full_name="Education moderation demo",is_staff=True)
            moderator.user_permissions.add(Permission.objects.get(content_type__app_label="profiles",codename="moderate_teacher_rating"))
        now=timezone.now()
        LearnerLanguageProfile.objects.get_or_create(user=learner,language=offer.language,defaults=dict(
            current_level="A2",target_level="B1",skills=["speaking","grammar"],goal="conversation",timezone="Africa/Conakry"))
        course,_=Course.objects.get_or_create(pk=ident("course"),defaults=dict(instructor=teacher,
            slug="local-english-requests-"+pair,title="Demo: English for everyday requests",short_description="Ask for information politely.",
            description="Local demonstration of the English LMS pathway. Not a certified course.",level="beginner",
            status="published",price=0,what_you_learn=["Make a polite request"]))
        Lesson.objects.get_or_create(pk=ident("lesson"),defaults=dict(course=course,title="Asking for directions",
            position=1,lesson_type="text",is_published=True,content="Could you tell me where the station is? Notice how 'could you' opens a polite request. Write a question about a bus stop."))
        def material(key,title,category,kind=None,content=None):
            definition={}
            if kind:
                form=Definition(data=dict(title=title,kind=kind,content=content));form.is_valid(raise_exception=True)
                definition=form.validated_data
            EnglishResource.objects.get_or_create(pk=ident(key),defaults=dict(title="Demo: "+title,course=course if not kind else None,
                category=category,objective="conversation",level="A2",definition=definition,local_qa=True,
                author=teacher,reviewer=moderator,approved_at=now))
        material("mapping","English for everyday requests","conversation")
        material("grammar","A polite request","grammar","grammar",dict(questions=[dict(kind="blank",prompt="Could you __ me the way?",expected=["show","tell"],explanation="Use a base verb after could.")]))
        material("words","Words for directions","vocabulary","flashcards",dict(cards=[dict(word="junction",definition="A place where roads meet.",example="Turn left at the junction.")]))
        material("reading","Read a notice","reading","reading",dict(passage_title="Station notice",passage="On Sunday the first train leaves at nine instead of eight.",
            questions=[dict(kind="choice",prompt="When does the first Sunday train leave?",choices=["Eight","Nine"],expected=["Nine"])]))
        material("writing","Write an invitation","writing","quiz",dict(questions=[dict(kind="short",prompt="Invite a new colleague to lunch in two sentences.")]))
        material("speaking","Explain a route","speaking","speaking",dict(topic="Describe how to reach the nearest station.",duration_minutes=2,criteria="Check the order of your directions."))
        start=now-timedelta(days=2)
        booking,_=TrialBooking.objects.get_or_create(pk=ident("completed"),defaults=dict(instructor=offer.instructor,learner=learner,
            offer=offer,teacher_name=offer.display_name,start=start,end=start+timedelta(minutes=30),status="completed",minutes=30,
            price=0,currency="USD",offer_revision=offer.revision,teacher_timezone="UTC",learner_timezone="Africa/Conakry"))
        clock.objects.get_or_create(booking=booking,defaults=dict(wait_until=booking.end,started_at=booking.start))
        LessonFinding.objects.get_or_create(booking=booking,scheduled_start=booking.start,defaults=dict(closed_at=booking.end,policy_percent=70,
            original_seconds=1650,outcome="attended"))
        self.stdout.write(f"Local educational QA pair: {pair}. Course: /courses/{course.slug}. No ratings created.")
