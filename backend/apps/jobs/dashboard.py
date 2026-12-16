"""Read-only learner projections. No enrollment, AI generation, or notification writes."""
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from django.db.models import Count, F, OuterRef, Q, Subquery
from django.http import Http404
from django.utils.module_loading import import_string

from apps.ai_platform.models import AICareerGoal, AIFeature
from apps.ai_platform.services import AICareerCoachService, AIFeatureFlagService, AILearningTutorService
from apps.courses.models import Enrollment, Lesson, LessonProgress
from apps.courses.services import CourseService, ProgressService
from apps.profiles.classroom import dashboard_timeline
from apps.profiles.english_study import owned_attempts
from apps.profiles.language_access import public_learning
from apps.profiles.learning_progress import current_reports, current_drafts, workspace_counts
from apps.profiles.lesson_management import scope
from apps.profiles.lesson_notice import display_name
from apps.profiles.models import LearnerLanguageProfile
from apps.profiles.postlesson_models import LessonHomework
from apps.tracks.models import UserTrackEnrollment
from common.privacy import PrivacyService


def zone(name):
    try:
        return ZoneInfo(name or "UTC").key
    except (ValueError, ZoneInfoNotFoundError):
        return "UTC"


def analysis_modes(user):
    mode = AILearningTutorService.provider_mode()
    def status(feature):
        if not PrivacyService.allow_ai_analysis(user) or not settings.AI_AUTHORIZED_PROVIDER_TYPES:
            return "disabled"
        if not AIFeatureFlagService.is_enabled(feature, user=user):
            return "disabled"
        return mode

    resume, portfolio = status(AIFeature.RESUME_REVIEW), status(AIFeature.PORTFOLIO_REVIEW)
    return dict(resume=resume, portfolio=portfolio, tutor=status(AIFeature.COURSE_TUTOR),
                conversation="deferred", resume_analysis_available=resume == "available",
                portfolio_analysis_available=portfolio == "available")


def courses(user, page):
    visible = Enrollment.objects.filter(user=user, status__in=("active", "completed"),
        course__in=CourseService.get_published_courses()).select_related("course")
    totals = visible.aggregate(active=Count("pk", filter=Q(status="active")),
                               completed=Count("pk", filter=Q(status="completed")))
    # Completion and the resume target use the same published lesson set. A
    # historical progress row must not inflate a percentage or resurrect a lesson.
    visible = visible.order_by("status", F("last_accessed_at").desc(nulls_last=True), "-created_at", "pk")
    batch = list(visible[(page-1)*6:page*6])
    by_course = {row.course_id: row for row in batch}
    progress = LessonProgress.objects.filter(enrollment__user=user, enrollment__course_id=OuterRef("course_id"),
                                             lesson_id=OuterRef("pk"))
    items = {}
    for row in batch:
        items[row.course_id] = dict(id=row.pk, course__title=row.course.title, course__slug=row.course.slug,
            status=row.status, next=None, total=0, completed=0, last_accessed_at=row.last_accessed_at)
    lessons = Lesson.objects.filter(course_id__in=by_course, is_published=True, deleted_at=None).annotate(
        done=Subquery(progress.values("is_completed")[:1]), opened=Subquery(progress.values("updated_at")[:1])
    ).order_by(F("opened").desc(nulls_last=True), "position", "pk")
    for lesson in lessons.values("course_id","pk","title","opened","done"):
        item = items[lesson["course_id"]]
        item["total"] += 1
        if lesson["done"]:
            item["completed"] += 1
        elif not item["next"] and item["status"] == "active":
            item["next"] = {"id":lesson["pk"], "title":lesson["title"]}
    for item in items.values():
        item.update(ProgressService.progress_summary(item.pop("total"),item.pop("completed")))
    return dict(page=page, **totals, items=list(items.values()))


