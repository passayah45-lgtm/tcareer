"""Programme metadata is separate from interface locale and private learning records."""
from datetime import timedelta
from unicodedata import normalize
from uuid import uuid4
from zoneinfo import ZoneInfo

from django.db import connection, transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers as s
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.assessments.models import PlacementAttempt, PlacementForm
from apps.audit.models import AuditLog
from apps.courses.models import Enrollment
from apps.geo.models import Language
from apps.users.models import User
from common.english import EnglishView, StrictInput, conflict, require_role, validated
from .academics import discovery
from .education_models import (AcademicItem, LearningLanguage, PracticeAttempt,
                               ProfessionalCategory, ProficiencyFramework)
from .english_offers import published
from .english_specialties import GOALS, SKILLS
from .english_study import demo, owned_attempts, resources
from .language_access import can_configure, mandates, public_learning, scopes
from .models import LanguageTeachingOffer, LearnerLanguageProfile
from .professional import course_options, live_career_courses


def programmes():
    return LearningLanguage.objects.select_related("language", "framework").order_by("position", "display_name", "pk")


def describe(row):
    return dict(code=row.language_id, name=row.display_name, native=row.native_name,
                direction=row.direction, script=row.script, description=row.description,
                framework=row.framework.name if row.framework else None,
                levels=row.framework.levels if row.framework else [])


def internal(row):
    return dict(**describe(row), version=row.version, position=row.position,
                state=row.state, framework_id=row.framework_id)


class Scale(StrictInput):
    name = s.CharField(max_length=80)
    levels = s.ListField(child=s.CharField(max_length=32), min_length=1, max_length=40)

    def validate_levels(self, values):
        if len(set(v.casefold() for v in values)) != len(values):
            raise s.ValidationError("Use distinct levels in ascending order.")
        return values


def catalogue_name(value):
    return " ".join(normalize("NFKC", value).casefold().split())


def private_route():
    # Private-use tag, not a claim of ISO registration. Called under the catalogue lock.
    for _ in range(10):
        code = "x-" + uuid4().hex[:8]
        if not Language.objects.filter(code__iexact=code).exists():
            return code
    conflict("language_changed", "Could not allocate a language identifier. Please retry.")


class Configuration(StrictInput):
    code = s.RegexField(r"^(?:[a-zA-Z]{2,8}(?:-[a-zA-Z0-9]{1,8})*|x-[0-9a-f]{8})$",
                        max_length=10, required=False, allow_blank=True)
    display_name = s.CharField(max_length=100)
    native_name = s.CharField(max_length=100)
    script = s.CharField(max_length=80)
    description = s.CharField(max_length=600, allow_blank=True)
    direction = s.ChoiceField(["ltr", "rtl"])
    position = s.IntegerField(min_value=0, max_value=1000000)
    framework_id = s.UUIDField(allow_null=True)
    state = s.ChoiceField(LearningLanguage._meta.get_field("state").choices)
    version = s.UUIDField(required=False)


