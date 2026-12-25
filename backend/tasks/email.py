import logging
import urllib.request
from celery import shared_task
from .celery import app
from django.conf import settings
from services.email import send_html_email, get_base_context
from common.storage import object_storage_paused

logger = logging.getLogger(__name__)


@app.task(ignore_result=True, name="tasks.email.deliver_founder_alert")
def deliver_founder_alert(delivery_id):
    from apps.notifications.founder import deliver
    deliver(delivery_id)


@app.task(ignore_result=True, name="tasks.email.check_founder_alerts")
def check_founder_alerts():
    from django.utils import timezone
    from apps.notifications.founder import monitor
    from apps.notifications.models import EmailDelivery
    pending = EmailDelivery.objects.filter(operator_event__isnull=False)
    cutoff = timezone.now() - timezone.timedelta(minutes=15)
    pending.filter(status="retrying", updated_at__lt=cutoff).update(
        status="failed", failed_at=timezone.now(), last_error="Check uncertain handoff before manual action.")
    for pk in pending.filter(status="pending").order_by("created_at").values_list("pk", flat=True)[:50]:
        deliver_founder_alert.delay(str(pk))
    monitor()


@app.task(ignore_result=True, name="tasks.email.deliver_lesson_email")
def deliver_lesson_email(delivery_id):
    from apps.notifications.lesson_templates import LESSON_KEYS
    from apps.notifications.models import EmailDelivery, EmailDeliveryService
    if EmailDelivery.objects.filter(pk=delivery_id, template_key__in=LESSON_KEYS).exists():
        EmailDeliveryService.send_email_delivery(delivery_id)


@app.task(ignore_result=True, name="tasks.email.recover_lesson_emails")
def recover_lesson_emails():
    from apps.notifications.lesson_receipts import recover
    recover()


@app.task(ignore_result=True, name="tasks.email.deliver_teacher_receipt")
def deliver_teacher_receipt(delivery_id):
    from apps.notifications.models import EmailDelivery, EmailDeliveryService, TEACHER_MAIL_TYPES

    if EmailDelivery.objects.filter(pk=delivery_id, template_key__in=TEACHER_MAIL_TYPES).exists():
        EmailDeliveryService.send_email_delivery(delivery_id)


@app.task(ignore_result=True, name="tasks.email.recover_teacher_receipts")
def recover_teacher_receipts():
    from apps.notifications.models import EmailDeliveryService, Notification, TEACHER_DECISIONS, TEACHER_MAIL_TYPES
    from apps.notifications.teacher_receipts import prepare_decision_delivery

    missing = Notification.objects.filter(notification_type__in=TEACHER_DECISIONS, email_deliveries__isnull=True)
    for pk in list(missing.order_by("created_at", "pk").values_list("pk", flat=True)[:50]):
        prepare_decision_delivery(pk)
    for kind in TEACHER_MAIL_TYPES:
        EmailDeliveryService.bulk_process_pending(template_key=kind)


@shared_task(bind=True, autoretry_for=(Exception,), retry_kwargs={"max_retries": 3, "countdown": 60}, name="tasks.email.send_welcome_email")
def send_welcome_email(self, user_id):
    from apps.users.models import User
    try:
        user = User.objects.get(id=user_id, is_active=True)
    except User.DoesNotExist:
        logger.error("send_welcome_email: user %s not found", user_id)
        return
    context = {**get_base_context(), "user": user, "courses_url": f"{settings.FRONTEND_URL}/courses"}
    send_html_email("Welcome to T-Career", "emails/welcome.html", context, [user.email])


@shared_task(bind=True, autoretry_for=(Exception,), retry_kwargs={"max_retries": 3, "countdown": 120}, name="tasks.email.send_certificate_email")
def send_certificate_email(self, certificate_id):
    from apps.certificates.models import Certificate
    try:
        cert = Certificate.objects.select_related("user", "course").get(
            id=certificate_id, is_revoked=False, user__is_active=True)
    except Certificate.DoesNotExist:
        logger.error("send_certificate_email: certificate %s not found", certificate_id)
        return
    from apps.notifications.models import EmailDeliveryService, NotificationCategory
    category = NotificationCategory.CERTIFICATES
    if (not EmailDeliveryService.preference_allows_email(cert.user, category)
            or EmailDeliveryService.is_suppressed(cert.user, cert.user.email, category)):
        return
    context = {
        **get_base_context(),
        "user": cert.user,
        "course_title": cert.course.title,
        "cert_number": cert.cert_number,
        "verify_url": cert.verify_url,
        "pdf_url": "" if object_storage_paused() else cert.pdf_url,
    }
    attachments = []
    if context["pdf_url"] and context["pdf_url"].startswith("https://"):
        try:
            with urllib.request.urlopen(cert.pdf_url, timeout=15) as r:
                pdf_data = r.read()
            attachments.append((f"certificate-{cert.cert_number}.pdf", pdf_data, "application/pdf"))
        except Exception as exc:
            logger.warning("Could not attach PDF for %s: %s", cert.pk, type(exc).__name__)
    if (Certificate.objects.filter(pk=cert.pk, user=cert.user, user__email=cert.user.email,
                                   user__is_active=True, is_revoked=False).exists()
            and EmailDeliveryService.preference_allows_email(cert.user, category)
            and not EmailDeliveryService.is_suppressed(cert.user, cert.user.email, category)):
        send_html_email(f"Your certificate for {cert.course.title}", "emails/certificate.html", context, [cert.user.email], attachments or None)


@shared_task(bind=True, autoretry_for=(Exception,), retry_kwargs={"max_retries": 3, "countdown": 60}, name="tasks.email.send_password_reset_email")
def send_password_reset_email(self, user_id, reset_token):
    from apps.users.models import User
    from apps.users.password_reset import PasswordResetToken
    record = PasswordResetToken.validate(reset_token)
    if not record or str(record.user_id) != str(user_id):
        return
    try:
        user = User.objects.get(id=user_id, is_active=True)
    except User.DoesNotExist:
        logger.error("send_password_reset_email: user %s not found", user_id)
        return
    reset_url = f"{settings.FRONTEND_URL}/reset-password?token={reset_token}"
    context = {**get_base_context(), "user": user, "reset_url": reset_url,
               "expiry_hours": PasswordResetToken.TOKEN_LIFETIME_HOURS}
    send_html_email("Reset your T-Career password", "emails/password_reset.html", context, [user.email])


@shared_task(bind=True, autoretry_for=(Exception,), retry_kwargs={"max_retries": 3, "countdown": 60}, name="tasks.email.send_verification_email")
def send_verification_email(self, user_id, verification_token):
    from apps.users.models import User
    from apps.users.email_verification import EmailVerificationToken
    record = EmailVerificationToken.validate(verification_token)
    if not record or str(record.user_id) != str(user_id):
        return
    try:
        user = User.objects.get(id=user_id, is_active=True, is_email_verified=False)
    except User.DoesNotExist:
        logger.error("send_verification_email: user %s not found", user_id)
        return
    verify_url = f"{settings.FRONTEND_URL}/verify-email?token={verification_token}"
    context = {**get_base_context(), "user": user, "verify_url": verify_url, "expiry_hours": 24}
    send_html_email("Verify your T-Career email address", "emails/verify_email.html", context, [user.email])
