"""Editorial governance for English study content; delivery and scoring stay in their owning apps."""
import json
from pathlib import Path
from uuid import uuid4

from django.contrib.staticfiles import finders
from django.db import transaction
from django.db.models import F, Q
from django.shortcuts import get_object_or_404
from django.http import FileResponse,Http404
from django.utils import timezone
from rest_framework import serializers as s
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from common.english import EnglishView, StrictInput, conflict, english, page, validated
from .language_access import SUBJECTS, levels, public_learning, scopes
from apps.courses.models import ResourceLibraryItem
from apps.courses.services import ResourceLibraryService
from .activity_content import Definition, Question, public_content
from .education_models import AcademicDecision, AcademicItem, AcademicRelease, EnglishResource, StudySequence
from .english_specialties import LEVELS, SKILLS, SPECIALTIES, EXAMS
from .english_study import card, completed_curriculum_resources, demo, owned_attempts, resources
from .education_models import ProfessionalCategory
from .professional import can_manage, course_options

PATHS={**{k:v[0] for k,v in SPECIALTIES.items() if k!="exam_preparation"},
       **{k:EXAMS[k]+" preparation" for k in ("ielts","toefl")}}
PERMISSIONS={"author":"profiles.add_academicitem","review":"profiles.approve_english_resource",
             "publish":"profiles.publish_academicitem"}


def rights(user,pathway=None,code='en'):
    return {k:bool(paths) if pathway is None else "" in paths or pathway in paths
            for k,paths in scopes(user,code).items()}


def items(code='en'):
    return AcademicItem.objects.filter(language_id=code,local_qa=demo())


def available(code="en"):
    return items(code).filter(live__isnull=False).select_related("live","live__practice")


def optional(n):
    return s.CharField(max_length=n,required=False,allow_blank=True)


def ids(limit):
    return s.ListField(child=s.UUIDField(),max_length=limit,required=False)


class Module(StrictInput):
    title=s.CharField(max_length=120)
    objective=s.CharField(max_length=500)
    resources=ids(24)  # Existing EnglishResource practice editions or reviewed course mappings.


class Content(StrictInput):
    professional_categories=ids(40)
    professional_courses=ids(40)
    title=s.CharField(max_length=120)
    pathway=s.ChoiceField(choices=PATHS)
    level=s.ChoiceField(choices=LEVELS)
    skills=s.ListField(child=s.ChoiceField(choices=SKILLS),min_length=1,max_length=7)
    description=optional(2400)
    objective=optional(1000)
    audience=optional(700)
    entry_level=s.ChoiceField(choices=LEVELS,allow_blank=True,required=False)
    prerequisite=optional(700)
    completion=optional(700)
    modules=Module(many=True,max_length=24,required=False)
    topic=optional(160)
    source=optional(400)
    licence=optional(400)
    difficulty=s.ChoiceField(choices=("introductory","standard","stretch"),required=False)
    guidance=optional(1600)   # Staff and authorized teachers only.
    transcript=optional(8000) # Only released after an owned submitted listening attempt.
    audio=s.SlugField(max_length=50,allow_blank=True,required=False)
    attachment=s.UUIDField(allow_null=True,required=False)
    rules=optional(2400)
    examples=optional(1800)
    mistakes=optional(1800)
    corrected=optional(1800)
    preparation=optional(1200)
    part_of_speech=optional(140)
    usage=optional(1000)
    related_words=optional(600)
    related=ids(12)
    bank=ids(20)  # Pinned published question release IDs, not mutable question drafts.
    question=Question(required=False)
    definition=Definition(required=False)
    attempt_limit=s.ChoiceField(choices=(2,3),required=False)


