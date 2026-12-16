"""Optional adapter to a local-only app. Production has no clock table or fixture endpoint."""
from datetime import timedelta
import os
from django.apps import apps
from django.conf import settings
from django.db import connection,transaction
from django.db.models import Q

DURATION = timedelta(minutes=30)


def model():
    db = connection.settings_dict
    if (getattr(settings,"CLASSROOM_LOCAL",False) and os.environ.get("DJANGO_SETTINGS_MODULE") == "classroom_settings"
            and settings.SETTINGS_MODULE in (None,"classroom_settings")
            and db["HOST"] == "127.0.0.1" and str(db["PORT"]) == "59880"
            and db["NAME"] in {"tcareer_classroom_dev","test_tcareer_classroom_dev"}
            and apps.is_installed("qa_clock")):
        return apps.get_model("qa_clock", "ReviewClock")


def designation(b):
    return getattr(b, "review_clock", None) if model() else None


def deadline(clock):
    return clock.started_at + DURATION if clock.started_at else clock.wait_until


def usable(b, clock, now):
    return (getattr(settings,"CLASSROOM_REVIEW_CLOCK",False) and not clock.revoked and
            b.minutes == 30 and b.scheduled_start is None and b.scheduled_end is None and
            now < (b.extra_until or deadline(clock)))


@transaction.atomic
def observed_both(bid, now, *, nonblocking=False):
    cls = model()
    if cls and getattr(settings,"CLASSROOM_REVIEW_CLOCK",False):
        waiting=cls.objects.filter(booking_id=bid, started_at=None, revoked=False, wait_until__gt=now,
                                   booking__status="confirmed",booking__scheduled_start=None)
        seed=waiting.values_list("extension_case","booking__learner_id","booking__instructor__user_id","booking__instructor_id").first()
        if seed is None:
            return
        from django.contrib.auth import get_user_model
        from .booking_models import TrialBooking
        case,learner,teacher,instructor=seed
        # Observer already holds media-lease locks: never wait on a booking writer.
        # A skipped lock retries on the next observation with a fresh schedule.
        users=get_user_model().objects.select_for_update(skip_locked=nonblocking,no_key=True)
        if not users.filter(pk=learner).exists() or not users.filter(pk=teacher).exists():
            return
        length=timedelta(minutes=10 if case=="reminders" else 4) if case else DURATION
        if TrialBooking.objects.exclude(pk=bid).filter(Q(learner_id=learner)|Q(instructor_id=instructor),
                status="confirmed",extra_from__lt=now+length,extra_until__gt=now).exists():
            return
        if cls.objects.exclude(booking_id=bid).filter(Q(booking__learner_id=learner)|Q(booking__instructor_id=instructor),
                booking__status="confirmed",revoked=False,started_at__gt=now-DURATION).exists():
            return
        # Only explicitly labelled, local review fixtures skip the first 26 minutes.
        if waiting.update(started_at=now-(DURATION-length)) and case=="conflict":
            from qa_clock.extension_fixtures import adjacent_demo
            adjacent_demo(bid,now)


def expired(prefix,now):
    def cond(**kw):
        return Q(**{prefix+k:v for k,v in kw.items()})
    return (cond(revoked=True) | cond(started_at__isnull=True,wait_until__lte=now)
            | (cond(started_at__lte=now-DURATION) &
               (cond(booking__extra_until__isnull=True)|cond(booking__extra_until__lte=now))))
