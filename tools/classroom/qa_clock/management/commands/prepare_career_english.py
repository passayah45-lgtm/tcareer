"""Explicit local demonstration only; no staff appointments, certificates or learner attempts."""
from uuid import NAMESPACE_URL, uuid5
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from rest_framework.test import APIRequestFactory, force_authenticate
from apps.courses.models import Course, CourseReview, Lesson
from apps.courses.services import CourseService
from apps.profiles.academics import Desk
from apps.profiles.education_models import AcademicItem, ProfessionalCategory
from apps.profiles.qa_timing import model

EXAMPLES = [
    ("education-and-research","Museum labels","visitor","A visitor is someone who comes to the exhibition."),
    ("logistics-and-transportation","Delivery updates","arrival","The arrival time tells us when the shipment is expected."),
]


class Command(BaseCommand):
    @transaction.atomic
    def handle(self, **options):
        if not model() or settings.DATABASES["default"]["NAME"] != "tcareer_classroom_dev":
            raise CommandError("Use the isolated acceptance database only.")
        self.prepare_examples()

    def prepare_examples(self):
        teacher=get_user_model().objects.get(email="instructor-qa-moveeducation@classroom.example.test")
        users={role:get_user_model().objects.get(email=f"academic-{role}-qa@classroom.example.test")
               for role in ("author","review","publish")}
        def post(role, data, pk=None):
            req=APIRequestFactory().post("/",data,format="json")
            force_authenticate(req,user=users[role])
            res=Desk.as_view()(req,**({"pk":pk} if pk else {}))
            if res.status_code not in (200,201):
                raise CommandError(f"QA editorial action {role} did not pass ({res.status_code}).")
            return res.data
        def publish(kind,content):
            record=post("author",{"kind":kind,"content":content})
            for role,action in [("author","submit"),("review","approve"),("publish","publish")]:
                record=post(role,{"action":action,"token":record["token"]},record["id"])
            return AcademicItem.objects.get(pk=record["id"])
        for seed,title,word,example in EXAMPLES:
            pk=uuid5(NAMESPACE_URL,"local-tcareer-batch9/"+seed)
            if Course.objects.filter(pk=pk).exists():
                continue  # Atomic first run; never overwrite later acceptance edits or archives.
            cat=ProfessionalCategory.objects.get(seed_key=seed,archived=False)
            objective=f"Use the word '{word}' in a professional English sentence."
            label="Demo: "+title
            c=Course.objects.create(id=pk,title=label+" English",instructor=teacher,short_description=objective,
                description="Local QA only. "+example,what_you_learn=[objective],requirements=["Basic written English"])
            Lesson.objects.create(course=c,title=label+" vocabulary",lesson_type="text",content=example,
                is_published=True,published_version=1,review_status="published")
            CourseReview.objects.create(course=c,status="approved",reviewer=users["review"],submitted_by=teacher,
                                        comments="Isolated synthetic QA review; not an academic endorsement.")
            CourseService.publish_course(c,teacher)
            meta=dict(level="A2",pathway="business",skills=["vocabulary"],objective=objective,
                professional_categories=[str(cat.pk)],source="Original local QA example",licence="Local QA demonstration only")
            resource=publish("resource",dict(meta,title=label+" practice",definition=dict(title=label,kind="grammar",
                instructions="Complete the sentence.",content=dict(questions=[dict(kind="blank",prompt=example.replace(word,"___",1),
                    expected=[word],explanation=example)]))))
            publish("curriculum",dict(meta,title=label+" pathway",audience="English learners",completion="Complete the vocabulary practice.",
                professional_courses=[str(c.pk)],modules=[dict(title=title,objective=objective,resources=[str(resource.live.practice_id)])]))
            self.stdout.write(label+" prepared.")
