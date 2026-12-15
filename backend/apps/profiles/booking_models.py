from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateTimeRangeField, RangeOperators
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Coalesce

from common.models import BaseModel


def schedule_constraint(person, with_extension=False):
    interval = models.Func(
        Coalesce("scheduled_start", "start"),
        Coalesce("scheduled_end", "end"),
        function="tstzrange",
        output_field=DateTimeRangeField(),
    )
    if with_extension:
        # A local QA clock can differ from the nominal booking. Do not reserve the gap.
        extra = models.Func(Coalesce("extra_from", "start"), Coalesce("extra_until", "start"),
                            function="tstzrange", output_field=DateTimeRangeField())
        interval = models.Func(interval, extra, function="tstzmultirange", output_field=DateTimeRangeField())
    return ExclusionConstraint(
        name=f"trial_{person}_{'extended' if with_extension else 'confirmed'}_disjoint",
        expressions=[(person, RangeOperators.EQUAL), (interval, RangeOperators.OVERLAPS)],
        condition=Q(status="confirmed"),
    )


class TrialBooking(BaseModel):
    instructor = models.ForeignKey("profiles.InstructorProfile", on_delete=models.PROTECT)
    learner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    offer = models.ForeignKey("profiles.LanguageTeachingOffer", on_delete=models.PROTECT)
    teacher_name = models.CharField(max_length=80)
    start = models.DateTimeField()
    end = models.DateTimeField()
    scheduled_start = models.DateTimeField(null=True, editable=False)
    scheduled_end = models.DateTimeField(null=True, editable=False)
    extra_from = models.DateTimeField(null=True, editable=False)
    extra_until = models.DateTimeField(null=True, editable=False)
    teacher_timezone = models.CharField(max_length=64)
    learner_timezone = models.CharField(max_length=64)
    minutes = models.PositiveSmallIntegerField()
    price = models.DecimalField(max_digits=11, decimal_places=3)
    currency = models.CharField(max_length=3)
    offer_revision = models.PositiveIntegerField()
    status = models.CharField(max_length=16, default="confirmed")
    version = models.PositiveIntegerField(default=1)
    confirmed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    end__gt=F("start"),
                    price=0,
                    minutes__gte=5,
                    currency__in=("USD", "GNF"),
                    status__in=("confirmed", "cancelled", "completed", "no_show"),
                ),
                name="trial_valid_pilot_terms",
            ),
            models.CheckConstraint(name="trial_extra_interval_valid",condition=(
                Q(extra_from__isnull=True,extra_until__isnull=True) |
                Q(extra_from__isnull=False,extra_until__isnull=False,extra_until__gt=F("extra_from")))),
            models.CheckConstraint(
                condition=Q(scheduled_start__isnull=True, scheduled_end__isnull=True)
                | Q(
                    scheduled_start__isnull=False,
                    scheduled_end__isnull=False,
                    scheduled_end=F("scheduled_start") + (F("end") - F("start")),
                ),
                name="trial_moved_duration",
            ),
        ]


class TrialRequest(BaseModel):
    learner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    key = models.UUIDField()
    fingerprint = models.CharField(max_length=64)
    outcome = models.CharField(max_length=24)
    booking = models.OneToOneField(TrialBooking, null=True, on_delete=models.PROTECT)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["learner", "key"], name="trial_request_once"),
            models.CheckConstraint(
                condition=Q(outcome="confirmed", booking__isnull=False)
                | Q(
                    outcome__in=("slot_taken", "terms_changed", "unavailable"), booking__isnull=True
                ),
                name="trial_request_outcome_valid",
            ),
        ]


def scheduled():
    return TrialBooking.objects.annotate(
        begins=Coalesce("scheduled_start", "start"), finishes=Coalesce("scheduled_end", "end")
    )


class TrialProposal(BaseModel):
    booking = models.ForeignKey(TrialBooking, on_delete=models.PROTECT, related_name="proposals")
    proposer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    start = models.DateTimeField()
    end = models.DateTimeField()
    expires_at = models.DateTimeField()
    reason = models.CharField(max_length=500)
    status = models.CharField(max_length=16, default="pending")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["booking"], condition=Q(status="pending"), name="trial_one_pending_proposal"
            )
        ]


class TrialActivity(BaseModel):
    booking = models.ForeignKey(TrialBooking, on_delete=models.PROTECT, related_name="activity")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    kind = models.CharField(max_length=20)
    previous_status = models.CharField(max_length=16)
    new_status = models.CharField(max_length=16)
    previous_start = models.DateTimeField()
    proposed_start = models.DateTimeField(null=True)
    private_reason = models.CharField(max_length=500, blank=True)
    emergency = models.BooleanField(default=False)
    key = models.UUIDField(null=True)
    fingerprint = models.CharField(max_length=64, blank=True)
    outcome = models.CharField(max_length=32, default="ok")

    class Meta:
        permissions = [("review_trial_cancellations", "Investigate private trial cancellations")]
        constraints = [
            models.UniqueConstraint(fields=["booking", "actor", "key"], name="trial_action_once")
        ]