def checked_content(raw,kind,ready=False,code="en"):
    data=Content(data=raw,context={"draft":not ready})
    if code != "en":
        data.fields["level"].choices = levels(code)
        data.fields["entry_level"].choices = levels(code)
        data.fields["pathway"].choices = SUBJECTS
    data.is_valid(raise_exception=True)
    d=json.loads(json.dumps(data.validated_data,default=str))
    allowed={"title","pathway","level","skills","objective","description","source","licence","topic"}
    allowed.update({"curriculum":{"audience","entry_level","prerequisite","completion","modules"},
                    "resource":{"definition","bank","attachment","related","audio","transcript","rules","examples","mistakes","corrected","preparation","part_of_speech","usage","related_words","guidance"},
                    "question":{"question","difficulty"}}[kind])
    if kind=="resource":allowed.add("attempt_limit")
    if kind in ("resource","curriculum"):allowed.add("professional_categories")
    if kind=="curriculum":allowed.add("professional_courses")
    if set(d)-allowed or len(set(d["skills"]))!=len(d["skills"]):
        raise s.ValidationError("Check the fields and skills selected for this material.")
    if code != "en":
        # Never attach the English audio library or apply English text folding in another script.
        if d.get("audio"):
            raise s.ValidationError("Listening audio needs independent clearance for this language.")
        for question in [d.get("question", {}), *d.get("definition", {}).get("content", {}).get("questions", [])]:
            if question.get("kind") == "blank" and (question.get("ignore_case") or question.get("normalize_spaces")):
                raise s.ValidationError("Use exact text matching for this language.")
    if not ready:return d
    for field, rows in (("professional_categories", ProfessionalCategory.objects.filter(archived=False)),
                        ("professional_courses", course_options())):
        keys=d.get(field, [])
        if keys and rows.filter(pk__in=keys).count()!=len(keys):
            raise s.ValidationError({field:"Select distinct, currently available entries before review."})
    if d.get("professional_courses") and not d.get("professional_categories"):
        raise s.ValidationError({"professional_categories":"Choose a professional category for these courses."})
    if not all(d.get(k) for k in ("objective","source","licence")):
        raise s.ValidationError("Add a learning objective, source and licence before review.")
    if kind=="question" and not d.get("question"):
        raise s.ValidationError("Add the question before submitting it.")
    if kind=="curriculum" and (not d.get("modules") or not d.get("completion") or not d.get("audience")):
        raise s.ValidationError("Add intended learners, a module and completion requirements.")
    links=set(d.get("related",[]))
    for m in d.get("modules",[]):
        if not m.get("resources") or len(set(m["resources"]))!=len(m["resources"]):
            raise s.ValidationError("Select distinct published resources for each module.")
        links.update(m["resources"])
    if links and resources(code).filter(pk__in=links).count()!=len(links):
        raise s.ValidationError("A selected course or resource is no longer available.")
    if kind=="resource":
        if not d.get("definition"):raise s.ValidationError("Add a practice activity before review.")
        if d.get("bank"):
            if len(set(d["bank"]))!=len(d["bank"]) or bank_releases(d,code).count()!=len(d["bank"]):
                raise s.ValidationError("Choose available reviewed bank questions.")
            composed(d,code)
        if d["skills"][0]=="listening" and not d.get("audio"):
            if code == "en" or not safe_files().filter(pk=d.get("attachment"),content_type__startswith="audio/").exists():
                raise s.ValidationError("Listening practice needs a rights-cleared audio asset.")
        if d.get("audio") and not approved_audio(d["audio"]):
            raise s.ValidationError("Select an available reviewed audio asset.")
        if d.get("attachment") and not safe_files().filter(pk=d["attachment"]).exists():
            raise s.ValidationError("Select a reviewed public library file.")
    return d


def approved_audio(slug):
    # Only application-maintained assets. No URLs, user paths, or unbounded reads.
    from django.utils.text import slugify
    if not slug or slugify(slug)!=slug:return None
    for ext in ("mp3","wav"):
        match=finders.find(f"english-practice/{slug}.{ext}")
        if match and 0<Path(match).stat().st_size<=12*1024*1024:return Path(match)
    return None


class AttemptAudio(EnglishView):
    permission_classes=[IsAuthenticated]
    def get(self,request,pk):
        attempt=get_object_or_404(owned_attempts(request.user),pk=pk,resource__academic_release__isnull=False)
        file=approved_audio(attempt.resource.audio_file)
        if not file:raise Http404()
        response=FileResponse(file.open("rb"),content_type="audio/mpeg" if file.suffix==".mp3" else "audio/wav")
        response["X-Content-Type-Options"]="nosniff"
        return response


