"""Private in-app notices only. Never create a delivery or a classroom link."""
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.utils import timezone

from apps.notifications.access import Inbox
from apps.notifications.lesson_templates import LEARNER_PATH, TEACHER_PATH
from apps.notifications.models import (
    Notification, NotificationCategory, NotificationService, NotificationType,
)

from common import free_pilot
from .booking_models import scheduled
from .english_offers import published


WINDOW = timedelta(minutes=30)


@transaction.atomic
def _remind(pk):
    booking = (scheduled().select_for_update(of=("self",))
               .select_related("learner", "instructor__user")
               .filter(pk=pk, status="confirmed", price=0, offer__language_id="en").first())
    now = timezone.now()
    if not booking or not now < booking.begins <= now + WINDOW:
        return 0
    learner, teacher = booking.learner, booking.instructor.user
    if not learner.is_active or learner.role != "student" or learner.pk == teacher.pk:
        return 0
    # The scheduled worker has no request middleware. Match classroom cohort checks.
    if free_pilot.enabled() and not {str(learner.pk), str(teacher.pk)} <= settings.PILOT_ACCOUNTS:
        return 0
    try:
        # Use the agreed (possibly rescheduled) half-open interval, as at admission.
        last_day = timezone.localdate(booking.finishes - timedelta(microseconds=1))
        if not published("en").filter(
            Q(instructor__verified_until=None) | Q(instructor__verified_until__gte=last_day),
            pk=booking.offer_id, instructor=booking.instructor, price=0,
        ).exists():
            return 0
    except Http404:
        return 0

    # The agreed time, not the proposal version, identifies a reminder across retries.
    prefix = f"trial-due:{booking.pk}:{int(booking.begins.timestamp())}"
    created = 0
    for user, path in ((learner, LEARNER_PATH), (teacher, TEACHER_PATH)):
        key = f"{prefix}:{user.role}"
        if Notification.objects.filter(event_key=key).exists():
            continue
        inbox = Inbox(user)
        if inbox.account_only or NotificationCategory.COURSE_UPDATES in inbox.muted:
            continue
        note = NotificationService.notify(
            user, NotificationType.TRIAL_LESSON_ACTIVITY,
            "English trial reminder", "Check My Lessons for your current lesson time.",
            f"{path}/{booking.pk}", event_key=key,
        )
        created += int(note is not None)
    return created


def remind_due():
    now = timezone.now()
    due = scheduled().filter(
        status="confirmed", price=0, offer__language_id="en",
        begins__gt=now, begins__lte=now + WINDOW,
    ).order_by("pk").values_list("pk", flat=True)
    return sum(_remind(pk) for pk in due.iterator())
