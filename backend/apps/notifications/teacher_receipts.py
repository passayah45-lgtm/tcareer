"""Record one durable receipt per submitted English teaching offer revision."""
import logging
from urllib.parse import urlsplit

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import transaction

from .models import EmailDeliveryService, Notification, NotificationCategory, NotificationType, TEACHER_DECISIONS

logger = logging.getLogger("tcareer.email")
WORKSPACE = "/instructor/language-teaching"
REJECTION_REASONS = {
    "experience": "Your qualifications and experience section does not yet explain your English teaching background.",
    "teaching_focus": "Your profile does not yet explain how your lessons support the English levels or specializations you selected.",
    "biography": "Your biography does not yet describe what a learner can expect from your English lessons.",
}


def preview_body(delivery):
    # Match the destination saved with the message, not today's environment.
    url = delivery.metadata.get("workspace_url")
    if not url:
        return delivery.body
    paragraphs = []
    for paragraph in delivery.body.split("\n\n"):
        lines = [line for line in paragraph.splitlines()
                 if line not in (url, f"Sign in to check your application: {url}")]
        if lines:
            paragraphs.append("\n".join(lines))
    return "\n\n".join(paragraphs)


def trusted_frontend_origin():
    base = settings.FRONTEND_URL
    origin = urlsplit(base)
    local = origin.hostname in {"localhost", "127.0.0.1", "::1"}
    allow_local = settings.DEBUG or settings.DEPLOY_ENVIRONMENT == "test"
    if (not origin.hostname or origin.username is not None or origin.password is not None
            or origin.query or origin.fragment or origin.path not in ("", "/")
            or "\\" in base or any(c.isspace() for c in base)
            or (local and not allow_local)
            or origin.scheme not in ({"http", "https"} if local else {"https"})):
        raise ImproperlyConfigured("Set a trusted HTTPS frontend origin for teaching receipts.")
    return f"{origin.scheme}://{origin.netloc}"


def workspace_email_url():
    return trusted_frontend_origin()+WORKSPACE


def _dispatch(delivery_id, request_id):
    from tasks.email import deliver_teacher_receipt

    try:
        if getattr(settings, "TEACHER_RECEIPT_LOCAL_CAPTURE", False):
            deliver_teacher_receipt(delivery_id)
        else:
            deliver_teacher_receipt.apply_async(args=[delivery_id], retry=False)
    except Exception as exc:
        # The committed delivery remains recoverable by the periodic processor.
        logger.warning("teacher_receipt_dispatch_deferred",
                       extra={"delivery_id": delivery_id, "request_id": request_id, "error_type": type(exc).__name__})


@transaction.atomic
def record_submission(offer, teacher, *, request_id=""):
    event, created = Notification.objects.get_or_create(
        event_key=f"english-submission:{offer.pk}:{offer.revision}",
        defaults=dict(recipient=teacher, notification_type=NotificationType.TEACHER_APPLICATION_RECEIVED,
                      category=NotificationCategory.APPLICATIONS, title="Teaching application received",
                      body="Our team will review your English teaching application.", action_url=WORKSPACE),
    )
    if not created:
        return
    delivery = EmailDeliveryService.create_for_notification(event, template_key=event.notification_type,
        metadata={"teacher_first_name": teacher.get_short_name() if teacher.get_full_name() else "there",
                  "workspace_url": workspace_email_url(),
                  "request_id": request_id})
    if delivery.status == "pending":
        transaction.on_commit(lambda: _dispatch(str(delivery.pk), request_id))


def record_decision(offer, *, reason=None, request_id=""):
    teacher = offer.instructor.user
    if offer.state == "approved":
        kind = NotificationType.TEACHER_APPLICATION_APPROVED
        body = ("Your English teaching application has been approved. Your profile is ready to publish, "
                "but it is not public yet. Open your Teacher Workspace and select Publish approved offer.")
    elif offer.state == "rejected":
        kind = NotificationType.TEACHER_APPLICATION_REJECTED
        body = ("Your English teaching application was not approved. " + REJECTION_REASONS[reason]
                + " Update this section in your Teacher Workspace and submit your application again.")
    elif offer.state == "updates":
        kind = NotificationType.TEACHER_APPLICATION_UPDATES
        body = "Your application needs a few updates before our team can complete the review."
    else:
        raise ValueError("Expected a teaching application review decision")
    event, created = Notification.objects.get_or_create(
        event_key=f"english-decision:{offer.pk}:{offer.revision}",
        defaults=dict(recipient=teacher, notification_type=kind, category=NotificationCategory.APPLICATIONS,
                      title=kind.label, body=body, action_url=WORKSPACE,
                      payload={"teacher_first_name": teacher.get_short_name() if teacher.get_full_name() else "there",
                               "request_id": request_id}),
    )
    if created:
        transaction.on_commit(lambda: prepare_decision_delivery(event.pk))


def prepare_decision_delivery(event_id):
    # The committed notification is the outbox. Replaying it must not create a second delivery.
    try:
        with transaction.atomic():
            event = Notification.objects.select_for_update().get(pk=event_id, notification_type__in=TEACHER_DECISIONS)
            if event.email_deliveries.exists():
                return
            delivery = EmailDeliveryService.create_for_notification(
                event, template_key=event.notification_type, metadata={"workspace_url": workspace_email_url()})
            if delivery.status == "pending":
                transaction.on_commit(lambda: _dispatch(str(delivery.pk), event.payload.get("request_id", "")))
    except Exception as exc:
        logger.warning("teacher_decision_preparation_deferred",
                       extra={"notification_id": str(event_id), "error_type": type(exc).__name__})