def safe_files():
    return ResourceLibraryItem.objects.filter(visibility="public",course=None,review_status__in=("approved","published"),
        malware_scan_status="clean").exclude(storage_key="")


def bank_releases(d,code='en'):
    return AcademicRelease.objects.filter(pk__in=d.get("bank",[])).filter(
        pk__in=available(code).filter(kind="question").values("live_id"))


def check_bank_scope(user,data,capability,code='en'):
    ids=set(data.get("bank",[]))
    if not ids:return
    paths=scopes(user,code)[capability]
    if "" not in paths and bank_releases(data,code).filter(content__pathway__in=list(paths)).count()!=len(ids):
        raise PermissionDenied()


def composed(d,code='en'):
    definition={**d["definition"],"content":dict(d["definition"]["content"]),"title":d["title"]}
    if d.get("bank"):
        questions={str(r.pk):r.content["question"] for r in bank_releases(d,code)}
        if set(questions)!=set(d["bank"]):raise s.ValidationError("The selected bank edition is unavailable.")
        definition["content"]["questions"]=[*definition["content"].get("questions",[]),*(questions[k] for k in d["bank"])]
    return validated(Definition,definition)


def event(item,user,action,area="",comment=""):
    AcademicDecision.objects.create(item=item,actor=user,action=action,area=area,comment=comment,snapshot=item.draft)


class Create(StrictInput):
    kind=s.ChoiceField(choices=("curriculum","resource","question"))
    content=s.DictField()


class Update(StrictInput):
    action=s.ChoiceField(choices=("save","submit","changes","approve","publish","archive"))
    token=s.UUIDField()
    content=s.DictField(required=False)
    area=s.ChoiceField(choices=("accuracy","alignment","rights","accessibility","completeness"),required=False)
    comment=optional(1600)


class DeskFilters(StrictInput):
    section=s.ChoiceField(choices=("mine","curricula","resources","questions","review","publication","history"),required=False)
    state=s.ChoiceField(choices=("draft","submitted","changes","approved","published","archived"),required=False)
    language=s.ChoiceField(choices=("en",),required=False)
    level=s.ChoiceField(choices=LEVELS,required=False)
    pathway=s.ChoiceField(choices=PATHS,required=False)
    skill=s.ChoiceField(choices=SKILLS,required=False)
    q=s.CharField(max_length=100,required=False)
    author=s.CharField(max_length=100,required=False)
    sort=s.ChoiceField(choices=("updated","title","oldest"),default="updated")
    page=s.IntegerField(min_value=1,required=False)


def editorial_queue(rows, params, actor, code="en"):
    filters = DeskFilters(data=params)
    if code != "en":
        filters.fields["language"].choices = [code]
        filters.fields["level"].choices = levels(code)
        filters.fields["pathway"].choices = SUBJECTS
    filters.is_valid(raise_exception=True)
    f=filters.validated_data
    section=f.get("section")
    kind={"curricula":"curriculum","resources":"resource","questions":"question"}.get(section)
    if kind:rows=rows.filter(kind=kind)
    if section=="mine":rows=rows.filter(author=actor)
    if section=="review":rows=rows.filter(state="submitted")
    if section=="publication":rows=rows.filter(state="approved")
    if section=="history":rows=rows.filter(releases__isnull=False).distinct()
    if "q" in f:rows=rows.filter(draft__title__icontains=f["q"])
    if "author" in f:rows=rows.filter(author__full_name__icontains=f["author"])
    if "state" in f:rows=rows.filter(state=f["state"])
    for key in ("level","pathway"):
        if key in f:rows=rows.filter(**{"draft__"+key:f[key]})
    if "skill" in f:
        from .english_specialties import membership
        rows=rows.filter(membership("draft__skills",f["skill"],len(SKILLS)))
    return rows.select_related("author","live").order_by({"updated":"-updated_at","title":"draft__title","oldest":"created_at"}[f["sort"]],"pk")


def staff_rows(user,code="en"):
    allowed=scopes(user,code)
    if not any(allowed.values()):raise PermissionDenied()
    visible=Q(pk__in=[])
    for role,paths in allowed.items():
        if paths:
            role_rows=Q(author=user) if role=="author" else (~Q(state="draft")|Q(reviewer=user))
            visible|=role_rows if "" in paths else role_rows & Q(draft__pathway__in=list(paths))
    return items(code).filter(visible)


