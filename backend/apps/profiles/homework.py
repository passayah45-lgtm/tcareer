"""Participant-scoped asynchronous work. No classroom leases or LMS grades."""
import hashlib
import json
from uuid import uuid4
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers as s
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from common.english import EnglishView, StrictInput, conflict, validated
from .activity_content import Definition, evaluate, public_content, start_fields
from .classroom_models import ClassroomActivity, ClassroomAttachment
from .lesson_files import describe
from .lesson_reports import notice, participant_booking, private, writable
from .postlesson_models import LessonHomework, HomeworkEvent

KINDS={"grammar":"grammar","vocabulary":"flashcards","quiz":"quiz","reading":"reading","writing":"grammar","speaking":"speaking","general":"grammar"}
WRITING=("assigned","in_progress","revision_requested")
SUBMITS=("submit","resubmit")
RELEASE=("release","revision")
MESSAGES={"assign":"New lesson homework","submit":"Homework submitted","resubmit":"Revised homework submitted",
          "release":"Homework feedback available","revision":"Homework revision requested"}


class Command(StrictInput):
    request_id=s.UUIDField()
    previous=s.UUIDField(allow_null=True)
    action=s.ChoiceField(choices=["draft","assign","save_work","submit","review","release","revision"])
    payload=s.DictField()


class Instructions(StrictInput):
    category=s.ChoiceField(choices=KINDS)
    definition=s.DictField()
    guidance=s.CharField(max_length=1500,allow_blank=True,default="")
    submission_format=s.ChoiceField(choices=["responses","written","file","voice","video"],default="responses")
    due=s.DateTimeField(allow_null=True,default=None)
    resources=s.ListField(child=s.UUIDField(),max_length=8,default=list)


class Work(StrictInput):
    answers=s.ListField(child=s.JSONField(),max_length=20,default=list)
    written=s.CharField(max_length=12000,allow_blank=True,default="")
    files=s.ListField(child=s.UUIDField(),max_length=5,default=list)

    def validate_answers(self, values):
        for answer in values:
            if isinstance(answer,str) and len(answer)<=2000:continue
            if isinstance(answer,list) and len(answer)<=6 and all(isinstance(v,str) and len(v)<=350 for v in answer):continue
            raise s.ValidationError("Check the answer format.")
        return values


class Review(StrictInput):
    feedback=s.CharField(max_length=2500,allow_blank=True,default="")
    assessment=s.ChoiceField(choices=["","Strength demonstrated","Developing","Needs more practice","Not assessed"],default="")


def hw(b,aid,teacher):
    rows=LessonHomework.objects.filter(booking=b)
    return get_object_or_404(rows if teacher else rows.exclude(state="draft"),pk=aid)


def summary(a):
    return dict(id=a.pk,title=a.definition["title"],category=a.category,state=a.state,due=a.due,
                overdue=bool(a.due and a.due<timezone.now() and a.state in WRITING))


def details(b,a,teacher):
    events=list(a.events.filter(action__in=SUBMITS+RELEASE).order_by("sequence"))
    reviewed={e.submission_id for e in events if e.action=="release"}
    definition=dict(a.definition)
    definition["content"]=public_content(definition["content"],teacher or a.state=="reviewed")
    files={str(f.pk):describe(f) for f in a.files.all() if f.submitted or not teacher}
    history=[]
    for e in events:
        fields=dict(e.content)
        if e.action in SUBMITS:
            fields["released"]=e.pk in reviewed
            if not teacher and e.pk not in reviewed:fields.pop("grade",None)
            fields["files"]=[files[k] for k in fields.get("files",[]) if k in files]
        history.append(dict(id=e.pk,action=e.action,at=e.created_at,submission=e.submission_id,**fields))
    resources=[{**describe(f),"room":f.room_id} for f in ClassroomAttachment.objects.filter(pk__in=a.resources,room__booking=b,message__isnull=False)]
    out=dict(**summary(a),definition=definition,token=a.token,guidance=a.guidance,submission_format=a.submission_format,
             resources=resources,history=history,editable=writable(b),zone=b.display_zone or (b.teacher_timezone if teacher else b.learner_timezone))
    if teacher:out["review_draft"]=a.review_draft
    else:out["work"]={**a.learner_draft,"files":[files[k] for k in a.learner_draft.get("files",[]) if k in files]}
    return out


class HomeworkList(EnglishView):
    permission_classes=[IsAuthenticated]

    def get(self,request,pk):
        b=participant_booking(request.user,pk);teacher=b.instructor.user_id==request.user.pk
        rows=LessonHomework.objects.filter(booking=b).order_by("created_at","pk")
        out={"assignments":[summary(a) for a in (rows if teacher else rows.exclude(state="draft"))],"can_assign":teacher and writable(b)}
        if teacher and request.query_params.get("author")=="1":
            out["activities"]=[{"id":r.pk,"definition":r.definition} for r in ClassroomActivity.objects.filter(room__booking=b,state="completed").order_by("position")[:100]]
            out["resources"]=[describe(f) for f in ClassroomAttachment.objects.filter(room__booking=b,message__isnull=False).order_by("created_at")[:100]]
        return private(out)


