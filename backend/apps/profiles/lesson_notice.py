import re
from uuid import UUID
from zoneinfo import ZoneInfo

from django.db import transaction

from apps.notifications.lesson_receipts import address_digest, prepare
from apps.notifications.lesson_templates import LEARNER_PATH, TEACHER_PATH
from apps.notifications.models import Notification, NotificationCategory, NotificationType

TITLES = {
    "confirmed": "Trial lesson confirmed",
    "cancelled": "Trial lesson cancelled",
    "proposed": "New lesson time proposed",
    "accepted": "New lesson time agreed",
    "declined": "Proposed time declined",
    "conflicted": "Proposed time is no longer available",
    "expired": "Lesson time proposal expired",
}


def display_name(value):
    value = (value or "").strip()
    if re.search(r"@|://|www\.|\d[\d\s()+.-]{5,}\d|[\r\n]", value, re.I):
        return ""
    return value


def notification_titles(notifications, viewer):
    """Resolve only participant-owned destinations on this page, including legacy notices."""
    from .booking_models import TrialBooking

    if not viewer.is_active or viewer.role not in ("student", "instructor"):
        return {}
    teaching = viewer.role == "instructor"
    prefix = (TEACHER_PATH if teaching else LEARNER_PATH) + "/"
    links = {}
    for note in notifications:
        if (note.notification_type == NotificationType.TRIAL_LESSON_ACTIVITY
                and note.recipient_id == viewer.pk and note.action_url.startswith(prefix)):
            try:
                links[note.pk] = UUID(note.action_url[len(prefix):])
            except ValueError:
                continue
    rows = TrialBooking.objects.filter(pk__in=links.values())
    if teaching:
        names = rows.filter(instructor__user=viewer).values_list("pk", "learner__full_name")
    else:
        names = rows.filter(learner=viewer).values_list("pk", "teacher_name")
    names = dict(names)
    phrases = {
        TITLES["confirmed"]: "{name} confirmed a trial lesson with you.",
        TITLES["cancelled"]: "{name} cancelled your trial lesson.",
        TITLES["proposed"]: "{name} proposed a new trial lesson time.",
        TITLES["accepted"]: "{name} accepted the proposed trial lesson time.",
        TITLES["declined"]: "{name} declined the proposed trial lesson time.",
        TITLES["conflicted"]: "The proposed time for your lesson with {name} is no longer available.",
        TITLES["expired"]: "The proposed time for your lesson with {name} has expired.",
    }
    titles = {}
    for note in notifications:
        booking_id = links.get(note.pk)
        if booking_id in names and note.title in phrases:
            # The existing in-app event goes only to the other participant.
            # Expiry and conflicts describe outcomes, not actions by that person.
            phrase = phrases[note.title]
            role = "learner" if teaching else "teacher"
            fallback = f"Your {role}" if phrase.startswith("{name}") else f"your {role}"
            titles[note.pk] = phrase.format(name=display_name(names[booking_id]) or fallback)
    return titles


def notify_other(booking, actor, kind, before=None, proposal=None):
    to_teacher = actor.pk == booking.learner_id
    zone = booking.teacher_timezone if to_teacher else booking.learner_timezone
    when = (booking.scheduled_start or booking.start).astimezone(ZoneInfo(zone))
    recipient = booking.instructor.user if to_teacher else booking.learner
    key = f"trial:{booking.pk}:{kind}:{booking.version}"
    payload = {}
    if kind != "conflicted":
        participants = {}
        for user, tz, path in (
            (booking.learner, booking.learner_timezone, LEARNER_PATH),
            (booking.instructor.user, booking.teacher_timezone, TEACHER_PATH),
        ):
            participants[str(user.pk)] = {
                "zone": tz,
                "path": path,
                "address": address_digest(user.email),
            }
        payload = {
            "kind": kind,
            "participants": participants,
            "prepared": False,
            "minutes": booking.minutes,
            "teacher": display_name(booking.teacher_name) or "Teacher",
            "learner": display_name(booking.learner.full_name) or "English learner",
            "original": (before or booking.start).isoformat(),
            "proposed": proposal.start.isoformat() if proposal else None,
        }
        if kind == "proposed":
            key = f"trial:proposal:{proposal.pk}"
            payload.update(
                proposal=str(proposal.pk),
                expiry_done=False,
                expiry_due=proposal.expires_at.isoformat(),
            )
    event, _ = Notification.objects.get_or_create(
        event_key=key,
        defaults={
            "recipient": recipient,
            "notification_type": NotificationType.TRIAL_LESSON_ACTIVITY,
            "category": NotificationCategory.COURSE_UPDATES,
            "title": TITLES[kind],
            "body": f"Lesson: {when:%d %b %Y, %H:%M} ({zone}). Open My Lessons for details.",
            "action_url": f"{TEACHER_PATH if to_teacher else LEARNER_PATH}/{booking.pk}",
            "payload": payload,
        },
    )
    if kind == "expired":
        parent = Notification.objects.filter(event_key=f"trial:proposal:{proposal.pk}").first()
        if parent:
            event.payload = {}
            event.save(update_fields=["payload"])
            transaction.on_commit(lambda: prepare(parent.pk, expiry=True))
            return
    if payload:
        transaction.on_commit(lambda: prepare(event.pk))
