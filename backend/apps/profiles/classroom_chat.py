"""Participant-only lesson chat. Writes share the booking lifecycle lock."""
from datetime import timedelta
from django.conf import settings
from django.db import transaction
from django.db.models import F, Max
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied, Throttled, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from common.english import EnglishView, StrictInput, conflict, validated
from .classroom import allowed
from .classroom_models import Classroom, ClassroomLease, ClassroomAttachment
from .lesson_management import scope
from .lesson_notice import display_name


class MessageInput(StrictInput):
    client_id = serializers.UUIDField()
    body = serializers.CharField(max_length=2000,allow_blank=True,default="")
    attachments = serializers.ListField(child=serializers.UUIDField(),required=False,max_length=5)

    def validate_attachments(self,value):
        if len(value)>getattr(settings,"CLASSROOM_MESSAGE_FILES",5):
            raise serializers.ValidationError("Choose fewer files for this message.")
        return value


class AckInput(StrictInput):
    through = serializers.IntegerField(min_value=1, max_value=2147483647)
    viewed = serializers.BooleanField()


def history(request, booking, room):
    raw = request.query_params.get("after", "0")
    if not raw.isascii() or not raw.isdecimal() or len(raw)>10:
        raise ValidationError("Choose a valid message page.")
    from .lesson_files import describe
    rows = list(room.chat_messages.filter(sequence__gt=int(raw)).prefetch_related("attachments").order_by("sequence")[:51])
    names = (display_name(booking.teacher_name), display_name(booking.learner.full_name))
    messages = []
    for m in rows[:50]:
        learner = m.sender_id == booking.learner_id
        messages.append({"id":m.pk,"sequence":m.sequence,"mine":m.sender_id==request.user.pk,
                         "role":"Learner" if learner else "Teacher","name":names[learner] or None,
                         "body":m.body,"at":m.created_at,"received":m.received,"seen":m.seen})
        files=[describe(a) for a in m.attachments.all()]
        if files: messages[-1].update(attachments=files,room=room.pk)
    receipts = room.chat_messages.filter(sender=request.user,received=True).aggregate(n=Max("sequence"))["n"] or 0
    zone = booking.display_zone or (booking.learner_timezone if request.user.pk==booking.learner_id else booking.teacher_timezone)
    return Response({"messages":messages,"more":len(rows)>50,"received_through":receipts,"timezone":zone})


class ArchivedChat(EnglishView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk, room_id):
        b = get_object_or_404(scope(request.user).filter(status__in=("confirmed","cancelled","completed")),pk=pk)
        return history(request,b,get_object_or_404(Classroom,pk=room_id,booking=b))


class LessonChat(EnglishView):
    permission_classes = [IsAuthenticated]

    def authority(self, request, pk, lease_id, lock=False):
        bookings = scope(request.user)
        b = get_object_or_404(bookings.select_for_update(of=("self",)) if lock else bookings,pk=pk)
        lease = get_object_or_404(ClassroomLease.objects.select_related("room__booking__instructor__user",
            "room__booking__learner","room__booking__offer"),pk=lease_id,room__booking=b,user=request.user)
        if not request.auth or request.auth.get("sid")!=lease.family or not allowed(lease):
            raise PermissionDenied()
        return b,lease.room

    def get(self, request, pk, lease_id):
        return history(request,*self.authority(request,pk,lease_id))

    @transaction.atomic
    def post(self, request, pk, lease_id):
        b,room = self.authority(request,pk,lease_id,lock=True)
        rows = room.chat_messages
        if isinstance(request.data,dict) and "through" in request.data:
            data = validated(AckInput,request.data)
            incoming = rows.exclude(sender=request.user)
            get_object_or_404(incoming,sequence=data["through"])
            incoming = incoming.filter(sequence__lte=data["through"])
            changed = (incoming.filter(seen=False).update(received=True,seen=True) if data["viewed"]
                       else incoming.filter(received=False).update(received=True))
            if changed: Classroom.objects.filter(pk=room.pk).update(chat_version=F("chat_version")+1)
            return HttpResponse(status=204)
        data = validated(MessageInput,request.data)
        ids=data.pop("attachments",[])
        if len(set(ids))!=len(ids) or (not ids and not data["body"]):
            raise ValidationError("Write a message or choose a file.")
        old = rows.filter(sender=request.user,client_id=data["client_id"]).first()
        if old:
            if old.body!=data["body"] or set(old.attachments.values_list("pk",flat=True))!=set(ids):
                conflict("lesson_changed","Please send the edited message as a new message.")
            return Response({"sequence":old.sequence})
        if rows.filter(sender=request.user,created_at__gte=timezone.now()-timedelta(minutes=1)).count()>=20:
            raise Throttled(60,"Please wait a minute before sending another message.")
        number = (rows.aggregate(n=Max("sequence"))["n"] or 0)+1
        files=ClassroomAttachment.objects.filter(pk__in=ids,room=room,sender=request.user,message=None,
                                                created_at__gte=timezone.now()-timedelta(hours=2))
        if ids and files.count()!=len(ids): raise ValidationError("An upload is no longer available. Choose the file again.")
        message=rows.create(sequence=number,sender=request.user,**data)
        if ids: files.update(message=message)
        Classroom.objects.filter(pk=room.pk).update(chat_version=F("chat_version")+1)
        return Response({"sequence":number},status=201)
