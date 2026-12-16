"""Participant-owned independent practice; no enrollment, grade or financial side effects."""
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import F, Q, OuterRef, Subquery
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.templatetags.static import static
from rest_framework import serializers as s
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from common.english import EnglishView, StrictInput, conflict, page, require_role, validated
from apps.courses.services import CourseService
from apps.courses.models import CourseReview, Enrollment
from . import qa_timing
from .language_access import public_learning
from .activity_content import public_content, evaluate
from .education_models import EnglishResource, PracticeAttempt
from .study_attempt_policy import assessed_limit, assessment_state
from .english_specialties import LEVELS, GOALS, SKILLS, SPECIALTIES, EXAMS


def demo():
    return qa_timing.model() is not None


def language_resources(code="en"):
    rows = EnglishResource.objects.filter(academic_release__item__language_id=code)
    if code == "en":
        return rows | EnglishResource.objects.filter(academic_release=None)
    return rows.filter(academic_release__item__live=F("academic_release"))


def resources(code="en"):
    # Approval of the mapping is independent of the LMS publication/review gate.
    latest = CourseReview.objects.filter(course_id=OuterRef("pk")).order_by("-created_at","-pk")
    courses = CourseService.get_published_courses().annotate(decision=Subquery(latest.values("status")[:1])).filter(decision__in=["approved","published"])
    return language_resources(code).select_related("course","academic_release").filter(
        local_qa=demo(), withdrawn=False, approved_at__isnull=False, reviewer__isnull=False
    ).filter(Q(course=None) | Q(course__in=courses) | Q(local_qa=True,course__in=CourseService.get_published_courses())).order_by("title","pk")


def completed_curriculum_resources(user, ids):
    # A submitted edition still counts after withdrawal, without making it discoverable.
    finished = set(PracticeAttempt.objects.filter(
        learner=user, resource_id__in=ids, resource__local_qa=demo(), submitted_at__isnull=False
    ).values_list("resource_id", flat=True))
    finished.update(resources().filter(pk__in=ids, course_id__in=Enrollment.objects.filter(
        user=user, status="completed").values("course_id")).values_list("pk", flat=True))
    return {str(key) for key in finished}


def card(r):
    return dict(id=r.pk,title=r.course.title if r.course_id else r.title, level=r.level, category=r.category,
                **({"edition_label": r.course.local_display_label} if r.course_id and r.course.local_display_label else {}),
                objective=r.objective, demo=r.local_qa, attempt_limit=assessed_limit(r),
                href="/courses/"+r.course.slug if r.course_id else None)


class CatalogFilters(StrictInput):
    level=s.ChoiceField(choices=LEVELS,required=False)
    objective=s.ChoiceField(choices=GOALS,required=False)
    category=s.ChoiceField(choices=set(SKILLS)|set(SPECIALTIES)|set(EXAMS),required=False)
    page=s.IntegerField(min_value=1,required=False)


class Catalogue(EnglishView):
    permission_classes=[AllowAny]
    def get(self,request,mode):
        filters=validated(CatalogFilters,request.query_params.dict())
        filters.pop("page",None)
        return page(request,resources().filter(course__isnull=mode=="practice",**filters),card)


def owned_attempts(user, code="en"):
    require_role(user,"student")
    historical=Q(resource__academic_release__item__language_id=code,submitted_at__isnull=False,resource__withdrawn=True,resource__local_qa=demo(),
                 resource__academic_release__isnull=False)
    return PracticeAttempt.objects.select_related("resource","resource__academic_release").filter(
        Q(resource__in=resources(code).filter(course=None))|historical,learner=user)


