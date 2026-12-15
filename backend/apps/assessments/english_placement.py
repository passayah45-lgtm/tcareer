from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.profiles.language import LEVELS
from apps.users.models import User
from common.audit import AuditService
from common.english import (
    EnglishView,
    StrictInput,
    conflict,
    english,
    page,
    require_permission,
    require_role,
    validated,
)
from common.permission_service import PermissionService
from .models import PlacementAttempt, PlacementForm

MEASURED = ("grammar", "vocabulary", "reading")
UNMEASURED = ("listening", "speaking", "writing", "pronunciation")


class Item(StrictInput):
    id = serializers.SlugField(max_length=40)
    skill = serializers.ChoiceField(MEASURED)
    prompt = serializers.CharField(max_length=2400)
    options = serializers.ListField(
        child=serializers.CharField(max_length=400), min_length=2, max_length=5
    )
    key = serializers.IntegerField(min_value=0)

    def validate(self, data):
        choices = data["options"]
        if data["key"] >= len(choices) or len({x.casefold() for x in choices}) != len(choices):
            raise serializers.ValidationError(
                "Supply distinct choices and a valid zero-based answer key."
            )
        return data


class Band(StrictInput):
    minimum = serializers.IntegerField(min_value=0)
    level = serializers.ChoiceField(LEVELS)


class FormInput(StrictInput):
    version = serializers.SlugField(max_length=40)
    items = Item(many=True, min_length=3, max_length=48)
    bands = Band(many=True, min_length=2, max_length=6)
    revision = serializers.IntegerField(min_value=1, required=False)

    def validate(self, data):
        items, bands = data["items"], data["bands"]
        if {i["skill"] for i in items} != set(MEASURED) or len({i["id"] for i in items}) != len(
            items
        ):
            raise serializers.ValidationError(
                "Include all three measured skills and use unique item IDs."
            )
        cuts = [b["minimum"] for b in bands]
        ranks = [LEVELS.index(b["level"]) for b in bands]
        if (
            cuts[0] != 0
            or cuts != sorted(set(cuts))
            or cuts[-1] > len(items)
            or ranks != sorted(set(ranks))
        ):
            raise serializers.ValidationError(
                "Use increasing reachable raw-score thresholds and levels, starting at zero."
            )
        return data


class Signoff(StrictInput):
    revision = serializers.IntegerField(min_value=1)
    answer_key_approved = serializers.BooleanField()


class Start(StrictInput):
    operation_key = serializers.UUIDField()


class Submit(StrictInput):
    responses = serializers.DictField()


def audit(request, row, action):
    if (
        AuditService.record(
            actor=request.user,
            action=action,
            target=row,
            request=request,
            metadata={"version": row.version, "revision": row.revision},
        )
        is None
    ):
        raise RuntimeError("Required placement audit unavailable")


def form_record(row):
    return {
        "id": str(row.pk),
        "version": row.version,
        "state": row.state,
        "revision": row.revision,
        "reviewer": row.reviewer_id,
        "reviewed_at": row.reviewed_at,
        "answer_key_approved": row.answer_key_approved,
    }


class FormReview(EnglishView):
    def get(self, request, pk=None):
        if not (
            request.user.has_perm("assessments.add_placementform")
            or PermissionService.is_platform_admin(request.user)
        ):
            require_permission(request.user, "assessments.review_english_placement")
        qs = PlacementForm.objects.filter(language=english()).order_by("-created_at", "pk")
        if pk:
            row = get_object_or_404(qs, pk=pk)
            return Response({**form_record(row), "items": row.items, "bands": row.bands,
                             "own_draft": row.author_id == request.user.pk})
        return page(request, qs, form_record)

    @transaction.atomic
    def post(self, request, pk=None):
        require_permission(
            request.user,
            "assessments.review_english_placement" if pk else "assessments.add_placementform",
        )
        if (
            pk
            and not request.user.user_permissions.filter(
                content_type__app_label="assessments", codename="review_english_placement"
            ).exists()
        ):
            raise PermissionDenied("Activation requires a named academic reviewer assignment.")
        language = english(lock=True)
        if not pk:
            data = validated(FormInput, request.data)
            data.pop("revision", None)
            if PlacementForm.objects.filter(language=language, version=data["version"]).exists():
                conflict("version_exists", "Choose a new assessment version.")
            row = PlacementForm.objects.create(**data, language=language, author=request.user)
            audit(request, row, "placement_drafted")
            return Response(form_record(row), status=201)
        data = validated(Signoff, request.data)
        row = get_object_or_404(PlacementForm.objects.select_for_update(), pk=pk, language=language)
        if row.author_id == request.user.pk:
            raise PermissionDenied("Independent approval is required.")
        if (
            row.state != "draft"
            or row.revision != data["revision"]
            or not data["answer_key_approved"]
        ):
            conflict(
                "review_required",
                "Review the current draft, answer key and score thresholds before activation.",
            )
        validated(FormInput, {"version": row.version, "items": row.items, "bands": row.bands})
        previous = PlacementForm.objects.filter(language=language, state="active").first()
        if previous:
            previous.state = "retired"
            previous.save(update_fields=["state", "updated_at"])
            audit(request, previous, "placement_retired")
        row.state, row.reviewer, row.reviewed_at, row.answer_key_approved = (
            "active",
            request.user,
            timezone.now(),
            True,
        )
        row.save()
        audit(request, row, "placement_key_approved")
        return Response(form_record(row))

    @transaction.atomic
    def put(self, request, pk):
        require_permission(request.user, "assessments.add_placementform")
        row = get_object_or_404(
            PlacementForm.objects.select_for_update(),
            pk=pk,
            language=english(),
            author=request.user,
        )
        data = validated(FormInput, request.data)
        if (
            row.state != "draft"
            or data["version"] != row.version
            or data.get("revision") != row.revision
        ):
            conflict(
                "draft_changed", "Reload your draft or create a new version of a published form."
            )
        row.items, row.bands, row.revision = data["items"], data["bands"], row.revision + 1
        row.save()
        audit(request, row, "placement_revised")
        return Response(form_record(row))

    @transaction.atomic
    def delete(self, request, pk):
        require_permission(request.user, "assessments.review_english_placement")
        row = get_object_or_404(
            PlacementForm.objects.select_for_update(),
            pk=pk,
            language=english(lock=True),
            state="active",
        )
        row.state = "retired"
        row.save(update_fields=["state", "updated_at"])
        audit(request, row, "placement_retired")
        return Response(form_record(row))


