from django.db import transaction
from django.db.models import Case, F, Q, Value, When
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers as s
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .study_continuity import placement_for
from apps.courses.models import Enrollment, LessonProgress, Lesson
from common.english import EnglishView, StrictInput, require_role, validated
from .education_models import DailyPracticeChoice, StudySequence
from .english_study import card, demo, owned_attempts, resources
from .english_specialties import SKILLS
from .learning_progress import current_reports
from .models import LearnerLanguageProfile
from .postlesson_models import LessonHomework
from .lesson_management import scope


class PlanWrite(StrictInput):
    action=s.ChoiceField(choices=("sequence","revision","finish_revision"))
    priorities=s.ListField(child=s.ChoiceField(choices=SKILLS),max_length=len(SKILLS),required=False)
    booking=s.UUIDField(required=False)
    kind=s.ChoiceField(choices=("words","corrections"),required=False)


def study_view(actor):
    local=demo()
    profile=LearnerLanguageProfile.objects.filter(user=actor,language_id="en").first()
    plan=StudySequence.objects.filter(learner=actor,local_qa=local).first()
    priorities=plan.priorities if plan and (plan.sequence_at or plan.priorities) else (profile.skills if profile else [])
    placement=placement_for(actor)
    level=(placement.result or {}).get("provisional_level") if placement else None
    match_level=level or (profile.current_level if profile else None)
    goal=profile.goal if profile else None
    items=resources()
    ids=scope(actor).order_by().values("pk")
    reports=current_reports(ids)
    recent_reports=list(reports.select_related("booking").order_by("-created_at","-pk")[:8])
    assessed={v.get("skill") for r in recent_reports for v in (r.content.get("skills") or [])
              if isinstance(v,dict) and v.get("assessment") in ("Developing","Needs more practice","Strength demonstrated") and v.get("skill") in SKILLS}
    attempts=owned_attempts(actor).exclude(submitted_at=None)
    practised=attempts.order_by().values("resource__category")
    match=Q(objective=goal)|Q(level=match_level)|Q(category__in=priorities)
    # Enrich only the governed collection; do not reinterpret legacy recommendations.
    match|=Q(academic_release__isnull=False)&(Q(category__in=assessed)|Q(category__in=practised))
    weight=Case(*[When(category=k,then=Value((len(priorities)-i)*4)) for i,k in enumerate(priorities)],default=Value(0))
    ranked=items.filter(match).exclude(pk__in=attempts.values("resource_id")).exclude(
        course_id__in=Enrollment.objects.filter(user=actor,status="completed").values("course_id"))
    if plan:
        from .study_calendar import learner_zone
        ranked=ranked.exclude(pk__in=DailyPracticeChoice.objects.filter(sequence=plan,
            day=timezone.localdate(timezone=learner_zone(actor))).values("resource_id"))
    ranked=ranked.annotate(weight=weight+Case(When(objective=goal,then=Value(2)),default=Value(0))+
        Case(When(level=match_level,then=Value(1)),default=Value(0))).order_by("-weight","title","pk")
    recommendations=[]
    for course in (True,False):
        for row in ranked.filter(course__isnull=not course)[:6]:
            reason=("Matches your study priority: "+row.category if row.category in priorities else
                    "Matches your learning goal" if goal==row.objective else
                    "Matches your provisional placement level" if level and row.level==level else
                    "Matches your self-reported level" if match_level==row.level else
                    "Practises a skill discussed in your published teacher feedback" if row.category in assessed else
                    "Continues a skill from your completed practice")
            recommendations.append({**card(row),"reason":reason})
    archive=lambda pk: "/language-learning/lessons/"+str(pk)+"/materials"
    advice=[dict(booking=r.booking_id,title=r.content.get("topic") or "Teacher feedback",
                 teacher=r.booking.teacher_name,published_at=r.created_at,
                 next_topic=r.content.get("next_topic",""),practice=r.content.get("practice",""),
                 words=bool(r.content.get("words")),corrections=bool(r.content.get("corrections")),href=archive(r.booking_id)+"#feedback")
            for r in recent_reports]
    resume=[]
    def checkpoint(title,kind,date,href,progress=None,resource=None):
        resume.append(dict(title=title,kind=kind,date=date,href=href,progress=progress,resource=resource))
    for a in owned_attempts(actor).filter(submitted_at=None).order_by("-updated_at")[:3]:
        count=sum(bool(v) for v in a.answers)
        checkpoint(a.resource.title,"Independent practice",a.updated_at,"/language-learning/practice/attempt/"+str(a.pk),
                   f"{count} response{'s' if count != 1 else ''} saved",a.resource_id)
    for h in LessonHomework.objects.filter(booking_id__in=ids,state__in=["in_progress","revision_requested"]).order_by("-updated_at")[:3]:
        checkpoint(h.definition["title"],"Homework",h.updated_at,archive(h.booking_id)+"#homework-"+str(h.pk))
    from .professional import live_career_courses
    courses=Enrollment.objects.filter(Q(course_id__in=items.exclude(course=None).values("course_id")) |
        Q(course_id__in=live_career_courses().values("pk")),user=actor,status="active")
    for e in courses.select_related("course__englishresource").order_by(F("last_accessed_at").desc(nulls_last=True),"-created_at")[:8]:
        lessons=Lesson.objects.filter(course=e.course,is_published=True,deleted_at=None).exclude(pk__in=e.lesson_progress.filter(is_completed=True).values("lesson_id"))
        opened=e.lesson_progress.filter(lesson__in=lessons).select_related("lesson").order_by("-updated_at").first()
        target=opened.lesson if opened else lessons.order_by("position","pk").first()
        if target:checkpoint(target.title,"Enrolled course",opened.updated_at if opened else e.last_accessed_at or e.created_at,
                              "/learn/"+e.course.slug+"/"+str(target.pk),str(opened.watch_percentage)+"%" if opened else None,
                              getattr(getattr(e.course,"englishresource",None),"pk",None))
    if plan and plan.sequence_at and plan.priorities:checkpoint("My learning plan","Learning plan",plan.sequence_at,"/language-learning/plan")
    if plan and plan.recall_started_at:
        checkpoint("Vocabulary flashcards","Vocabulary recall",plan.recall_started_at,"/language-learning/plan#vocabulary")
    if plan and plan.revision_at and plan.revision_booking_id and reports.filter(booking_id=plan.revision_booking_id,
            **{"content__"+plan.revision_kind+"__0__isnull":False}).exists():
        checkpoint("Vocabulary revision" if plan.revision_kind=="words" else "Grammar revision","Revision",plan.revision_at,
                   archive(plan.revision_booking_id)+"#feedback")
    return dict(goal=goal,current_level=profile.current_level if profile else None,target=profile.target_level if profile else None,
                placement=level,skills=list(SKILLS),priorities=priorities,preferences=profile.preferences if profile else [],
                recommendations=recommendations,teacher_advice=advice,completed_practice=attempts.count(),
                revision=dict(booking=plan.revision_booking_id,kind=plan.revision_kind) if plan and plan.revision_at else None,
                checkpoints=sorted(resume,key=lambda r:(r["date"],r["href"]),reverse=True),demo=local)


