"""Transactional local demonstration. No LMS enrollment, credit, email, payment or storage side effects."""
from uuid import uuid4

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.assessments.services import QuizService
from apps.profiles.education_models import ProfessionalCategory
from apps.profiles.language_access import programme
from apps.users.models import User
from apps.users.staff_models import StaffAppointment
from common.audit import AuditService
from common.english import conflict, require_role, validated
from .models import (CertificationDecision, CertificationResult, CertificationRevision,
                     CertificationStart, CertificationSubmission, CredentialRevocation, LanguageCredential)
from .standards import Blueprint, available, enabled, grants, require, revisions


def audit(actor, action, target):
    if not AuditService.record(actor=actor, action="certification_" + action, target=target):
        raise RuntimeError("Certification audit was not recorded.")


def check(condition, message="This record has changed. Refresh and try again."):
    if not condition:
        conflict("certification_conflict", message)


def student(actor):
    if not enabled():
        raise PermissionDenied()
    require_role(actor, "student")


def reviewers(code, actor):
    ids = StaffAppointment.objects.filter(role="academic_reviewer", state="active",
        department_id="academic", pathway="").values("holder_id")
    return [u for u in User.objects.filter(pk__in=ids, is_active=True).exclude(pk=actor.pk)
            if "review" in grants(u).get(code, [])]


def actor_allowed(row, actor, action):
    if action == "author":
        return row.author_id == actor.pk
    if action in ("review", "evaluate"):
        return row.reviewer_id == actor.pk and row.author_id != actor.pk
    return actor.pk not in (row.author_id, row.reviewer_id)


def authorize(row, actor, action):
    require(actor, row.language.language_id, action)
    if not actor_allowed(row, actor, action):
        raise PermissionDenied()


def transition(row, actor, action, state, remarks=""):
    row.state = state
    row.save(update_fields=["state", "updated_at"])
    event = CertificationDecision.objects.create(revision=row, actor=actor, action=action, remarks=remarks)
    audit(actor, action, event)


@transaction.atomic
def prepare(actor, payload):
    data = validated(Blueprint, payload)
    code = data.pop("language")
    require(actor, code, "author")
    language = programme(code, preparing=True, lock=True)
    if data["level"] not in language.framework.levels:
        raise ValidationError({"level": "Choose a level from this language's current scale."})
    reviewer = get_object_or_404(User, pk=data.pop("reviewer"))
    if reviewer not in reviewers(code, actor):
        raise PermissionDenied()
    if any("rubric" in item for item in data["skills"]):
        require(reviewer, code, "evaluate")
    series, edition = uuid4(), 1
    if "previous" in data:
        old = get_object_or_404(revisions().select_for_update(of=("self",)), pk=data.pop("previous"),
                                language=language, author=actor)
        check(old.state in ("changes", "withdrawn", "published") and
              not CertificationRevision.objects.filter(series=old.series, edition__gt=old.edition).exists())
        series, edition = old.series, old.edition + 1
    category = prerequisite = None
    if "category" in data:
        category = get_object_or_404(ProfessionalCategory, pk=data.pop("category"), archived=False)
    if "prerequisite" in data:
        prerequisite = get_object_or_404(revisions(), pk=data.pop("prerequisite"), language=language,
                                         state="published")
        check(prerequisite.series != series and available(prerequisite))
    for item in data["skills"]:
        item["id"] = str(uuid4())
    data.update(language=language.display_name, code=code, scale=language.framework.name,
                category=category.name if category else "", institution="T-Career · Local demonstration",
                prerequisite=prerequisite.standards["title"] if prerequisite else "",
                rule="weighted-skills-rounded-v1")
    row = CertificationRevision.objects.create(language=language, framework=language.framework, series=series,
        edition=edition, standards=data, category=category, prerequisite=prerequisite, reviewer=reviewer, author=actor)
    audit(actor, "prepare", row)
    return row


TRANSITIONS = {
    "submit": ("draft", "author", "submitted"),
    "return": ("submitted", "review", "changes"),
    "approve": ("submitted", "review", "approved"),
    "publish": ("approved", "publish", "published"),
    "withdraw": ("published", "publish", "withdrawn"),
    "archive": ("withdrawn", "publish", "archived"),
}


@transaction.atomic
def decide(actor, pk, action, remarks):
    row = get_object_or_404(revisions().select_for_update(of=("self",)), pk=pk)
    before, role, state = TRANSITIONS[action]
    authorize(row, actor, role)
    check(row.state == before)
    if action in ("return", "withdraw") and not remarks:
        raise ValidationError({"remarks": "Explain this decision."})
    if action == "publish":
        require(row.reviewer, row.language.language_id, "review")
        check(row.language.framework_id == row.framework_id and row.language.state == "published"
              and row.language.language.is_active and not (row.category and row.category.archived)
              and row.decisions.filter(action="approve", actor=row.reviewer).exists())
        for old in CertificationRevision.objects.select_for_update().filter(series=row.series, state="published"):
            check(old.edition < row.edition)
            authorize(old, actor, "publish")
            transition(old, actor, "withdraw", "withdrawn", "Replaced by a new approved revision.")
    transition(row, actor, action, state, remarks)