def attempt_record(row, include_items=False):
    data = {
        "id": str(row.pk),
        "version": row.form.version,
        "started_at": row.created_at,
        "submitted_at": row.submitted_at,
        "result": row.result,
        "available": row.form.state == "active",
    }
    if include_items and row.submitted_at is None and data["available"]:
        data["items"] = [
            {k: i[k] for k in ("id", "skill", "prompt", "options")} for i in row.form.items
        ]
    return data


def owned(user):
    require_role(user, "student")
    return PlacementAttempt.objects.filter(learner=user, form__language=english()).select_related(
        "form"
    )


class Attempts(EnglishView):
    def get(self, request, pk=None):
        qs = owned(request.user).order_by("-created_at", "id")
        if pk:
            return Response(attempt_record(get_object_or_404(qs, pk=pk), True))
        return page(request, qs, attempt_record)

    @transaction.atomic
    def post(self, request):
        require_role(request.user, "student")
        key = validated(Start, request.data)["operation_key"]
        User.objects.select_for_update().get(pk=request.user.pk)
        old = owned(request.user).filter(operation_key=key).first()
        if old:
            return Response(attempt_record(old, True))
        form = PlacementForm.objects.filter(
            language=english(), state="active", answer_key_approved=True
        ).first()
        if not form:
            conflict(
                "placement_unavailable",
                "No independently reviewed English assessment is available yet.",
            )
        row = PlacementAttempt.objects.create(learner=request.user, form=form, operation_key=key)
        return Response(attempt_record(row, True), status=201)


class SubmitAttempt(EnglishView):
    @transaction.atomic
    def post(self, request, pk):
        row = get_object_or_404(owned(request.user).select_for_update(), pk=pk)
        answers = validated(Submit, request.data)["responses"]
        items = row.form.items
        if set(answers) != {i["id"] for i in items} or any(
            type(answers[i["id"]]) is not int or not 0 <= answers[i["id"]] < len(i["options"])
            for i in items
        ):
            raise serializers.ValidationError(
                {"responses": "Select one listed answer for every assigned question."}
            )
        if row.submitted_at is not None:
            if row.responses != answers:
                conflict(
                    "already_submitted",
                    "This attempt has already been scored. Start a new attempt to try again.",
                )
            return Response(attempt_record(row))
        if row.form.state != "active":
            conflict("form_retired", "This version is no longer available. Start a new assessment.")
        skills = {s: {"status": "assessed", "correct": 0, "total": 0} for s in MEASURED}
        for item in items:
            score = skills[item["skill"]]
            score["total"] += 1
            score["correct"] += int(answers[item["id"]] == item["key"])
        raw = sum(s["correct"] for s in skills.values())
        level = next(b["level"] for b in reversed(row.form.bands) if raw >= b["minimum"])
        row.responses, row.submitted_at = answers, timezone.now()
        row.result = {
            "source": "english_placement_provisional",
            "version": row.form.version,
            "provisional_level": level,
            "skills": {**skills, **{s: {"status": "not_assessed"} for s in UNMEASURED}},
        }
        row.save(update_fields=["responses", "result", "submitted_at", "updated_at"])
        return Response(attempt_record(row))
