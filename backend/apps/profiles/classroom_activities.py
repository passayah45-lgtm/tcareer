"""Private, booking-scoped practice. No grades are written to LMS or assessment records."""
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers as s
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from common.english import StrictInput, conflict, validated
from common.recipient_errors import RecipientErrorRenderer
from common.renderers import StandardRenderer
from .activity_content import Definition, evaluate, public_content, start_fields
from .classroom import timing
from .classroom_chat import ArchivedChat, LessonChat
from .classroom_models import Classroom, ClassroomActivity, ClassroomAttachment
from .lesson_files import describe
from .lesson_management import scope


class Create(StrictInput):
    client_id = s.UUIDField()
    definition = Definition()


class Target(StrictInput):
    id = s.UUIDField()
    revision = s.IntegerField(min_value=1, max_value=2147483647)


class Edit(Target):
    definition = Definition()


class Feedback(Target):
    text = s.CharField(max_length=2400)


@extend_schema_field({"oneOf": [
    {"type": "string", "maxLength": 2000},
    {"type": "array", "minItems": 1, "maxItems": 6, "items": {"type": "string", "maxLength": 350}},
]})
class ActivityAnswer(s.Field):
    def to_internal_value(self, value):
        if isinstance(value, list):
            return s.ListField(child=s.CharField(max_length=350, trim_whitespace=False),
                               min_length=1, max_length=6).run_validation(value)
        return s.CharField(max_length=2000, trim_whitespace=False).run_validation(value)


class Submit(Target):
    answers = s.ListField(child=ActivityAnswer(), max_length=20,default=list)
    attachment = s.UUIDField(allow_null=True,default=None)


def changed():
    conflict("lesson_changed","This activity has changed. Review the latest version and try again.")


def serialize(a, teacher, ended=False):
    definition = a.definition
    reveal = teacher or a.released
    state = "completed" if ended and a.state=="active" else a.state
    value = {"id":a.pk, "revision":a.revision, "page":a.page, "state":state,
             **{k:definition[k] for k in ("title","kind","instructions")},
             "content":public_content(definition["content"], reveal),
             "released":a.released,"reviewed":bool(a.shared_feedback),"response":None}
    if teacher:
        value["reveal"]=definition["reveal"]
    if a.answers is not None:
        value["response"]={"answers":a.answers,"media":describe(a.attachment) if a.attachment_id else None}
        if reveal and definition["content"].get("questions"):
            value["grade"]=a.grade
    if teacher or a.shared_feedback:
        value["feedback"]=a.feedback if teacher else a.shared_feedback
    return value


def snapshot(room, teacher, *, archive=False, ended=False):
    rows=room.activities.select_related("attachment").order_by("position","pk")
    if archive:
        rows=rows.filter(state__in=["completed","active"] if ended else ["completed"])
    elif not teacher:
        rows=rows.exclude(state="draft")
    media=[]
    if not archive and not teacher and rows.filter(state="active",definition__kind="speaking").exists():
        media=[describe(m) for m in ClassroomAttachment.objects.filter(room=room,sender_id=room.booking.learner_id,
               message__isnull=False).filter(Q(mime__startswith="audio/")|Q(mime__startswith="video/")).order_by("-created_at")[:100]]
    return {"version":room.activity_version,"room":room.pk,"activities":[serialize(a,teacher,ended) for a in rows],"media":media}


class ArchivedActivities(ArchivedChat):
    def get(self,request,pk,room_id):
        b=get_object_or_404(scope(request.user).filter(status__in=("confirmed","completed","cancelled")),pk=pk)
        room=get_object_or_404(Classroom,pk=room_id,booking=b)
        now=timezone.now()
        ended=room.closed or b.status!="confirmed" or now>=timing(b,now,now)["access_end"]
        return Response(snapshot(room,request.user.pk!=b.learner_id,archive=True,ended=ended))


class EditorIssues(dict):
    """Only populated with server-authored messages, never raw serializer exceptions."""


class ActivityRenderer(RecipientErrorRenderer):
    def render(self, data, accepted_media_type=None, renderer_context=None):
        if isinstance(data, EditorIssues):
            return StandardRenderer.render(self, data, accepted_media_type, renderer_context)
        return super().render(data, accepted_media_type, renderer_context)


def editor_error(fields):
    return Response(EditorIssues(detail="Review the marked activity fields.", fields=fields), status=400)