def eligible(row, learner):
    return available(row) and (not row.prerequisite_id or LanguageCredential.objects.filter(
        learner=learner, revision_id=row.prerequisite_id, revocation__isnull=True).exists())


def digest(data):
    return QuizService.snapshot_digest(data["rule"], data["threshold"], data)


@transaction.atomic
def start(actor, pk, ordinal):
    student(actor)
    row = get_object_or_404(revisions().select_for_update(of=("self",)), pk=pk, state="published")
    if not eligible(row, actor) or actor.pk in (row.author_id, row.reviewer_id) or row.decisions.filter(actor=actor).exists():
        raise PermissionDenied()
    previous = row.starts.filter(learner=actor).order_by("-ordinal").first()
    if previous and previous.ordinal == ordinal:
        return previous
    check(ordinal == (previous.ordinal + 1 if previous else 1) and ordinal <= row.standards["attempts"])
    if previous:
        check(hasattr(previous, "submission") and hasattr(previous.submission, "result")
              and not previous.submission.result.passed)
    attempt = row.starts.create(learner=actor, ordinal=ordinal, blueprint=row.standards, digest=digest(row.standards))
    audit(actor, "start", attempt)
    return attempt


def grade(submission, evaluator=None, marks=None, rationale=""):
    data = submission.start.blueprint
    scores = {}
    for item in data["skills"]:
        if "rubric" in item:
            if evaluator is None:
                return
            score = marks[item["skill"]]
        else:
            _, score = QuizService.grade_choices([item], submission.responses)
        scores[item["skill"]] = score
    overall = round(sum(scores[q["skill"]] * q["weight"] for q in data["skills"]) / 100)
    passed = overall >= data["threshold"] and all(scores[q["skill"]] >= q["minimum"] for q in data["skills"])
    return CertificationResult.objects.create(submission=submission, evaluator=evaluator, rationale=rationale,
                                                scores=scores, percentage=overall, passed=passed)


@transaction.atomic
def submit(actor, pk, responses):
    student(actor)
    attempt = get_object_or_404(CertificationStart, pk=pk, learner=actor)
    row = revisions().select_for_update(of=("self",)).get(pk=attempt.revision_id)
    if not eligible(row, actor):
        raise PermissionDenied()
    check(attempt.digest == digest(row.standards) == digest(attempt.blueprint))
    questions = attempt.blueprint["skills"]
    if not isinstance(responses, dict) or set(responses) != {q["id"] for q in questions}:
        raise ValidationError({"answers": "Respond to every assigned task."})
    for q in questions:
        value = responses[q["id"]]
        if "rubric" in q:
            valid = isinstance(value, str) and value.strip() and len(value) <= 4000 and "\x00" not in value
        else:
            valid = type(value) is int and 0 <= value < len(q["options"])
        if not valid:
            raise ValidationError({"answers": "Check your " + q["skill"] + " response."})
    if hasattr(attempt, "submission"):
        check(attempt.submission.responses == responses)
        return
    submission = CertificationSubmission.objects.create(start=attempt, responses=responses)
    grade(submission)
    audit(actor, "submit_answers", submission)


@transaction.atomic
def adjudicate(actor, pk, action, remarks, marks):
    attempt = get_object_or_404(CertificationStart, pk=pk)
    row = revisions().select_for_update(of=("self",)).get(pk=attempt.revision_id)
    authorize(row, actor, action)
    if attempt.learner_id == actor.pk:
        raise PermissionDenied()
    check(hasattr(attempt, "submission"))
    submission = attempt.submission
    if action == "revoke":
        if not remarks:
            raise ValidationError({"remarks": "A reason for revocation is required."})
        award = get_object_or_404(LanguageCredential, result__submission=submission)
        check(not hasattr(award, "revocation"))
        record = CredentialRevocation.objects.create(credential=award, actor=actor, reason=remarks)
    else:
        check(eligible(row, attempt.learner) and attempt.learner.is_active
              and attempt.digest == digest(row.standards) == digest(attempt.blueprint))
        if action == "evaluate":
            expected = {q["skill"] for q in attempt.blueprint["skills"] if "rubric" in q}
            if not expected or not remarks or set(marks) != expected:
                raise ValidationError({"remarks": "Include the required marks and an evaluation rationale."})
            check(not hasattr(submission, "result"))
            record = grade(submission, actor, marks, remarks)
        else:
            check(hasattr(submission, "result") and submission.result.passed
                  and row.decisions.filter(action="publish").exists())
            if hasattr(submission.result, "credential"):
                return
            from .services import _generate_cert_number
            check(action == "issue" and bool(attempt.learner.full_name.strip()))
            data = attempt.blueprint
            snapshot = {k: data[k] for k in ("title", "language", "level", "scale", "category", "institution")}
            snapshot.update(name=attempt.learner.full_name, skills=list(submission.result.scores),
                            revision=row.edition, digest=attempt.digest)
            record = LanguageCredential.objects.create(result=submission.result, issuer=actor,
                revision=row, learner=attempt.learner, evidence=snapshot,
                cert_number=_generate_cert_number(demonstration=True))
    audit(actor, action, record)
