"""Weekly drill-downs use the same owner, reporting range and units as the plan."""
from datetime import datetime, time, timedelta
from django.db.models import Count, Q, Exists, OuterRef
from django.db.models.functions import TruncDate
from django.utils import timezone
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from common.english import EnglishView, StrictInput, page, validated
from .education_models import AcademicRelease, StudySequence, WordRecall
from .english_study import demo, owned_attempts
from .study_attempt_policy import activity_identity
from .study_calendar import learner_zone


def weekly_rows(user, monday, zone):
    start=datetime.combine(monday,time.min,zone)
    end=datetime.combine(monday+timedelta(days=7),time.min,zone)
    submissions=owned_attempts(user).filter(submitted_at__isnull=False).annotate(activity=activity_identity())
    counted=submissions.filter(Q(result__mode__isnull=True)|Q(result__mode="assessed"))
    earlier=counted.filter(activity=OuterRef("activity")).filter(
        Q(submitted_at__lt=OuterRef("submitted_at")) |
        Q(submitted_at=OuterRef("submitted_at"), pk__lt=OuterRef("pk")))
    during=submissions.filter(submitted_at__gte=start,submitted_at__lt=end)
    finished=counted.filter(~Exists(earlier),submitted_at__gte=start,submitted_at__lt=end).order_by("-submitted_at","pk")
    recalls=WordRecall.objects.select_related("word").filter(word__sequence__learner=user,
        word__sequence__local_qa=demo(),reviewed_on__gte=monday,reviewed_on__lt=monday+timedelta(days=7))
    days={}
    for records,field,key in [(during.annotate(day=TruncDate("submitted_at",tzinfo=zone)),"day","submissions"),
                              (finished.annotate(day=TruncDate("submitted_at",tzinfo=zone)),"day","finished"),
                              (recalls,"reviewed_on","reviews")]:
        for rec in records.order_by().values(field).annotate(n=Count("pk")):
            days.setdefault(rec[field],{"day":rec[field],"submissions":0,"finished":0,"reviews":0})[key]=rec["n"]
    return days,finished,recalls.order_by("-created_at","-pk")


class WeekFilters(StrictInput):
    week=serializers.DateField()
    day=serializers.DateField(required=False)
    history=serializers.UUIDField(required=False)
    page=serializers.IntegerField(min_value=1,max_value=100000,required=False)


class WeekDetail(EnglishView):
    permission_classes=[IsAuthenticated]

    def get(self,request,kind):
        filters=validated(WeekFilters,request.query_params.dict())
        week=filters["week"]
        zone=learner_zone(request.user)
        if week.weekday()!=0 or week.year<2000 or week>timezone.localdate(timezone=zone):
            raise serializers.ValidationError("Choose a valid study week.")
        day,history=filters.get("day"),filters.get("history")
        if (day and not week<=day<week+timedelta(days=7)) or (history and (kind!="activities" or day)):
            raise serializers.ValidationError("Choose a day or activity from your study history.")
        days,finished,recalls=weekly_rows(request.user,week,zone)
        if kind=="days":
            return page(request,sorted(days.values(),key=lambda v:v["day"],reverse=True),lambda d:d)
        if kind=="activities":
            rows=owned_attempts(request.user).filter(submitted_at__isnull=False).annotate(activity=activity_identity())
            if history:
                first=get_object_or_404(rows,pk=history)
                finished=rows.filter(activity=first.activity).order_by("-submitted_at","pk")
            elif day:
                finished=rows.filter(submitted_at__gte=datetime.combine(day,time.min,zone),
                    submitted_at__lt=datetime.combine(day+timedelta(days=1),time.min,zone)).order_by("-submitted_at","pk")
            targets=StudySequence.objects.filter(learner=request.user,local_qa=demo()).values_list("weekly_targets",flat=True).first() or {}
            from .academics import discovery
            curriculum=AcademicRelease.objects.filter(pk=targets.get("curriculum_edition"),
                item__in=discovery().filter(kind="curriculum")).values_list("content",flat=True).first() or {}
            linked={rid for module in curriculum.get("modules",[]) for rid in module["resources"]}
            return page(request,finished,lambda a:dict(id=a.pk,title=a.resource.title,skill=a.resource.category,
                day=timezone.localtime(a.submitted_at,zone).date(),
                result={k:a.result[k] for k in ("correct","possible","mode","number") if k in a.result},
                curriculum=curriculum.get("title") if str(a.resource_id) in linked else None,kind=a.resource.definition.get("kind")))
        if day:recalls=recalls.filter(reviewed_on=day)
        return page(request,recalls,lambda r:dict(id=r.pk,word=r.word.content["word"],day=r.reviewed_on,
            rating=r.rating,next=r.next_due,source=r.word.source_label))