def draft_errors(errors):
    out = {}
    names = {"title":"title", "instructions":"instructions", "passage_title":"passageTitle", "passage":"passage",
             "vocabulary":"vocabulary", "topic":"topic", "expressions":"expressions", "criteria":"criteria",
             "duration_minutes":"duration", "reveal":"reveal"}
    for k, field in names.items():
        if k in errors:
            out[field] = ("Enter a duration from 1 to 30 minutes." if k=="duration_minutes" else
                          f"Check the {k.replace('_', ' ')} and its length.")
    for group in ("cards", "questions"):
        items = errors.get(group, [])
        # DRF 3.18 returns only failing rows, indexed by original position.
        rows = items.items() if isinstance(items, dict) else enumerate(items if isinstance(items, list) else [])
        for index, item in rows:
            if not isinstance(item, dict) or not str(index).isdecimal():
                continue
            i = int(index)
            for k in item:
                if group=="cards" and k in ("word","definition","example","pronunciation"):
                    out[f"card-{i}-{k}"] = f"Card {i+1}: check the {k} and its length."
                elif k=="expected":
                    out[f"expected-{i}"] = f"Question {i+1}: use at most eight answers, each at most 700 characters."
                elif k=="choices":
                    for j in item[k] if isinstance(item[k], dict) else [0]:
                        if str(j).isdigit() and int(j)<6:
                            out[f"choice-{i}-{j}"] = f"Question {i+1}: enter up to six choices of at most 350 characters."
                elif k in ("prompt","explanation","kind"):
                    out[f"{'type' if k=='kind' else k}-{i}"] = f"Question {i+1}: check the {k}."
    return out or {"activity":"Check the activity format and length. Split a long activity into smaller ones."}


class Activities(LessonChat):
    renderer_classes = [ActivityRenderer]
    def get(self,request,pk,lease_id):
        b,room=self.authority(request,pk,lease_id)
        return Response(snapshot(room,request.user.pk!=b.learner_id))

    @transaction.atomic
    def post(self,request,pk,lease_id):
        b,room=self.authority(request,pk,lease_id,lock=True)
        teacher=request.user.pk!=b.learner_id
        if not isinstance(request.data,dict):
            raise ValidationError("Choose an activity action.")
        payload=dict(request.data)
        op=payload.pop("action",None)
        if op not in ("create","edit","up","down","start","end","feedback","share_feedback","release","submit"):
            raise ValidationError("Choose an activity action.")
        if teacher==(op=="submit"):
            raise PermissionDenied()
        schema={"create":Create,"edit":Edit,"submit":Submit,"feedback":Feedback}.get(op,Target)
        if op in ("edit","create"):
            serializer=schema(data=payload,context={"draft":True})
            if not serializer.is_valid() and "definition" in serializer.errors:
                return editor_error(draft_errors(serializer.errors["definition"]))
            serializer.is_valid(raise_exception=True)
            data=serializer.validated_data
        else:
            data=validated(schema,payload)
        rows=room.activities
        if op=="create":
            old=rows.filter(client_id=data["client_id"]).first()
            if old:
                if old.definition!=data["definition"]:changed()
                return Response({**snapshot(room,teacher),"saved_id":old.pk})
            if rows.count()>=getattr(settings,"CLASSROOM_ACTIVITY_LIMIT",30):
                raise ValidationError("This lesson has reached its activity limit.")
            a=rows.create(**data,page=room.active_page,position=rows.count()+1)
        else:
            a=get_object_or_404(rows if teacher else rows.exclude(state="draft"),pk=data["id"])
            if op=="submit" and a.answers is not None:
                if a.answers!=data["answers"] or a.attachment_id!=data["attachment"]:changed()
                return Response(snapshot(room,teacher))
            if op=="edit" and a.state=="draft" and a.definition==data["definition"] and a.revision==data["revision"]+1:
                return Response({**snapshot(room,teacher),"saved_id":a.pk})
            if a.revision!=data["revision"]:changed()
            if op in ("edit","up","down","start"):
                if a.state!="draft":changed()
                if op=="edit":a.definition=data["definition"]
                elif op=="start":
                    issues=start_fields(a.definition)
                    if issues:
                        return editor_error(issues)
                    validated(Definition,a.definition)
                    if rows.filter(state="active").exists():
                        return editor_error({"activity":"End the current activity before starting another."})
                    a.state="active"
                else:
                    direction=1 if op=="down" else -1
                    neighbor=rows.filter(position=a.position+direction).first()
                    if not neighbor:changed()
                    neighbor.position,a.position=a.position,neighbor.position
                    neighbor.revision+=1
                    neighbor.save(update_fields=["position","revision"])
            elif op=="submit":
                if a.state!="active":changed()
                if a.definition["kind"]=="speaking":
                    if not data["attachment"]:raise ValidationError("Choose a sent voice or video message.")
                    a.attachment=get_object_or_404(ClassroomAttachment.objects.filter(
                        Q(mime__startswith="audio/")|Q(mime__startswith="video/")),room=room,
                        sender=request.user,message__isnull=False,pk=data["attachment"])
                elif data["attachment"]:raise ValidationError("Choose a speaking activity to submit media.")
                a.grade=evaluate(a.definition["content"],data["answers"])
                a.answers=data["answers"]
            elif op=="end":
                if a.state!="active":changed()
                a.state="completed"
                a.released=a.definition["reveal"]=="on_end"
            elif op=="release":
                if a.state!="completed":changed()
                a.released=True
            elif op=="feedback":
                if a.answers is None:changed()
                a.feedback=data["text"]
            elif op=="share_feedback":
                if not a.feedback or a.answers is None:changed()
                a.shared_feedback=a.feedback
            a.revision+=1
            a.save()
        room.activity_version+=1
        room.save(update_fields=["activity_version"])
        result=snapshot(room,teacher)
        if op in ("create","edit"):
            result["saved_id"]=a.pk
        return Response(result, status=201 if op=="create" else 200)
