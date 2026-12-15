from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes, renderer_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.geo.models import Language
from common.recipient_errors import RecipientErrorRenderer
from .models import LearnerLanguageProfile

from .english_specialties import LEVELS, GOALS, SKILLS
PREFERENCES = "individual group self_paced blended ai_practice".split()


class ProfileChoice(serializers.ChoiceField):
    default_error_messages = {"invalid_choice": "Select one of the available options."}


class LanguageProfileInput(serializers.Serializer):
    current_level = ProfileChoice(choices=LEVELS, allow_null=True)
    target_level = ProfileChoice(choices=LEVELS)
    goal = ProfileChoice(choices=GOALS)
    skills = serializers.ListField(child=ProfileChoice(choices=SKILLS), max_length=len(SKILLS))
    preferences = serializers.ListField(child=ProfileChoice(choices=PREFERENCES), max_length=len(PREFERENCES))
    schedule = serializers.CharField(max_length=120)
    timezone = serializers.CharField(max_length=64)

    def validate_timezone(self, value):
        try:
            ZoneInfo(value)
        except (ValueError, ZoneInfoNotFoundError) as exc:
            raise serializers.ValidationError("Select a valid timezone.") from exc
        return value

    def validate(self, attrs):
        if set(self.initial_data) - self.fields.keys():
            raise serializers.ValidationError("Unexpected profile field.")
        return attrs


@api_view(["GET", "PUT"])
@renderer_classes([RecipientErrorRenderer])
@permission_classes([IsAuthenticated])
def learner_language(request, code):
    from common.english import require_role
    require_role(request.user, "student")
    language = get_object_or_404(Language, code=code, is_active=True, is_content_language=True)
    if code != "en":
        from rest_framework.exceptions import NotFound
        raise NotFound("Language learning is unavailable for this language.")
    lookup = {"language": language, "user": request.user}
    if request.method == "PUT":
        serializer = LanguageProfileInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile, _ = LearnerLanguageProfile.objects.update_or_create(**lookup, defaults=serializer.validated_data)
    else:
        profile = LearnerLanguageProfile.objects.filter(**lookup).first()
    return Response({
        "language": {"code": language.code, "name": language.name_en},
        "profile": LanguageProfileInput(profile).data if profile else None,
        "options": {"levels": LEVELS, "goals": GOALS, "skills": SKILLS, "preferences": PREFERENCES},
    })
