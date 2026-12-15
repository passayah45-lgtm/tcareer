"""Private local pilot. Production settings do not enable messaging."""
from django.conf import settings
from django.db import transaction
from django.db.models import Exists, OuterRef
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle

from apps.notifications.models import Notification, NotificationCategory, NotificationPreference, NotificationType
from common.english import EnglishView, StrictInput, conflict, page, require_role, validated
from .english_offers import published
from .lesson_notice import display_name
from .models import EnglishConversation as Conversation, EnglishMessage as Message


def enabled():
    return getattr(settings, "ENGLISH_CHAT_LOCAL_PILOT", False) and settings.DEPLOY_ENVIRONMENT == "test"


class ChatAvailability(EnglishView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"enabled": enabled()})


class Starts(UserRateThrottle):
    scope, rate = "english_chat_start", "12/min"


class Sends(UserRateThrottle):
    scope, rate = "english_chat_send", "30/min"


class PrivateChat(EnglishView):
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not enabled():
            raise NotFound()
        if not request.user.is_active or request.user.role not in ("student", "instructor"):
            raise PermissionDenied()


def threads(user, lock=False):
    teaching = user.role == "instructor"
    qs = Conversation.objects.filter(blocked=False, learner__is_active=True, learner__role="student",
                                     offer__in=published()).select_related("learner", "offer__instructor")
    qs = qs.filter(offer__instructor__user=user) if teaching else qs.filter(learner=user)
    return qs.select_for_update(of=("self",)) if lock else qs


def name(row, teacher):
    return (display_name(row.offer.display_name) or "English teacher") if teacher else (
        display_name(row.learner.full_name) or "English learner")


class ChatStart(PrivateChat):
    def get_throttles(self):
        return [*super().get_throttles(), Starts()]

    @transaction.atomic
    def post(self, request, pk):
        require_role(request.user, "student")
        offer = get_object_or_404(published(), pk=pk)
        row, new = Conversation.objects.get_or_create(offer=offer, learner=request.user)
        get_object_or_404(threads(request.user), pk=row.pk)
        return Response({"id": row.pk}, status=201 if new else 200)


class ChatInbox(PrivateChat):
    def get(self, request):
        teaching = request.user.role == "instructor"
        unread = Message.objects.filter(conversation=OuterRef("pk"), from_teacher=not teaching,
                                        sequence__gt=OuterRef("teacher_read" if teaching else "learner_read"))
        rows = threads(request.user).annotate(unread=Exists(unread)).order_by("-updated_at", "pk")
        return page(request, rows, lambda row: {"id": row.pk, "name": name(row, not teaching),
                                                "unread": row.unread, "updated": row.updated_at})


class Cursor(StrictInput):
    before = serializers.IntegerField(min_value=1, max_value=2147483647, required=False)


class Send(StrictInput):
    key = serializers.UUIDField()
    body = serializers.CharField(max_length=2000)

    def validate_body(self, value):
        if any(ord(c) < 32 and c not in "\r\n\t" for c in value):
            raise serializers.ValidationError("Use plain text for your message.")
        return value


class Mark(StrictInput):
    through = serializers.IntegerField(min_value=0, max_value=2147483647)


def path(row):
    return f"/language-learning/messages/{row.pk}"


class ChatThread(PrivateChat):
    def get_throttles(self):
        return [*super().get_throttles(), *([Sends()] if self.request.method == "POST" else [])]

    def get(self, request, pk):
        row = get_object_or_404(threads(request.user), pk=pk)
        teaching = request.user.role == "instructor"
        before = validated(Cursor, request.query_params).get("before")
        messages = row.messages.order_by("-sequence")
        if before:
            messages = messages.filter(sequence__lt=before)
        batch = list(messages[:31])
        return Response({
            "name": name(row, not teaching), "before": batch[29].sequence if len(batch) > 30 else None,
            "read": row.teacher_read if teaching else row.learner_read,
            "messages": [{"sequence": m.sequence, "mine": m.from_teacher == teaching,
                          "body": m.body, "at": m.created_at} for m in reversed(batch[:30])],
        })

    @transaction.atomic
    def post(self, request, pk):
        row = get_object_or_404(threads(request.user, True), pk=pk)
        data = validated(Send, request.data)
        teaching = request.user.role == "instructor"
        old = row.messages.filter(from_teacher=teaching, request_key=data["key"]).first()
        if old:
            if old.body != data["body"]:
                conflict("changed_message", "This message has already been sent.")
            return Response({"sequence": old.sequence})
        row.sequence += 1
        row.save(update_fields=["sequence", "updated_at"])
        msg = row.messages.create(sequence=row.sequence, from_teacher=teaching,
                                  request_key=data["key"], body=data["body"])
        recipient = row.learner_id if teaching else row.offer.instructor.user_id
        category = NotificationCategory.COURSE_UPDATES
        if not NotificationPreference.objects.filter(user_id=recipient, category=category, in_app_enabled=False).exists():
            Notification.objects.create(recipient_id=recipient, category=category, notification_type=NotificationType.ENGLISH_MESSAGE,
                                        title=f"{name(row, teaching)} sent you a message."[:200],
                                        body="Open your private conversation to read the message.",
                                        event_key=f"english-chat:{msg.pk}", action_url=path(row),
                                        payload={"sequence": row.sequence})
        return Response({"sequence": msg.sequence}, status=201)


class ChatRead(PrivateChat):
    @transaction.atomic
    def post(self, request, pk):
        row = get_object_or_404(threads(request.user, True), pk=pk)
        through = min(validated(Mark, request.data)["through"], row.sequence)
        field = "teacher_read" if request.user.role == "instructor" else "learner_read"
        if through > getattr(row, field):
            setattr(row, field, through)
            row.save(update_fields=[field])
            Notification.objects.filter(recipient=request.user, notification_type=NotificationType.ENGLISH_MESSAGE,
                                        action_url=path(row), is_read=False, payload__sequence__lte=through).update(
                                            is_read=True, read_at=timezone.now())
        return Response({"read": getattr(row, field)})
