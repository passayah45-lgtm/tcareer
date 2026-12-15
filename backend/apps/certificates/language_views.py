from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import serializers as s
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.profiles.education_models import ProfessionalCategory
from apps.profiles.learning_languages import describe, programmes
from common.english import EnglishView, StrictInput, validated
from . import certification as flow
from .models import CertificationStart, LanguageCredential
from .services import CertificateService
from .standards import available, grants, revisions


class Protected(EnglishView):
    permission_classes = [IsAuthenticated]


def summary(row):
    data = row.standards
    return dict(id=row.pk, edition=row.edition, state=row.state, available=available(row),
                skills=[dict(skill=i["skill"], weight=i["weight"], minimum=i["minimum"],
                             human="rubric" in i) for i in data["skills"]],
                **{key: data[key] for key in ("title", "description", "kind", "scale", "language", "code",
                   "category", "level", "threshold", "attempts", "prerequisite", "institution")})


def result_data(attempt):
    submission = getattr(attempt, "submission", None)
    result = getattr(submission, "result", None)
    award = getattr(result, "credential", None)
    return dict(id=attempt.pk, ordinal=attempt.ordinal, started=attempt.created_at,
                status=("revoked" if hasattr(award, "revocation") else "issued") if award else
                       ("passed" if result.passed else "failed") if result else "evaluating" if submission else "started",
                number=award.cert_number if award else None, scores=result.scores if result else None,
                percentage=result.percentage if result else None)


def attempts():
    return CertificationStart.objects.select_related("submission__result__credential__revocation",
        "revision__language__language", "revision__category", "revision__framework", "revision__prerequisite")


class Catalogue(Protected):
    def get(self, request):
        user = request.user
        flow.student(user)
        history = []
        for attempt in attempts().filter(learner=user).order_by("-created_at"):
            data = result_data(attempt)
            data["programme"] = summary(attempt.revision)
            if data["status"] == "started" and flow.eligible(attempt.revision, user):
                data["tasks"] = [{key: q[key] for key in ("id", "prompt", "skill", "options") if key in q}
                                 for q in attempt.blueprint["skills"]]
            history.append(data)
        catalogue = []
        for row in revisions().filter(state="published", language__state="published",
                                      language__language__is_active=True).order_by("created_at"):
            latest = next((h for h in history if h["programme"]["id"] == row.pk), None)
            allowed = (flow.eligible(row, user) and user.pk not in (row.author_id, row.reviewer_id)
                       and not row.decisions.filter(actor=user).exists()
                       and (not latest or latest["status"] == "failed" and latest["ordinal"] < row.standards["attempts"]))
            catalogue.append(dict(**summary(row), register=allowed, ordinal=latest["ordinal"]+1 if latest else 1))
        return Response(dict(programmes=catalogue, history=history))


class Desk(Protected):
    def get(self, request):
        actor = request.user
        scope = grants(actor)
        if not scope:
            raise PermissionDenied()
        options, records, queue = [], [], []
        for lang in programmes().filter(language_id__in=scope, state__in=("preparation", "published"),
                                        language__is_active=True, framework__isnull=False):
            code = lang.language_id
            if "author" in scope[code]:
                options.append(dict(**describe(lang), reviewers=[
                    dict(id=u.pk, name=u.full_name, evaluate="evaluate" in grants(u)[code])
                    for u in flow.reviewers(code, actor)]))
        for row in revisions().filter(language__language_id__in=scope).order_by("-created_at"):
            roles = {role for role in scope[row.language.language_id] if flow.actor_allowed(row, actor, role)}
            if not roles:
                continue
            if roles.intersection({"author", "review", "publish"}) and (
                    "author" in roles or row.state not in ("draft", "changes")):
                actions = [k for k, (state, role, _) in flow.TRANSITIONS.items() if state == row.state and role in roles]
                data = dict(**summary(row), series=row.series, actions=actions, owned=row.author_id == actor.pk,
                            updated_at=row.updated_at, decisions=list(row.decisions.order_by("created_at")
                            .values("action", "remarks", "created_at")))
                if "author" in roles or "review" in roles and row.state == "submitted":
                    data["items"] = row.standards["skills"]
                if "author" in roles and row.state in ("changes", "published", "withdrawn") and not (
                        revisions().filter(series=row.series, edition__gt=row.edition).exists()):
                    data.update(revise=True, category_id=row.category_id, reviewer=row.reviewer_id,
                                prerequisite_id=row.prerequisite_id)
                records.append(data)
            if not roles.intersection({"evaluate", "issue", "revoke"}):
                continue
            for attempt in attempts().filter(revision=row, submission__isnull=False).exclude(learner=actor):
                data = result_data(attempt)
                status = data["status"]
                action = {"passed": "issue", "issued": "revoke", "evaluating": "evaluate"}.get(status)
                if action not in roles or action != "revoke" and not flow.eligible(row, attempt.learner):
                    continue
                if action == "evaluate":
                    data["writing"] = [dict(prompt=q["prompt"], rubric=q["rubric"],
                        response=attempt.submission.responses[q["id"]]) for q in attempt.blueprint["skills"]
                        if "rubric" in q]
                queue.append(dict(**data, action=action, title=row.standards["title"], edition=row.edition))
        categories = list(ProfessionalCategory.objects.filter(archived=False).values("id", "name")) if options else []
        responsibilities = [dict(code=lang.language_id, name=lang.display_name,
                                 actions=sorted(set(scope[lang.language_id])))
                            for lang in programmes().filter(language_id__in=scope)]
        return Response(dict(languages=options, responsibilities=responsibilities,
                             categories=categories, records=records, queue=queue))

    def post(self, request):
        if not any("author" in roles for roles in grants(request.user).values()):
            raise PermissionDenied()
        return Response(summary(flow.prepare(request.user, request.data)), status=201)


class DecisionInput(StrictInput):
    action = s.ChoiceField(choices=list(flow.TRANSITIONS))
    remarks = s.CharField(required=False, default="", allow_blank=True, max_length=600)


class Decision(Protected):
    def post(self, request, pk):
        flow.decide(request.user, pk, **validated(DecisionInput, request.data))
        return Response({"saved": True})


class Registration(StrictInput):
    ordinal = s.IntegerField(min_value=1, max_value=20)


class Start(Protected):
    def post(self, request, pk):
        attempt = flow.start(request.user, pk, **validated(Registration, request.data))
        return Response({"id": attempt.pk})


class Submission(StrictInput):
    answers = s.DictField()


class Submit(Protected):
    def post(self, request, pk):
        flow.submit(request.user, pk, validated(Submission, request.data)["answers"])
        return Response({"saved": True})


class Mark(DecisionInput):
    action = s.ChoiceField(choices=("evaluate", "issue", "revoke"))
    marks = s.DictField(child=s.IntegerField(min_value=0, max_value=100), required=False, default=dict)


class Outcome(Protected):
    def post(self, request, pk):
        fields = validated(Mark, request.data)
        if fields["action"] == "issue":
            CertificateService.issue_demonstration(request.user, pk)
        else:
            flow.adjudicate(request.user, pk, **fields)
        return Response({"saved": True})


class Download(Protected):
    def get(self, request, pk):
        from .document import render
        flow.student(request.user)
        award = get_object_or_404(LanguageCredential, result__submission__start_id=pk, learner=request.user,
                                  revocation__isnull=True)
        content = render(award, settings.FRONTEND_URL)
        if not content:
            return Response({"detail": "PDF unavailable. Please try again later."}, status=503)
        return HttpResponse(content, content_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{award.cert_number}.pdf"'})