class Plan(EnglishView):
    permission_classes=[IsAuthenticated]
    def get(self,request):
        require_role(request.user,"student")
        return Response(study_view(request.user))
    @transaction.atomic
    def post(self,request):
        require_role(request.user,"student")
        d=validated(PlanWrite,request.data)
        row,_=StudySequence.objects.select_for_update().get_or_create(learner=request.user,local_qa=demo())
        if d["action"]=="sequence":
            priorities=d.get("priorities")
            if priorities is None or len(set(priorities))!=len(priorities):raise s.ValidationError("Choose distinct priorities.")
            row.priorities=priorities
            row.sequence_at=timezone.now()
        elif d["action"]=="revision":
            kind=d.get("kind")
            if not kind:raise s.ValidationError("Choose a revision topic.")
            report=get_object_or_404(current_reports(scope(request.user).values("pk")),booking_id=d.get("booking"),
                                     **{"content__"+kind+"__0__isnull":False})
            if row.revision_booking_id==report.booking_id and row.revision_kind==kind and row.revision_at:
                return Response(study_view(request.user))
            row.revision_booking_id=report.booking_id
            row.revision_at=timezone.now()
            row.revision_kind=kind
        else:
            row.revision_at=None
            row.revision_booking_id=None
            row.revision_kind=""
        row.save()
        return Response(study_view(request.user))
