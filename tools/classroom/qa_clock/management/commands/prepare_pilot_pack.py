"""Explicit, atomic, local-only rehearsal of the academic publication workflow."""
from collections import defaultdict
from copy import deepcopy

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.profiles.academics import Desk, PERMISSIONS, checked_content
from apps.profiles.education_models import AcademicItem
from apps.users.models import User
from qa_clock.pilot_pack import AUDIO_DRAFTS, MODULES, PRONUNCIATION_DRAFTS, SUPPLEMENTS


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("--publish-qa", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        db = settings.DATABASES["default"]
        if not options["publish_qa"] or (
            settings.SETTINGS_MODULE, getattr(settings, "CLASSROOM_REVIEW_CLOCK", False), db["NAME"], db["HOST"]
        ) != ("classroom_settings", True, "tcareer_classroom_dev", "127.0.0.1"):
            raise CommandError("Requires the isolated QA database and explicit --publish-qa.")
        actors = {role: User.objects.get(email=f"academic-{role}-qa@classroom.example.test", is_active=True)
                  for role in PERMISSIONS}
        if len({u.pk for u in actors.values()}) != 3:
            raise CommandError("Three distinct authorized academic roles are required.")
        totals = defaultdict(int)

        def request(role, data, pk=None):
            req = APIRequestFactory().post("/api/v1/english/study/academic/desk/", data, format="json")
            force_authenticate(req, user=actors[role])
            res = Desk.as_view()(req, **({"pk": pk} if pk else {}))
            if res.status_code not in (200, 201):
                raise CommandError(f"Pilot fixture failed academic validation: {res.data}")
            return res.data

        def material(kind, title, level, skills, objective, extra, *, publish=True, path="general"):
            title = ("Pilot demo: " if publish else "Pilot draft: ") + title
            content = dict(title=title, level=level, pathway=path, skills=skills, topic=objective,
                           objective=objective, description="Local pilot manuscript. Proposed level; not an accredited assessment.",
                           source="Original T-Career pilot manuscript; no external excerpts.",
                           licence="Internal QA evaluation only. Production rights and academic review pending.", **extra)
            matches = AcademicItem.objects.filter(author=actors["author"], local_qa=True, kind=kind,
                        decisions__action="create", decisions__snapshot__title=title).distinct()
            if matches.exists():
                item = matches.get()
                if bool(item.live_id) != publish or item.draft != checked_content(content, kind):
                    raise CommandError(f"Existing material differs; preserving it unchanged: {title}")
                totals["preserved"] += 1
                return item
            state = request("author", dict(kind=kind, content=content))
            if publish:
                for role, action in (("author", "submit"), ("review", "approve"), ("publish", "publish")):
                    state = request(role, dict(action=action, token=state["token"]), state["id"])
            totals["published for QA" if publish else "held draft"] += 1
            return AcademicItem.objects.get(pk=state["id"], local_qa=True)

        lessons = defaultdict(list)
        dialogue = []
        for m in MODULES + SUPPLEMENTS:
            body, extra = deepcopy(m.content), deepcopy(m.extra)
            if m.kind == "grammar":
                q = body["questions"].pop()
                bank = material("question", m.title + " - a closer look", m.level, [m.skill], m.objective,
                                dict(question=q, difficulty="standard"))
                extra.update(bank=[str(bank.live_id)], attempt_limit=2 if m.level == "A1" else 3)
            definition = dict(kind=m.kind, title=m.title, instructions=m.instructions, content=body)
            r = material("resource", m.title, m.level, [m.skill], m.objective, dict(definition=definition, **extra))
            module = dict(title=m.title, objective=m.objective, resources=[str(r.live.practice_id)])
            if m in MODULES:
                lessons[m.level].append(module)
            else:
                lessons[m.level][-1]["resources"].extend(module["resources"])
            if m.skill == "speaking" and m.level == "A1":
                dialogue.append(module)
        for level, modules in lessons.items():
            material("curriculum", level + " everyday English", level, list(dict.fromkeys(m.skill for m in MODULES if m.level == level)),
                     "Communicate in everyday situations using the linked tasks.",
                     dict(audience="English learners seeking practical guided study.", entry_level=level,
                          completion="Finish each linked practice and review your responses. This is not an award or CEFR result.",
                          modules=modules))
        material("curriculum", "First conversations", "A1", ["speaking"], "Take part in three short everyday exchanges.",
                 dict(audience="Beginning conversational English learners.", entry_level="A1", modules=dialogue,
                      completion="Rehearse each conversation and submit the linked speaking reflections."), path="conversation")
        for level,title,skill,obj,script,questions in AUDIO_DRAFTS:
            material("resource", title, level, [skill], obj, dict(transcript=script, definition=dict(
                title=title, kind="quiz", instructions="Listen for the main idea, then check the details.",
                content=dict(questions=questions))), publish=False)
        for level,title,obj,task,requirements in PRONUNCIATION_DRAFTS:
            material("resource", title, level, ["pronunciation"], obj, dict(guidance=requirements, definition=dict(
                title=title, kind="speaking", instructions="Use the reviewed model before rehearsing.",
                content=dict(topic=task, duration_minutes=2, criteria="Consider intelligibility, not accent imitation."))), publish=False)
        self.stdout.write(str(dict(totals)))