def staff_card(i):
    return dict(id=i.pk,title=i.draft["title"],kind=i.kind,state=i.state,demo=i.local_qa)


def editor(i,user):
    code=i.language_id
    p=rights(user,i.draft["pathway"],code)
    own=p["author"] and i.author_id==user.pk
    commands=[]
    if own and i.state in ("draft","changes","published","archived"):commands.append("save")
    if own and i.state in ("draft","changes"):commands.append("submit")
    if p["review"] and i.author_id!=user.pk and i.state=="submitted":commands+=["changes","approve"]
    if p["publish"] and i.author_id!=user.pk and (not i.live_id or rights(user,i.live.content["pathway"],code)["publish"]):
        if i.state=="approved" and i.reviewer_id!=user.pk:commands.append("publish")
        if i.live_id:commands.append("archive")
    decisions=i.decisions.all();releases=i.releases.all()
    paths=set().union(*(ps for k,ps in scopes(user,code).items() if k!="author" or i.author_id==user.pk))
    if "" not in paths:
        decisions=decisions.filter(snapshot__pathway__in=list(paths));releases=releases.filter(content__pathway__in=list(paths))
    return dict(**staff_card(i),content=i.draft,token=i.token,commands=commands,
        history=[dict(action=d.action,area=d.area,comment=d.comment,created_at=d.created_at,
                      actor_name=d.actor.full_name if "@" not in d.actor.full_name else "")
                 for d in decisions.select_related("actor").order_by("-created_at","-pk")[:30]],
        releases=list(releases.order_by("-number").values("number","created_at","id")[:30]))


class Desk(EnglishView):
    permission_classes=[IsAuthenticated]

    def get(self,request,pk=None,code="en"):
        rows=staff_rows(request.user,code)
        if pk:return Response(editor(get_object_or_404(rows,pk=pk),request.user))
        return page(request,editorial_queue(rows,request.query_params.dict(),request.user,code),lambda i:{
            **staff_card(i),"author_name":i.author.full_name,"level":i.draft.get("level"),
            "edition":i.live.number if i.live_id else None})

    @transaction.atomic
    def post(self,request,pk=None,code="en"):
        # Serialize privilege withdrawal/attestation with sensitive editorial writes.
        from apps.users.models import User
        u=User.objects.select_for_update().get(pk=request.user.pk)
        if not pk:
            if not rights(u,code=code)["author"]:raise PermissionDenied()
            d=validated(Create,request.data)
            content=checked_content(d["content"],d["kind"],code=code)
            if not rights(u,content["pathway"],code)["author"]:raise PermissionDenied()
            check_bank_scope(u,content,"author",code)
            i=AcademicItem.objects.create(kind=d["kind"],author=u,language_id=english().pk if code=="en" else code,local_qa=demo(),draft=content)
            event(i,u,"create")
            return Response(editor(i,u),status=201)
        i=get_object_or_404(staff_rows(u,code).select_for_update(),pk=pk)
        d=validated(Update,request.data);action=d["action"]
        if i.token!=d["token"]:conflict("academic_changed","Your information has changed. Reload before continuing.")
        if action not in editor(i,u)["commands"]:raise PermissionDenied()
        if ("content" in d)!=(action=="save"):raise s.ValidationError("Save edits separately from a review decision.")
        if action in ("submit","approve","publish"):checked_content(i.draft,i.kind,True,code)
        if action in ("submit","approve","publish"):
            check_bank_scope(u,i.draft,{"submit":"author","approve":"review","publish":"publish"}[action],code)
        if action=="save":
            i.draft=checked_content(d["content"],i.kind,code=code)
            if not rights(u,i.draft["pathway"],code)["author"]:raise PermissionDenied()
            check_bank_scope(u,i.draft,"author",code)
            i.reviewer=None;i.state="draft"
        elif action=="submit":i.state="submitted"
        elif action=="changes":
            if not d.get("comment") or not d.get("area"):raise s.ValidationError("Select a review area and describe the changes needed.")
            i.state="changes"
        elif action=="approve":i.state="approved";i.reviewer=u
        else:
            if i.live_id and i.live.practice_id:EnglishResource.objects.filter(pk=i.live.practice_id).update(withdrawn=True)
            if action=="archive":i.live=None;i.state="archived"
            else:
                if not i.reviewer_id or i.reviewer_id==i.author_id:raise PermissionDenied()
                data=i.draft
                practice=None
                if i.kind=="resource":
                    practice=EnglishResource.objects.create(title=data["title"],category=data["skills"][0],objective=data["pathway"],
                        level=data["level"],definition=composed(data,code),audio_file=data.get("audio",""),author=i.author,
                        reviewer=i.reviewer,approved_at=timezone.now(),local_qa=i.local_qa)
                i.live=AcademicRelease.objects.create(item=i,number=i.releases.count()+1,content=data,
                    publisher=u,reviewer=i.reviewer,practice=practice)
                i.state="published"
        i.token=uuid4();i.save()
        event(i,u,action,d.get("area",""),d.get("comment",""))
        return Response(editor(i,u))


