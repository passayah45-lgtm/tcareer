"""Read-only bridges to published English editions and existing learner records."""
from datetime import timedelta

from django.db.models import Count, Q
from django.utils import timezone

from apps.assessments.models import PlacementAttempt
from common.english import require_role
from .education_models import StudySequence
from .english_specialties import LEVELS, SKILLS
from .english_study import demo, owned_attempts, resources
from .study_calendar import learner_zone
from .study_week import weekly_rows


def placement_for(user):
    return PlacementAttempt.objects.filter(
        learner=user, form__language_id="en", submitted_at__isnull=False,
    ).order_by("-submitted_at", "-pk").first()


def coverage(paths):
    """Count each published mapping once, under its primary skill, never draft metadata."""
    from .academics import discovery, approved_audio
    rows = resources()
    programmes = discovery().filter(kind="curriculum")
    if "" not in paths:
        rows = rows.filter(objective__in=paths)
        programmes = programmes.filter(live__content__pathway__in=list(paths))
    levels = {key: dict(programmes=0, courses=0, practice=0, skills=dict.fromkeys(SKILLS, 0),
                        listening_ready=0, transcript_ready=0) for key in LEVELS}
    for level, count in programmes.order_by().values("live__content__level").annotate(
            n=Count("pk")).values_list("live__content__level", "n"):
        if level in levels:
            levels[level]["programmes"] = count
    for level, category, course, audio, transcript in rows.values_list(
            "level", "category", "course_id", "audio_file", "academic_release__content__transcript"):
        if level not in levels:
            continue
        row = levels[level]
        if course:
            row["courses"] += 1
            continue
        row["practice"] += 1
        if category in SKILLS:
            row["skills"][category] += 1
        if category == "listening" and approved_audio(audio):
            row["listening_ready"] += 1
            row["transcript_ready"] += int(bool(transcript and transcript.strip()))
    return levels


def professional_paths(goal):
    """Suggest only explicit English objectives and the interview preparation pathway."""
    from .academics import discovery
    from .education_models import ProfessionalCategory
    key = {"business":"business-english", "interviews":"job-interview-english",
           "data_analysts":"data-science-and-analytics", "developers":"information-technology"}.get(goal)
    wanted = (key, "job-interview-english")
    categories = ProfessionalCategory.objects.filter(archived=False, seed_key__in=wanted)
    options = []
    for category in categories.order_by("position","pk"):
        if discovery().filter(live__content__professional_categories__contains=[str(category.pk)]).exists():
            options.append(dict(id=category.pk, title=category.name, goal_match=category.seed_key==key))
    return sorted(options, key=lambda item: not item["goal_match"])


def guidance(user, profile, now, bookings):
    from .advanced_study import curriculum_progress
    from .learning_progress import verified_time
    require_role(user, "student")
    placement = placement_for(user)
    level = (placement.result or {}).get("provisional_level") if placement else None
    suggested = level or profile.current_level
    evidence = (placement.result or {}).get("skills", {}) if placement else {}
    measured = [s for s in SKILLS if evidence.get(s, {}).get("status") == "assessed"]
    seq = StudySequence.objects.filter(learner=user, local_qa=demo()).first()
    curriculum = curriculum_progress(user, seq)
    zone = learner_zone(user)
    today = timezone.localdate(now, timezone=zone)
    monday = today - timedelta(days=today.weekday())
    days, _, _ = weekly_rows(user, monday, zone)
    submitted = owned_attempts(user).filter(submitted_at__isnull=False)
    by_skill = dict(submitted.order_by().values("resource__category").annotate(
        n=Count("pk")).values_list("resource__category", "n"))
    history = bookings.filter(offer__language_id="en").exclude(status="cancelled").filter(
        Q(finishes__lte=now, extra_until__isnull=True) | Q(extra_until__lte=now))
    seconds = verified_time(history, demo())
    return dict(
        suggested=suggested, placement_id=placement.pk if placement else None,
        measured=measured, unmeasured=[s for s in SKILLS if s not in measured],
        priorities=seq.priorities if seq and (seq.sequence_at or seq.priorities) else profile.skills,
        pathways=professional_paths(profile.goal),
        curriculum=curriculum, timezone=zone.key, week_start=monday,
        active_days=len(days), first_completions=sum(d.get("finished", 0) for d in days.values()),
        reviews=sum(d.get("reviews", 0) for d in days.values()), submitted=sum(by_skill.values()),
        by_skill=by_skill, verified_seconds=seconds,
    )