class HomeworkDetail(EnglishView):
    permission_classes=[IsAuthenticated]

    def get(self,request,pk,aid):
        b=participant_booking(request.user,pk);teacher=b.instructor.user_id==request.user.pk
        return private(details(b,hw(b,aid,teacher),teacher))

    @transaction.atomic
    def post(self,request,pk,aid):
        b=participant_booking(request.user,pk,lock=True);teacher=b.instructor.user_id==request.user.pk
        d=validated(Command,request.data);op=d["action"];payload=d["payload"]
        if teacher==(op in ("save_work","submit")): raise PermissionDenied()
        digest=hashlib.sha256(json.dumps(request.data,sort_keys=True,separators=(",",":")).encode()).hexdigest()
        a=LessonHomework.objects.filter(pk=aid).first()
        if a and (a.booking_id!=b.pk or (not teacher and a.state=="draft")):raise NotFound()
        if not a and (not teacher or op not in ("draft","assign")):raise NotFound()
        if a:
            replay=a.events.filter(request_id=d["request_id"]).first()
            if replay:
                if replay.actor_id!=request.user.pk or replay.digest!=digest: conflict("homework_changed","Reload the assignment.")
                return private(details(b,a,teacher))
        if not writable(b) or (a.token if a else None)!=d["previous"]:conflict("homework_changed","Reload the assignment before changing it.")
        if not a and b.homework.count()>=100:raise s.ValidationError("The lesson assignment limit has been reached.")
        event_data={};submission=None
        if op in ("draft","assign"):
            if a and a.state!="draft":conflict("homework_assigned","An assigned task cannot be rewritten.")
            ins=validated(Instructions,payload)
            serializer=Definition(data=ins["definition"],context={"draft":op=="draft"})
            serializer.is_valid(raise_exception=True);definition=serializer.validated_data
            if definition["kind"]!=KINDS[ins["category"]]:raise s.ValidationError("Choose an appropriate activity format.")
            if op=="assign":
                issues=start_fields(definition)
                if issues:raise s.ValidationError(issues)
            ids=set(ins["resources"])
            if ClassroomAttachment.objects.filter(pk__in=ids,room__booking=b,message__isnull=False).count()!=len(ids):
                raise s.ValidationError("Choose resources shared in this lesson.")
            a=a or LessonHomework(id=aid,booking=b)
            a.definition=definition;a.category=ins["category"];a.guidance=ins["guidance"];a.submission_format=ins["submission_format"]
            a.due=ins["due"];a.resources=list(map(str,ins["resources"]));a.state="assigned" if op=="assign" else "draft"
        elif op in ("save_work","submit"):
            if a.state not in WRITING:conflict("homework_submitted","This work is no longer open for editing.")
            work=validated(Work,payload);ids=work["files"]
            assets=a.files.filter(pk__in=ids,owner=request.user)
            if assets.count()!=len(ids):raise s.ValidationError("Choose your own assignment files.")
            work["files"]=list(map(str,ids))
            if op=="submit":
                if a.submission_format in ("file","video","voice") or a.category=="speaking":
                    required={"voice":"audio/","video":"video/"}.get(a.submission_format)
                    mimes=list(assets.values_list("mime",flat=True))
                    if not mimes or (required and not any(m.startswith(required) for m in mimes)) or (a.category=="speaking" and not any(m.startswith(("audio/","video/")) for m in mimes)):
                        raise s.ValidationError("Attach the requested submission before sending your homework.")
                if a.submission_format=="written" and not work["written"].strip() and not any(work["answers"]):
                    raise s.ValidationError("Add a written response before submitting.")
                grade=evaluate(a.definition["content"],work["answers"])
                event_data={**work,"grade":grade}
                if a.events.filter(action="submit").exists():op="resubmit"
                a.state="submitted";a.learner_draft={};assets.update(submitted=True)
            else:
                a.learner_draft=work
                if a.state=="assigned":a.state="in_progress"
        else:
            permitted=a.state in ("submitted","under_review") or (op=="revision" and a.state=="reviewed")
            if not permitted:conflict("homework_changed","Choose a submitted assignment to review.")
            review=validated(Review,payload)
            submission=a.events.filter(action__in=SUBMITS).order_by("-sequence").first()
            if not submission:conflict("homework_changed","No submission is available.")
            if op in RELEASE and not review["feedback"]:raise s.ValidationError("Add feedback or revision instructions.")
            if op=="review":a.review_draft=review;a.state="under_review"
            else:
                event_data=review;a.review_draft={};a.state="reviewed" if op=="release" else "revision_requested"
                if op=="revision":a.learner_draft={k:v for k,v in submission.content.items() if k!="grade"}
        a.token=uuid4();a.save()
        HomeworkEvent.objects.create(sequence=a.events.count()+1,assignment=a,actor=request.user,action=op,digest=digest,request_id=d["request_id"],submission=submission,content=event_data)
        if op in MESSAGES:notice(b,b.learner if teacher else b.instructor.user,MESSAGES[op],"homework-"+str(a.pk),a.token)
        return private(details(b,a,teacher))
