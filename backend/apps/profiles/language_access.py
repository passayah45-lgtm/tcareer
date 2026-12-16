"""Learning scope intersects an active appointment. Never derive it from the UI locale."""
from django.db.models import F
from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied

from apps.users.staff_access import appointments, verified
from common.permission_service import PermissionService
from .education_models import LanguageScope, LearningLanguage
from .english_specialties import LEVELS, SPECIALTIES

ACTIONS = {"academic_author": "author", "academic_reviewer": "review", "academic_publisher": "publish"}
SUBJECTS = {key: name.replace(" English", "") for key, (name, _) in SPECIALTIES.items()
            if key != "exam_preparation"}


def can_configure(user):
    return (user.is_authenticated and user.is_active and not user.is_superuser
            and user.has_perm("profiles.manage_learning_languages") and verified(user)
            and appointments(user).filter(source="appointment", department_id="academic",
                                          role="academic_publisher", pathway="").exists())


def mandates(user):
    if not user.is_authenticated or not verified(user):
        return LanguageScope.objects.none()
    current = appointments(user).filter(source="appointment", department_id="academic", role__in=ACTIONS)
    return LanguageScope.objects.filter(appointment__in=current, revoked_at=None,
                                        appointment_version=F("appointment__version"))


def scopes(user, code):
    if code == "en":
        return PermissionService.editorial_scopes(user)
    rights = {key: set() for key in ACTIONS.values()}
    rows = mandates(user).filter(programme__language_id=code, programme__language__is_active=True,
                                 programme__state__in=["preparation", "published", "unavailable"],
                                 programme__framework__isnull=False)
    for role, path in rows.values_list("appointment__role", "appointment__pathway"):
        rights[ACTIONS[role]].add(path)
    return rights


def require_offer_review(user, code):
    if code == "en":
        from common.english import require_permission
        require_permission(user, "profiles.review_english_offer")
    elif not mandates(user).filter(programme__language_id=code, review_offers=True,
                                     appointment__role="academic_reviewer", appointment__pathway="").exists():
        raise PermissionDenied()


def programme(code, *, preparing=False, lock=False):
    rows = LearningLanguage.objects.select_related("language", "framework")
    if lock:
        rows = rows.select_for_update(of=("self",))
    states = ["published", "preparation"] if preparing else ["published"]
    return get_object_or_404(rows, language_id=code, language__is_active=True,
                             state__in=states, framework__isnull=False)


def levels(code):
    if code == "en":
        return LEVELS
    row = get_object_or_404(LearningLanguage, language_id=code, framework__isnull=False)
    return row.framework.levels


def teaching_language(code, *, preparing=False, lock=False):
    if code == "en":
        from common.english import english
        return english()
    return programme(code, preparing=preparing, lock=lock).language


def public_learning(code):
    # Keep legacy English entry points compatible without requiring a catalogue bootstrap.
    if code != "en":
        row = programme(code)
        from .academics import discovery
        if not discovery(code).exists():
            raise Http404
        return row