def attempt_view(a):
    d=a.resource.definition
    edition=getattr(a.resource,"academic_release",None)
    policy=assessment_state(a.learner,a.resource)
    reveal=bool(a.submitted_at and (not policy or policy["released"]))
    content=public_content(d["content"],reveal)
    if a.submitted_at and not reveal and "questions" in content:
        for q,source,outcome in zip(content["questions"],d["content"]["questions"],(a.result or {}).get("results",[])):
            if outcome is False and source.get("hint"):
                q["hint"]=source["hint"]
    return dict(id=a.pk,resource=a.resource_id,title=a.resource.title,kind=d["kind"],objective=a.resource.objective,category=a.resource.category,instructions=d.get("instructions",""),
                policy=policy,retired=a.resource.withdrawn,transcript=edition.content.get("transcript","") if edition and reveal else "",
                content=content,answers=a.answers,
                result=a.result,version=a.version,submitted=a.submitted_at,date=a.updated_at,demo=a.resource.local_qa,
                audio=(f"/api/v1/english/study/attempts/{a.pk}/audio/" if edition else
                       static("english-practice/"+a.resource.audio_file+".mp3")) if a.resource.audio_file else None)


class AttemptWrite(StrictInput):
    version=s.IntegerField(min_value=1)
    submit=s.BooleanField()
    answers=s.ListField(max_length=24)


class Practice(EnglishView):
    permission_classes=[IsAuthenticated]
    def get(self,request,pk=None,resource=None,code="en"):
        public_learning(code)
        rows=owned_attempts(request.user,code)
        if resource:
            r=get_object_or_404(resources(code),pk=resource,course=None)
            return Response({"policy":assessment_state(request.user,r)})
        if pk: return Response(attempt_view(get_object_or_404(rows,pk=pk)))
        return page(request,rows.order_by("-updated_at","pk"),lambda a: dict(id=a.pk,title=a.resource.title,date=a.updated_at,
                    submitted=a.submitted_at,result=a.result,demo=a.resource.local_qa))

    @transaction.atomic
    def post(self,request,resource,code="en"):
        public_learning(code)
        require_role(request.user,"student")
        get_user_model().objects.select_for_update().get(pk=request.user.pk)
        r=get_object_or_404(resources(code),pk=resource,course=None)
        policy=assessment_state(request.user,r)
        if policy and not policy["remaining"]:
            conflict("assessment_finished","Your assessed attempts are finished. Review your answers in practice history.")
        a,_=PracticeAttempt.objects.get_or_create(learner=request.user,resource=r,submitted_at=None)
        return Response(attempt_view(a))

    @transaction.atomic
    def put(self,request,pk,code="en"):
        public_learning(code)
        require_role(request.user,"student")
        get_user_model().objects.select_for_update().get(pk=request.user.pk)
        a=get_object_or_404(owned_attempts(request.user,code).select_for_update(of=("self",)),pk=pk)
        d=validated(AttemptWrite,request.data)
        answers=d["answers"]
        if a.submitted_at or d["version"]!=a.version: conflict("practice_changed","Reload your practice attempt before editing.")
        c=a.resource.definition["content"]
        n=len(c.get("questions",[])) or 1
        if len(answers)>n or any(not ((isinstance(v,str) and len(v)<=2400) or
                (isinstance(v,list) and len(v)<=6 and all(isinstance(i,str) and len(i)<=350 for i in v))) for v in answers):
            raise s.ValidationError("Please check your answers.")
        if d["submit"]:
            if "questions" in c: a.result=evaluate(c,answers)
            else:
                if len(answers)!=1 or not isinstance(answers[0],str) or not answers[0].strip():
                    raise s.ValidationError("Add a short reflection before finishing.")
                a.result=dict(submitted=1,possible=0,results=[None],correct=0,incorrect=0)
            policy=assessment_state(request.user,a.resource)
            if policy:
                if not policy["remaining"]:
                    conflict("assessment_finished","Your assessed attempts are finished. Review your practice history.")
                if policy["released"]:
                    a.result=dict(mode="revision",released=True,number=None,submitted=n,possible=0,
                                  correct=0,incorrect=0,results=[None]*n)
                else:
                    a.result.update(mode="assessed",number=policy["used"]+1,
                                    released=a.result["incorrect"]==0 or policy["remaining"]==1)
            a.submitted_at=timezone.now()
        a.answers=answers
        a.version+=1
        a.save()
        return Response(attempt_view(a))
