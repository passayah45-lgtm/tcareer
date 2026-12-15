"""Local certification policy: a current appointment AND an explicit operation grant."""
from django.conf import settings
from django.db.models import F
from rest_framework import serializers as s
from rest_framework.exceptions import PermissionDenied

from apps.profiles.language_access import mandates
from common.english import StrictInput
from .models import CertificationMandateDecision, CertificationRevision

ROLES = {"author": "academic_author", "review": "academic_reviewer", "evaluate": "academic_reviewer",
         "publish": "academic_publisher", "issue": "academic_publisher", "revoke": "academic_publisher"}
SKILLS = ("reading", "listening", "writing", "speaking", "grammar", "vocabulary", "pronunciation")
UNAVAILABLE = {"listening", "speaking", "pronunciation"}


def enabled():
    return (getattr(settings, "CERTIFICATION_DEMO", False) is True
            and settings.DEPLOY_ENVIRONMENT == "test"
            and settings.FRONTEND_URL in ("http://127.0.0.1:3550", "http://localhost:3550",
                                          "http://127.0.0.1:3556", "http://127.0.0.1:3558"))


def grants(user):
    if not enabled() or not user.is_authenticated or not user.is_active or user.is_superuser or user.role == "internal":
        return {}
    # Only an unrestricted academic subject appointment can cover a whole programme.
    # Neither an organization membership nor an offer-review mandate is a substitute.
    permissions = set(user.user_permissions.filter(content_type__app_label="certificates",
        content_type__model="certificationrevision").values_list("codename", flat=True))
    scopes = mandates(user).filter(appointment__pathway="", appointment__accepted_at__isnull=False)
    # Select the latest decision before checking its outcome: a revocation must
    # shadow a confirmation, even when the account still has the Django permission.
    decisions = CertificationMandateDecision.objects.filter(
        scope__in=scopes, holder=user, appointment=F("scope__appointment_id"),
        language=F("scope__programme__language_id"), appointment_version=F("scope__appointment_version"),
    ).order_by("scope_id", "operation", "-id").distinct("scope_id", "operation")
    result = {}
    for code, role, action, decision in decisions.values_list(
            "language_id", "appointment__role", "operation", "decision"):
        if decision == "confirmed" and ROLES[action] == role and "certify_" + action in permissions:
            result.setdefault(code, []).append(action)
    return result


def require(user, code, action):
    if action not in grants(user).get(code, []):
        raise PermissionDenied()


class Skill(StrictInput):
    skill = s.ChoiceField(choices=SKILLS)
    weight = s.IntegerField(min_value=1, max_value=100)
    minimum = s.IntegerField(min_value=0, max_value=100)
    prompt = s.CharField(max_length=700)
    options = s.ListField(child=s.CharField(max_length=180), min_length=2, max_length=6, required=False)
    correct_index = s.IntegerField(min_value=0, required=False)
    rubric = s.CharField(max_length=600, required=False)

    def validate(self, data):
        if data["skill"] in UNAVAILABLE | {"writing"}:
            if "options" in data or "correct_index" in data or not data.get("rubric"):
                raise s.ValidationError("Provide a human assessment rubric, not an answer key.")
        else:
            options = data.get("options", [])
            if ("rubric" in data or data.get("correct_index", 99) >= len(options)
                    or len(set(options)) != len(options)):
                raise s.ValidationError("Supply distinct choices and a valid correct answer.")
        return data


class Blueprint(StrictInput):
    language = s.CharField(max_length=10)
    title = s.CharField(max_length=100)
    description = s.CharField(max_length=500)
    kind = s.ChoiceField(choices=("proficiency", "professional"))
    category = s.UUIDField(required=False)
    level = s.CharField(max_length=80)
    threshold = s.IntegerField(min_value=1, max_value=100)
    attempts = s.IntegerField(min_value=1, max_value=20)
    skills = Skill(many=True, min_length=1, max_length=len(SKILLS))
    reviewer = s.UUIDField()
    prerequisite = s.UUIDField(required=False)
    previous = s.UUIDField(required=False)

    def validate(self, data):
        skills = data["skills"]
        if sum(i["weight"] for i in skills) != 100 or len({i["skill"] for i in skills}) != len(skills):
            raise s.ValidationError({"skills": "Use each skill once and weights totalling 100%."})
        if (data["kind"] == "professional") != ("category" in data):
            raise s.ValidationError({"category": "Only a professional programme requires a category."})
        return data


def available(row):
    return (row.state == "published" and row.language.state == "published" and row.language.language.is_active
            and row.language.framework_id == row.framework_id and not (row.category and row.category.archived)
            and not any(i["skill"] in UNAVAILABLE for i in row.standards["skills"]))


def revisions():
    return CertificationRevision.objects.select_related("language__language", "framework", "category",
                                                         "reviewer", "prerequisite")