class ManageLanguages(EnglishView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not can_configure(request.user):
            raise PermissionDenied()
        return Response(dict(languages=[internal(row) for row in programmes()],
                             scales=list(ProficiencyFramework.objects.order_by("name").values("id", "name", "levels"))))

    @transaction.atomic
    def post(self, request):
        actor = User.objects.select_for_update().get(pk=request.user.pk)
        if not can_configure(actor):
            raise PermissionDenied()
        if connection.vendor == "postgresql":
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(74139, 10)")
        if isinstance(request.data, dict) and "levels" in request.data:
            data = validated(Scale, request.data)
            if ProficiencyFramework.objects.filter(name__iexact=data["name"]).exists():
                raise s.ValidationError({"name": "Choose a new name for a different scale."})
            scale = ProficiencyFramework.objects.create(**data)
            AuditLog.objects.create(actor=actor, action="learning_scale.created",
                                    target_type="learning_scale", target_id=str(scale.pk))
            return Response(dict(id=scale.pk, **data), status=201)
        data = validated(Configuration, request.data)
        code = data.pop("code", "")
        token = data.pop("version", None)
        if code.casefold() == "manage" or (not token and code.startswith("x-")) or (token and not code):
            raise s.ValidationError({"code": "Use a standard language code or leave it blank for a new language."})
        code = code or private_route()
        language = Language.objects.filter(code__iexact=code).first()
        if not language:
            language = Language.objects.create(code=code, name_en=data["display_name"],
                                               name_local=data["native_name"], direction=data["direction"])
        row = LearningLanguage.objects.select_for_update().filter(language=language).first()
        if token != (row.version if row else None):
            conflict("language_changed", "This catalogue has changed. Reload it before saving.")
        names = LearningLanguage.objects.exclude(language=language).values_list("display_name", flat=True)
        if (not row or row.display_name != data["display_name"]) and any(
                catalogue_name(name) == catalogue_name(data["display_name"]) for name in names):
            raise s.ValidationError({"display_name": "This language name is already in the catalogue."})
        previous = row.state if row else None
        row = row or LearningLanguage(language=language)
        code = language.pk
        if data["framework_id"]:
            get_object_or_404(ProficiencyFramework, pk=data["framework_id"])
        if data["state"] in ("published", "preparation") and not data["framework_id"]:
            raise s.ValidationError({"framework_id": "Choose a scale before preparing content."})
        if code == "en" and (data["state"] != "published" or data["framework_id"] != row.framework_id):
            raise s.ValidationError("The existing English programme and its scale are protected.")
        if data["framework_id"] != row.framework_id and any(
            model.objects.filter(language=language).exists() for model in
            (LearnerLanguageProfile, LanguageTeachingOffer, PlacementForm, AcademicItem)
        ):
            raise s.ValidationError({"framework_id": "Existing learning records use this scale. It cannot be replaced."})
        if previous != data["state"] and code != "en":
            if previous in ("published", "unavailable") or data["state"] == "published":
                if "" not in scopes(actor, code)["publish"]:
                    raise PermissionDenied()
            if data["state"] == "published" and not discovery(code).exists():
                raise s.ValidationError({"state": "Publish reviewed learning material first."})
        for key, value in data.items():
            setattr(row, key, value)
        row.version = uuid4()
        row.save()
        AuditLog.objects.create(actor=actor, action="learning_language.saved", target_type="learning_language",
                                target_id=str(row.pk), metadata={"code": code, "before": previous,
                                                                "after": row.state, "version": str(row.version)})
        return Response(internal(row), status=200 if previous else 201)


def courses(code):
    if code == "en":
        return live_career_courses() | course_options().filter(pk__in=resources().values("course_id"))
    editions = discovery(code).filter(kind="curriculum").values_list("live__content__professional_courses", flat=True)
    return course_options().filter(pk__in={pk for ids in editions for pk in ids or []})


def totals(user):
    attempts = PracticeAttempt.objects.filter(learner=user, submitted_at__isnull=False, resource__local_qa=demo())
    result = {}
    for code, count in attempts.values("resource__academic_release__item__language_id").annotate(
            total=Count("resource", distinct=True)).values_list("resource__academic_release__item__language_id", "total"):
        # Only the legacy English practice table can have no editorial release.
        key = code or "en"
        result[key] = result.get(key, 0) + count
    return result


class Languages(EnglishView):
    permission_classes = [AllowAny]

    def get(self, request):
        user = request.user
        active = user.is_authenticated and user.is_active
        learner = active and user.role == "student"
        grants = list(mandates(user).values_list("programme__language_id", "review_offers",
                                                 "appointment__role", "appointment__pathway"))
        staff = {code for code, *_ in grants}
        reviewers = {code for code, review, role, path in grants if review and role == "academic_reviewer" and not path}
        primary = None
        if learner:
            primary = LearnerLanguageProfile.objects.filter(user=user, is_primary=True).values_list("language_id", flat=True).first()
        finished = totals(user) if learner else {}
        results = []
        for row in programmes().filter(language__is_active=True).exclude(state="archived"):
            code = row.language_id
            if code == "en" and not row.language.is_content_language:
                continue
            if row.state == "configured":
                continue
            live = row.state == "published" and (code == "en" or discovery(code).exists())
            results.append(dict(**describe(row), available=live, primary=code == primary,
                                state="published" if live else "unavailable" if row.state == "unavailable" else "upcoming",
                                courses=courses(code).count() if live else 0,
                                teachers=published(code).count() if live else 0,
                                completed=finished.get(code, 0) if learner else None,
                                editorial=code in staff and row.framework_id is not None,
                                review=row.framework_id is not None and code in reviewers and row.state in ("preparation", "published"),
                                teaching=row.framework_id is not None and active and user.role == "instructor" and (live or row.state == "preparation")))
        return Response(dict(results=results, manage=can_configure(user), learner=learner))


class StudyChoices(StrictInput):
    current_level = s.CharField(max_length=32, allow_null=True)
    target_level = s.CharField(max_length=32)
    goal = s.ChoiceField(GOALS[:-2])
    skills = s.ListField(child=s.ChoiceField(SKILLS), min_length=1, max_length=len(SKILLS))
    weekly_sessions = s.IntegerField(min_value=1, max_value=30)
    is_primary = s.BooleanField()


class LanguagePlan(EnglishView):
    permission_classes = [IsAuthenticated]

    def get(self, request, code):
        require_role(request.user, "student")
        public_learning(code)
        row = get_object_or_404(programmes(), language_id=code, state="published", language__is_active=True)
        owner = request.user
        profile = LearnerLanguageProfile.objects.filter(user=owner, language_id=code).first()
        attempts = owned_attempts(owner, code)
        settings = StudyChoices(profile).data if profile else None
        zone = ZoneInfo(profile.timezone if profile else "UTC")
        now = timezone.now().astimezone(zone)
        start = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
        history = attempts.order_by("-updated_at", "-pk")
        placement = PlacementAttempt.objects.filter(learner=owner, form__language_id=code,
                                                     submitted_at__isnull=False).order_by("-submitted_at").first()
        available = courses(code)
        completed = Enrollment.objects.filter(user=owner, status="completed", course__in=available)
        subjects = ProfessionalCategory.objects.filter(archived=False)
        material = discovery(code).order_by("live__content__title", "pk")
        links = set()
        for keys in material.values_list("live__content__professional_categories", flat=True):
            links.update(keys or [])
        return Response(dict(language=describe(row), profile=settings, skills=SKILLS, goals=GOALS[:-2],
            weekly=attempts.filter(submitted_at__gte=start).count(),
            completed=totals(owner).get(code, 0), course_completions=completed.count(),
            placement=(placement.result or {}).get("provisional_level") if placement else None,
            subjects=list(subjects.filter(pk__in=links).values("id", "name")),
            courses=list(available.order_by("title", "pk").values("title", "slug")[:50]),
            recent=[dict(id=a.pk, title=a.resource.title, submitted=a.submitted_at is not None)
                    for a in history[:8]]))

    @transaction.atomic
    def put(self, request, code):
        user = User.objects.select_for_update().get(pk=request.user.pk)
        require_role(user, "student")
        existing = LearnerLanguageProfile.objects.filter(user=user, language_id=code)
        if code == "en":
            # The English journey remains the sole editor of its established preferences.
            if request.data != {"is_primary": True} or request.data["is_primary"] is not True or not existing.exists():
                raise s.ValidationError("Save your English preferences first.")
            LearnerLanguageProfile.objects.filter(user=user, is_primary=True).update(is_primary=False)
            existing.update(is_primary=True)
        else:
            row = public_learning(code)
            data = validated(StudyChoices, request.data)
            for field in ("current_level", "target_level"):
                if data[field] is not None and data[field] not in row.framework.levels:
                    raise s.ValidationError({field: "Choose a level from this language's scale."})
            if len(set(data["skills"])) != len(data["skills"]):
                raise s.ValidationError({"skills": "Select each skill once."})
            if data["is_primary"]:
                LearnerLanguageProfile.objects.filter(user=user, is_primary=True).update(is_primary=False)
            LearnerLanguageProfile.objects.update_or_create(user=user, language_id=code, defaults=data,
                create_defaults={**data, "preferences": [], "schedule": "", "timezone": "UTC"})
        return self.get(request, code)
