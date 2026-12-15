"""Attempt limits belong to the academic item, not the URL or published edition."""
from django.db.models import Q
from django.db.models.functions import Coalesce

from .education_models import PracticeAttempt


def activity_identity():
    return Coalesce("resource__academic_release__item_id", "resource_id")


def assessed_limit(resource):
    if not any(q.get("kind") in {"choice", "multi", "boolean", "blank"}
               for q in resource.definition.get("content", {}).get("questions", [])):
        return None
    release = getattr(resource, "academic_release", None)
    return (release.content if release else {}).get("attempt_limit", 3)


def assessment_state(user, resource):
    limit = assessed_limit(resource)
    if not limit:
        return None
    release = getattr(resource, "academic_release", None)
    family = Q(resource__academic_release__item_id=release.item_id) if release else Q(resource=resource)
    rows = PracticeAttempt.objects.filter(family, learner=user, submitted_at__isnull=False).filter(
        Q(result__mode__isnull=True) | Q(result__mode="assessed"))
    used = rows.count()
    # Before progressive disclosure every submission returned its key. Never
    # reclassify those historic scores as fresh, blind assessment evidence.
    revealed = rows.filter(Q(result__mode__isnull=True) | Q(result__released=True)).exists()
    return dict(limit=limit, used=used, remaining=max(0, limit-used), released=revealed or used>=limit)