class Options(EnglishView):
    permission_classes=[IsAuthenticated]
    def get(self,request,code="en"):
        staff_rows(request.user,code)
        paths=set().union(*scopes(request.user,code).values())
        questions=available(code).filter(kind="question")
        if "" not in paths:questions=questions.filter(live__content__pathway__in=list(paths))
        from .study_continuity import coverage
        return Response(dict(coverage=coverage(paths) if code=="en" else None,
            rights=rights(request.user,code=code),levels=levels(code),skills=SKILLS,pathways={k:v for k,v in (PATHS if code=='en' else SUBJECTS).items() if "" in paths or k in paths},
            manage_professions=code=='en' and can_manage(request.user),
            professions=list(ProfessionalCategory.objects.filter(archived=False).values("id","industry",title=F("name"))),
            professional_courses=list(course_options().order_by("title","pk").values("id","title","level","slug")),
            resources=[card(r) for r in resources(code)[:250]],
            bank=[dict(id=i.live_id,title=i.live.content["title"],level=i.live.content.get("level",""),edition_label=f"Edition {i.live.number}") for i in questions[:250]],
            attachments=list(safe_files().order_by("title","pk").values("id","title")[:250])))


class Edition(EnglishView):
    permission_classes=[IsAuthenticated]
    def get(self,request,pk,number,code="en"):
        item=get_object_or_404(staff_rows(request.user,code),pk=pk)
        release=get_object_or_404(item.releases,number=number)
        p=rights(request.user,release.content["pathway"],code)
        if not (p["review"] or p["publish"] or p["author"] and item.author_id==request.user.pk):raise Http404
        return Response(dict(number=release.number,content=release.content,created_at=release.created_at))


class Filters(StrictInput):
    level=s.ChoiceField(choices=LEVELS,required=False)
    pathway=s.ChoiceField(choices=PATHS,required=False)
    skill=s.ChoiceField(choices=SKILLS,required=False)
    topic=optional(160)
    kind=s.ChoiceField(choices=("resource","curriculum"),required=False)
    page=s.IntegerField(min_value=1,required=False)


class Taxonomy(EnglishView):
    permission_classes=[IsAuthenticated]
    def get(self,request):
        return Response(dict(levels=LEVELS,skills=SKILLS,pathways=PATHS))


def public_card(i):
    d=i.live.content
    return dict(id=i.pk,kind=i.kind,title=d["title"],objective=d.get("objective",""),level=d["level"],
                skills=d["skills"],pathway=d["pathway"],demo=i.local_qa)


def discovery(code='en'):
    return available(code).exclude(kind="question").filter(Q(kind="curriculum")|Q(live__practice__in=resources(code)))


