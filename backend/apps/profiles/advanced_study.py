"""Learner-owned extensions to StudySequence. Attempts and grades remain in practice/LMS."""
from datetime import timedelta

from django.db import transaction
from django.db.models import Count, F, IntegerField, OuterRef, Subquery, Sum
from django.db.models.functions import Cast, TruncDate
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers as s
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from common.english import EnglishView, StrictInput, conflict, page, require_role, validated
from .education_models import DailyPracticeChoice, StudySequence, StudyWord, WordRecall
from .english_plan import study_view
from .english_study import completed_curriculum_resources, demo, owned_attempts, resources
from .learning_progress import current_reports
from .lesson_management import scope
from .study_calendar import learner_zone
from .study_week import weekly_rows
from .study_attempt_policy import activity_identity
from .education_models import AcademicRelease


def next_interval(previous, rating):
    if rating == "again":
        return 1
    if rating == "difficult":
        return 2
    return min(90, max(3, previous * 2) if rating == "good" else max(7, previous * 3))


class Targets(StrictInput):
    minutes_per_day = s.IntegerField(min_value=1, max_value=720, required=False)
    days_per_week = s.IntegerField(min_value=1, max_value=7, required=False)
    activities_per_week = s.IntegerField(min_value=1, max_value=100, required=False)
    reviews_per_week = s.IntegerField(min_value=1, max_value=700, required=False)
    objective = s.CharField(max_length=180, required=False)
    reminders = s.BooleanField(required=False)


class GoalWrite(StrictInput):
    targets = Targets()
    version = s.IntegerField(min_value=1)


class Replace(StrictInput):
    resource = s.UUIDField()


class Follow(StrictInput):
    edition = s.UUIDField()
    version = s.IntegerField(min_value=1)


def curriculum_progress(user,seq):
    pinned=(seq.weekly_targets if seq else {}).get("curriculum_edition")
    if not pinned:
        return None
    from .academics import discovery
    release=AcademicRelease.objects.filter(pk=pinned,item__in=discovery().filter(kind="curriculum")).first()
    if release is None:
        return {"unavailable":True}
    data=release.content
    modules=data.get("modules",[])
    ids={pk for m in modules for pk in m["resources"]}
    eligible=resources().filter(pk__in=ids)
    from .english_study import card
    members={str(r.pk):card(r) for r in eligible}
    finished=completed_curriculum_resources(user,ids)
    completed=0
    next_task=None
    blocked=False
    for m in modules:
        remaining=[pk for pk in m["resources"] if pk not in finished]
        if m["resources"] and not remaining:
            completed+=1
        elif next_task is None and not blocked:
            if remaining and remaining[0] in members:
                next_task={**members[remaining[0]],"module":m["title"],"module_objective":m["objective"]}
            else:
                blocked=True
    return dict(title=data["title"],edition=release.number,total=len(modules),finished=completed,
        next=next_task,blocked=blocked,newer=release.item.live_id!=release.pk,unavailable=False)


class PersonalWord(StrictInput):
    word = s.CharField(max_length=160)
    definition = s.CharField(max_length=1000)
    example = s.CharField(max_length=1000, required=False)
    part_of_speech = s.CharField(max_length=140, required=False)
    key = s.UUIDField()


class ImportWord(StrictInput):
    origin = s.ChoiceField(choices=("feedback","practice","attempt"))
    revision = s.UUIDField()
    index = s.IntegerField(min_value=0, max_value=99)


class Rating(StrictInput):
    key = s.UUIDField()
    version = s.IntegerField(min_value=1)
    rating = s.ChoiceField(choices=("again","difficult","good","easy"))


class WordFilters(StrictInput):
    view=s.ChoiceField(choices=("all","new","due","difficult","history"),default="all")
    page=s.IntegerField(min_value=1,required=False)


class WordCollection(EnglishView):
    permission_classes=[IsAuthenticated]

    def get(self,request):
        require_role(request.user,"student")
        view=validated(WordFilters,request.query_params.dict())["view"]
        words=StudyWord.objects.filter(sequence__learner=request.user,sequence__local_qa=demo())
        events=WordRecall.objects.filter(word__in=words).select_related("word").order_by("-created_at","-pk")
        if view=="history":
            return page(request,events,lambda e:dict(id=e.pk,term=e.word.content["word"],rating=e.rating,
                reviewed=e.reviewed_on,due=e.next_due,source=e.word.source_label))
        if view=="new":
            words=words.filter(version=1)
        elif view=="due":
            words=words.filter(due__lte=timezone.localdate(timezone=learner_zone(request.user)))
        elif view=="difficult":
            last=WordRecall.objects.filter(word=OuterRef("pk")).order_by("-created_at","-pk")
            words=words.annotate(last_rating=Subquery(last.values("rating")[:1])).filter(last_rating__in=["again","difficult"])
        return page(request,words.order_by("due","pk"),render_word)


def sequence_for_write(user):
    return StudySequence.objects.select_for_update().get_or_create(learner=user,local_qa=demo())[0]