def learning(user, family, now, interviews, page, skills):
    from django.utils import timezone
    from apps.profiles.study_calendar import learner_zone
    from apps.profiles.education_models import StudyWord
    from apps.profiles.english_study import demo

    account_zone = zone(user.timezone)
    profiles = []
    english = None
    for profile in LearnerLanguageProfile.objects.filter(user=user, language__is_active=True).select_related(
            "language").order_by("-is_primary","language_id"):
        try:
            public_learning(profile.language_id)
        except Http404:
            continue
        if profile.language_id == "en":
            english = profile
        profiles.append(dict(code=profile.language_id, name=profile.language.name_en, current=profile.current_level,
                             target=profile.target_level, goal=profile.goal))
    bookings = scope(user)
    ids = bookings.order_by().values("pk")
    notices = workspace_counts(ids, False, current_reports(ids), current_drafts(ids), user)
    active = dashboard_timeline(bookings.filter(status="confirmed"),user,family,now).filter(active_until__gt=now)
    events = []
    totals = {"lesson":active.count(), "interview":interviews.count()}
    for row in active.order_by("active_from","begins","pk")[:8]:
        events.append(dict(kind="lesson", id=row.pk, title=display_name(row.teacher_name) or "Language lesson",
            at=row.active_from or row.begins, end=row.active_until, zone=zone(row.display_zone or row.learner_timezone),
            live=bool(row.active_from and row.active_from<=now), on_demand=row.active_from is None,
            href=f"/language-learning/lessons/{row.pk}"))
    for row in interviews[:8]:
        events.append(dict(kind="interview", id=row.pk, title=row.application.job.title,
            subtitle=row.application.job.company_name, at=row.scheduled_start, end=row.scheduled_end,
            zone=account_zone, href=f"/applications?application={row.application_id}"))
    deadlines = LessonHomework.objects.filter(booking_id__in=ids, state__in=("assigned","in_progress","revision_requested"),
        due__isnull=False).annotate(display_zone=Subquery(bookings.filter(pk=OuterRef("booking_id")).values("display_zone")[:1]))
    totals["homework"] = deadlines.count()
    for row in deadlines.order_by("due","pk")[:8]:
        events.append(dict(kind="homework", id=row.pk, title="Homework due", at=row.due, zone=zone(row.display_zone),
                           href="/language-learning/progress?view=homework"))
    # The simulator is installed only by the isolated local settings. There is
    # no production balance source and no inference from a platform subscription.
    credits = None
    adapter = getattr(settings,"LEARNER_DEMO_SUMMARY",None)
    if settings.DEPLOY_ENVIRONMENT == "test" and adapter:
        credits, regular, total = import_string(adapter)(user, now)
        events.extend(regular)
        totals["lesson"] += total
    events.sort(key=lambda e: (not e.get("live",False),e["at"],str(e["id"])))
    practice = owned_attempts(user).filter(submitted_at=None).order_by("-updated_at","pk").values(
        "id","resource__title","updated_at").first()
    due = StudyWord.objects.filter(sequence__learner=user,sequence__local_qa=demo(),
        due__lte=timezone.localdate(now, timezone=learner_zone(user))).count()
    tracks = UserTrackEnrollment.objects.filter(user=user,track__is_active=True).order_by("-updated_at","pk")
    history = AICareerCoachService.history(user=user)
    goal = AICareerGoal.objects.filter(user=user,status="active").order_by("-updated_at","pk").values(
        "id","title","target_role","progress_percentage").first()
    # Keep goals and saved assessments distinct. Never attach a different
    # goal's last plan to the current one, even within one account.
    def related(rows):
        return next((r for r in rows if r["goal_id"] == (goal["id"] if goal else None)), None)
    plan = related(history["roadmaps"].values("goal_id","title","progress_percentage","milestones"))
    if plan:
        steps = plan.pop("milestones")
        plan["next_step"] = next((step["title"] for step in steps
            if isinstance(step, dict) and step.get("status") in ("planned", "in_progress")
            and isinstance(step.get("title"), str) and step["title"].strip()), None)
    gap = related(history["skill_gaps"].values("goal_id","priority_skills"))
    priorities = [s for s in (gap or {}).get("priority_skills",[]) if isinstance(s,str)][:5]
    recommended = AICareerCoachService._recommend_courses(skills=priorities or skills,limit=4) if priorities or skills else []
    from apps.profiles.study_continuity import guidance
    return dict(courses=courses(user,page), languages=profiles, practice=practice, vocabulary_due=due,
        english=guidance(user, english, now, bookings) if english else None,
        tasks=notices, credits=credits, tracks=list(tracks.values("track__title","track__slug","current_stage")[:4]),
        schedule=dict(now=now,zone=account_zone,totals=totals,events=events[:8]),
        development=dict(goal=goal,roadmap=plan,priority_skills=priorities,courses=recommended))