class Library(EnglishView):
    permission_classes=[IsAuthenticated]
    def get(self,request,pk=None,code="en"):
        public_learning(code)
        rows=discovery(code)
        if not pk:
            filters = Filters(data=request.query_params.dict())
            if code != "en":
                filters.fields["level"].choices = levels(code)
                filters.fields["pathway"].choices = SUBJECTS
            filters.is_valid(raise_exception=True)
            f=filters.validated_data
            for k in ("level","pathway"):
                if k in f:rows=rows.filter(**{"live__content__"+k:f[k]})
            if f.get("skill"):rows=rows.filter(live__content__skills__contains=[f["skill"]])
            if f.get("topic"):rows=rows.filter(live__content__topic__icontains=f["topic"])
            if f.get("kind"):rows=rows.filter(kind=f["kind"])
            return page(request,rows.order_by("live__content__title","pk"),public_card)
        i=get_object_or_404(rows,pk=pk);r=i.live;d=r.content
        result={**public_card(i),**{k:d[k] for k in ("description","audience","entry_level","prerequisite","completion","topic",
            "rules","examples","mistakes","corrected","part_of_speech","usage","related_words","source","licence","preparation") if d.get(k)}}
        refs={key for m in d.get("modules",[]) for key in m.get("resources",[])}|set(d.get("related",[]))
        if r.practice_id:refs.add(str(r.practice_id))
        members={str(x.pk):card(x) for x in resources(code).filter(pk__in=refs)}
        if request.user.role=="instructor":
            # Only link the currently discoverable edition; never substitute a newer edition for a pinned one.
            for item_id,practice in rows.filter(kind="resource",live__practice_id__in=members).values_list("pk","live__practice_id"):
                members[str(practice)]["library_item"]=item_id
        learner=request.user.role=="student"
        actions={}
        if learner:
            # One checkpoint per visible practice edition, owned by the viewer.
            checkpoints=owned_attempts(request.user,code).filter(resource_id__in=members).order_by(
                "resource_id","-updated_at","-pk").distinct("resource_id")
            actions={str(rid):dict(attempt=pk,state="review" if submitted else "resume")
                     for rid,pk,submitted in checkpoints.values_list("resource_id","pk","submitted_at")}
            for rid in members:
                if rid in actions:members[rid]["checkpoint"]=actions[rid]
        result["related"]=[members[k] for k in d.get("related",[]) if k in members]
        if i.kind=="curriculum":
            result["edition"]=r.pk
            if d.get("professional_courses"):
                result["professional_courses"]=list(course_options().filter(pk__in=d["professional_courses"])
                    .order_by("title","pk").values("title","slug"))
            if learner and code=="en":
                result["following"]=StudySequence.objects.filter(learner=request.user,local_qa=demo(),
                    weekly_targets__curriculum_edition=str(r.pk)).exists()
            finished=completed_curriculum_resources(request.user,refs) if learner else set()
            result["modules"]=[dict(title=m["title"],objective=m["objective"],resources=[
                {**members[k],"completed":k in finished} for k in m["resources"] if k in members],
                unavailable=sum(k not in members for k in m["resources"])) for m in d["modules"]]
            for source,module in zip(d["modules"],result["modules"],strict=True):
                module["progress"]=("activities_finished" if source["resources"] and finished.issuperset(source["resources"])
                    else "unavailable" if module["unavailable"] else "available")
            result["next_module"]=next((n for n,m in enumerate(result["modules"])
                                        if m["progress"]=="available"),None)
        else:
            result["practice"]=r.practice_id
            if str(r.practice_id) in actions:result["checkpoint"]=actions[str(r.practice_id)]
            result["instructions"]=r.practice.definition["instructions"]
            result["content"]=public_content(r.practice.definition["content"],False)
            if d.get("attachment") and safe_files().filter(pk=d["attachment"]).exists():result["attachment"]=d["attachment"]
        return Response(result)


class TeachingSource(EnglishView):
    permission_classes=[IsAuthenticated]
    def get(self,request,pk):
        from common.english import require_role
        require_role(request.user,"instructor")
        from .models import InstructorProfile
        if not InstructorProfile.objects.filter(user=request.user,verification_status="verified").exists():raise PermissionDenied()
        i=get_object_or_404(discovery(),pk=pk,kind="resource")
        return Response(dict(definition=i.live.practice.definition,guidance=i.live.content.get("guidance","")))


class Attachment(EnglishView):
    permission_classes=[IsAuthenticated]
    def get(self,request,pk,code="en"):
        public_learning(code)
        item=get_object_or_404(discovery(code),pk=pk,kind="resource")
        attachment=get_object_or_404(safe_files(),pk=item.live.content.get("attachment"))
        return Response(dict(download_url=ResourceLibraryService.download(attachment,request.user)))