def render_word(w):
    return dict(id=w.pk, **w.content, source=w.source_label, due=w.due, version=w.version)


class Development(EnglishView):
    permission_classes = [IsAuthenticated]

    def get(self,request):
        user = request.user
        require_role(user,"student")
        zone = learner_zone(user)
        today = timezone.localdate(timezone=zone)
        monday = today - timedelta(days=today.weekday())
        seq = StudySequence.objects.filter(learner=user,local_qa=demo()).first()
        curriculum=curriculum_progress(user,seq)
        plan = study_view(user)
        attempts = owned_attempts(user).filter(submitted_at__isnull=False)
        dismissed = DailyPracticeChoice.objects.filter(sequence=seq, day=today).values_list("resource_id",flat=True)
        candidates = [r for r in plan["recommendations"] if not r["href"]]
        excluded = set(attempts.filter(resource_id__in=[r["id"] for r in candidates]).values_list("resource_id",flat=True))
        excluded.update(dismissed)
        budget=(seq.weekly_targets if seq else {}).get("minutes_per_day")
        eligible=resources().filter(course=None)
        if budget:
            eligible=eligible.exclude(definition__content__duration_minutes__gt=budget,
                                      definition__content__has_key="duration_minutes")
        eligible_ids=set(eligible.filter(pk__in=[r["id"] for r in candidates]).values_list("pk",flat=True))
        pick = next((r for r in candidates if r["id"] not in excluded and r["id"] in eligible_ids), None)
        if not pick:
            from .english_study import card
            row = eligible.exclude(pk__in=attempts.values("resource_id")).exclude(pk__in=dismissed).first()
            if row:
                pick = {**card(row),"reason":"An available practice activity you have not completed."}
        if pick:
            pick["resume"] = next((c["href"] for c in plan["checkpoints"] if c["resource"] == pick["id"]), None)
        task=(curriculum or {}).get("next")
        if task and not task["href"] and task["id"] not in excluded and eligible.filter(pk=task["id"]).exists():
            pick={**task,"reason":"Next activity in your selected curriculum: "+task["module"],
                  "resume":next((c["href"] for c in plan["checkpoints"] if c["resource"]==task["id"]),None)}
        words = StudyWord.objects.filter(sequence=seq)
        due = words.filter(due__lte=today).order_by("due","pk")
        next_word=due.first()
        events = WordRecall.objects.filter(word__sequence=seq)
        published = current_reports(scope(user).values("pk")).order_by("-created_at","-pk")
        recent = list(published[:8])
        def entries(field):
            return [dict(revision=r.pk,index=i,**item) for r in recent for i,item in enumerate(r.content.get(field,[])) if isinstance(item,dict)]
        days,week,recalls=weekly_rows(user,monday,zone)
        totals=attempts.aggregate(correct=Sum(Cast("result__correct",IntegerField())),possible=Sum(Cast("result__possible",IntegerField())))
        from .academics import discovery
        from .english_specialties import SKILLS
        # At most one published objective per skill, not a copy of the question bank.
        lessons=discovery().filter(kind="resource")
        next_steps={}
        for skill in SKILLS:
            item=lessons.filter(live__content__skills__contains=[skill]).exclude(
                live__practice_id__in=attempts.values("resource_id")).order_by("live__content__title","pk").first()
            if item:
                next_steps[skill]=dict(objective=item.live.content.get("objective",""),title=item.live.content["title"],
                                       resource=item.live.practice_id)
        corrections=entries("corrections")
        topics={c["topic"].strip().casefold() for c in corrections if c.get("topic")}
        matched={}
        if topics:
            for item in discovery().filter(kind="resource",live__content__skills__contains=["grammar"],
                    live__content__topic__in=[c["topic"] for c in corrections if c.get("topic")]).order_by("pk"):
                matched.setdefault(item.live.content["topic"].strip().casefold(),item.live.practice_id)
        for c in corrections:
            c["practice_id"]=matched.get((c.get("topic") or "").strip().casefold())
        return Response(dict(day=today,week_start=monday,timezone=zone.key,daily=pick,curriculum=curriculum,
            targets={k:v for k,v in seq.weekly_targets.items() if k!="curriculum_edition"} if seq else {},
            version=seq.targets_version if seq else 1,demo=demo(),
            week=dict(activities=week.count(),reviews=recalls.count(),days=len(days)),objective=totals,
            feedback_skills=entries("skills"),next_steps=next_steps,
            by_skill=dict(attempts.order_by().values("resource__category").annotate(n=Count(activity_identity(),distinct=True)).values_list("resource__category","n")),
            milestones=[] if demo() else [label for yes,label in (
                (attempts.exists(),"First practice activity finished"),(events.exists(),"First vocabulary recall recorded"),
                (attempts.filter(resource__category="writing").exists(),"First writing activity finished"),
                ((curriculum or {}).get("finished",0)>0,"Finished the activities in a curriculum module"),
                (len(days)>=3,"Studied on three days this week")) if yes],
            due=due.count(),next_word=render_word(next_word) if next_word else None,
            recent_reviews=list(events.order_by("-created_at","-pk").annotate(term=F("word__content__word")).values(
                "term","rating","reviewed_on","next_due")[:10]),words=entries("words"),corrections=corrections))

    @transaction.atomic
    def post(self,request,action):
        user=request.user
        require_role(user,"student")
        seq=sequence_for_write(user)
        today=timezone.localdate(timezone=learner_zone(user))
        if action=="targets":
            d=validated(GoalWrite,request.data)
            if seq.targets_version!=d["version"]:
                conflict("study_changed","Reload your study targets before editing.")
            seq.weekly_targets={**{k:v for k,v in seq.weekly_targets.items() if k=="curriculum_edition"},**d["targets"]}
            seq.targets_version+=1
            seq.save(update_fields=["weekly_targets","targets_version"])
        elif action=="follow":
            from .academics import discovery
            d=validated(Follow,request.data)
            get_object_or_404(discovery(),kind="curriculum",live_id=d["edition"])
            if seq.weekly_targets.get("curriculum_edition")!=str(d["edition"]):
                if d["version"]!=seq.targets_version:
                    conflict("study_changed","Reload your plan before choosing a curriculum.")
                seq.weekly_targets={**seq.weekly_targets,"curriculum_edition":str(d["edition"])}
                seq.targets_version+=1
                seq.save(update_fields=["weekly_targets","targets_version"])
        elif action=="begin-recall":
            validated(StrictInput,request.data)
            if not seq.recall_started_at and StudyWord.objects.filter(sequence=seq,due__lte=today).exists():
                seq.recall_started_at=timezone.now()
                seq.save(update_fields=["recall_started_at"])
        elif action=="replace":
            d=validated(Replace,request.data)
            r=get_object_or_404(resources(),pk=d["resource"],course=None)
            DailyPracticeChoice.objects.get_or_create(sequence=seq,resource=r,day=today)
        elif action=="personal":
            d=validated(PersonalWord,request.data)
            key="personal:"+str(d.pop("key"))
            row,created=StudyWord.objects.get_or_create(sequence=seq,source_key=key,defaults=dict(
                source_label="Personal vocabulary",content=d,due=today))
            if not created and row.content!=d:
                conflict("word_changed","Please try adding this word again.")
        else:
            d=validated(ImportWord,request.data)
            if d["origin"]=="feedback":
                report=get_object_or_404(current_reports(scope(user).values("pk")),pk=d["revision"])
                cards=report.content.get("words",[])
                label="Published lesson feedback"
                extra={}
            else:
                if d["origin"]=="attempt":
                    attempt=get_object_or_404(owned_attempts(user),pk=d["revision"],submitted_at__isnull=False)
                    r=attempt.resource
                else:
                    r=get_object_or_404(resources(),pk=d["revision"],course=None)
                cards=r.definition.get("content",{}).get("cards",[])
                label=r.title
                edition=getattr(r,"academic_release",None)
                extra=edition.content if edition else {}
                # The same edition/card imported from the library and history is one word.
                d.update(origin="practice",revision=r.pk)
            if d["index"]>=len(cards):
                raise s.ValidationError("This word is not available.")
            source=cards[d["index"]]
            content={k:source.get(k) or extra.get(k,"") for k in (
                "word","definition","example","pronunciation","usage","part_of_speech")}
            if not content["word"] or not content["definition"]:
                raise s.ValidationError("This entry needs a word and a meaning.")
            StudyWord.objects.get_or_create(sequence=seq,source_key=f"{d['origin']}:{d['revision']}:{d['index']}",
                defaults=dict(source_label=label,content=content,due=today))
        return Response({"saved":True})


