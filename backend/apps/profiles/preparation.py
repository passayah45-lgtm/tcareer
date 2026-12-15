from uuid import uuid4

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.audit.models import AuditLog
from common.english import EnglishView, StrictInput, conflict, require_role, validated
from .classroom_models import PreparationNote
from .lesson_management import scope


class NoteInput(StrictInput):
    body = serializers.CharField(max_length=4000, allow_blank=True, trim_whitespace=False)
    token = serializers.UUIDField(allow_null=True)


class LessonPreparation(EnglishView):
    permission_classes = [IsAuthenticated]

    def booking(self, request, pk, lock=False):
        require_role(request.user, "instructor")
        rows = scope(request.user)
        return get_object_or_404(rows.select_for_update(of=("self",)) if lock else rows, pk=pk)

    def get(self, request, pk):
        b = self.booking(request, pk)
        row = PreparationNote.objects.filter(booking=b).values("body", "token").first()
        return Response(row or {"body": "", "token": None})

    @transaction.atomic
    def put(self, request, pk):
        b = self.booking(request, pk, lock=True)
        d = validated(NoteInput, request.data)
        if b.status != "confirmed":
            conflict("lesson_preparation_closed", "This lesson is no longer open for preparation.")
        note = PreparationNote.objects.filter(booking=b).first()
        if (note.token if note else None) != d["token"]:
            conflict("lesson_note_changed", "Your notes have changed. Reload before saving.")
        note = note or PreparationNote(booking=b)
        note.body, note.token = d["body"], uuid4()
        note.save()
        AuditLog.objects.create(actor=request.user, action="lesson_preparation_saved",
                                target_type="TrialBooking", target_id=str(b.pk), metadata={})
        return Response({"body": note.body, "token": note.token})
