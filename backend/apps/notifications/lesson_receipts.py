"""Render committed trial events for the relevant participants, never from audit notes."""

import hashlib
import logging
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from . import lesson_capture
from .lesson_templates import LESSON_KEYS
from .models import EmailDeliveryService, Notification, NotificationType
from .teacher_receipts import trusted_frontend_origin

logger = logging.getLogger("tcareer.email")


def address_digest(address):
    return hashlib.sha256(address.strip().casefold().encode()).hexdigest()


def interval(instant, minutes, zone):
    start = datetime.fromisoformat(instant).astimezone(UTC)
    end = start + timedelta(minutes=minutes)
    return " to ".join(
        t.astimezone(ZoneInfo(zone)).strftime("%a %d %b %Y, %H:%M %Z (%z)") for t in (start, end)
    )


def dispatch(pk):
    from tasks.email import deliver_lesson_email

    try:
        if lesson_capture.enabled() and getattr(settings, "LESSON_EMAIL_CAPTURE_INLINE", False):
            deliver_lesson_email(str(pk))
        elif lesson_capture.enabled():
            deliver_lesson_email.apply_async(args=[str(pk)], retry=False)
    except Exception as exc:
        logger.warning(
            "lesson_mail_dispatch_deferred",
            extra={"delivery_id": str(pk), "error_type": type(exc).__name__},
        )


def prepare(pk, expiry=False):
    from apps.profiles.booking_models import TrialBooking, TrialProposal

    try:
        with transaction.atomic():
            event = Notification.objects.select_for_update().get(
                pk=pk, notification_type=NotificationType.TRIAL_LESSON_ACTIVITY
            )
            snap = event.payload
            flag = "expiry_done" if expiry else "prepared"
            if snap.get(flag) is not False:
                return
            kind = snap["kind"]
            if expiry:
                proposal = TrialProposal.objects.get(pk=snap["proposal"])
                # A decision that acquired the booking lock before the deadline wins.
                TrialBooking.objects.select_for_update().only("pk").get(pk=proposal.booking_id)
                proposal.refresh_from_db(fields=["status", "expires_at"])
                if proposal.status == "pending" and proposal.expires_at > timezone.now():
                    return
                kind = "expired" if proposal.status in ("pending", "expired") else None
            if kind:
                for uid, details in snap["participants"].items():
                    if kind not in ("confirmed", "expired") and uid != str(event.recipient_id):
                        continue
                    user = get_user_model().objects.filter(pk=uid).first()
                    if (
                        not user
                        or not user.is_active
                        or address_digest(user.email) != details["address"]
                    ):
                        continue
                    zone = details["zone"]
                    delivery = EmailDeliveryService.create_for_notification(
                        event,
                        template_key="english_trial_" + kind,
                        recipient=user,
                        metadata={
                            "original": interval(snap["original"], snap["minutes"], zone),
                            "proposed": interval(snap["proposed"], snap["minutes"], zone)
                            if snap["proposed"]
                            else "",
                            "zone": zone,
                            "minutes": snap["minutes"],
                            "teacher": snap["teacher"],
                            "learner": snap["learner"],
                            "workspace_url": trusted_frontend_origin() + details["path"],
                        },
                    )
                    if delivery.status == "pending":
                        transaction.on_commit(lambda pk=delivery.pk: dispatch(pk))
            snap[flag] = True
            event.save(update_fields=["payload"])
    except Exception as exc:
        logger.warning(
            "lesson_mail_preparation_deferred",
            extra={"notification_id": str(pk), "error_type": type(exc).__name__},
        )


def recover():
    events = Notification.objects.filter(notification_type=NotificationType.TRIAL_LESSON_ACTIVITY)
    for query, expiry in (
        (events.filter(payload__prepared=False), False),
        (
            events.filter(
                payload__expiry_done=False, payload__expiry_due__lte=timezone.now().isoformat()
            ),
            True,
        ),
    ):
        for pk in query.order_by("created_at", "pk").values_list("pk", flat=True)[:50]:
            prepare(pk, expiry)
    if lesson_capture.enabled():
        for key in LESSON_KEYS:
            EmailDeliveryService.bulk_process_pending(template_key=key)