class Recall(EnglishView):
    permission_classes=[IsAuthenticated]

    @transaction.atomic
    def post(self,request,pk):
        require_role(request.user,"student")
        d=validated(Rating,request.data)
        seq=get_object_or_404(StudySequence.objects.select_for_update(),learner=request.user,local_qa=demo())
        w=get_object_or_404(StudyWord.objects.select_for_update(),pk=pk,sequence=seq)
        previous=WordRecall.objects.filter(word=w,request_key=d["key"]).first()
        if previous:
            if previous.rating!=d["rating"]:
                conflict("recall_changed","Please reload your vocabulary.")
            return Response(dict(due=previous.next_due))
        today=timezone.localdate(timezone=learner_zone(request.user))
        if w.version!=d["version"] or w.due>today:
            conflict("recall_changed","This card was already reviewed. Reload your vocabulary.")
        w.interval=next_interval(w.interval,d["rating"])
        w.due=today+timedelta(days=w.interval)
        w.version+=1
        w.save(update_fields=["interval","due","version"])
        WordRecall.objects.create(word=w,request_key=d["key"],rating=d["rating"],reviewed_on=today,next_due=w.due)
        if seq.recall_started_at and not StudyWord.objects.filter(sequence=seq,due__lte=today).exists():
            seq.recall_started_at=None
            seq.save(update_fields=["recall_started_at"])
        return Response(dict(due=w.due))
