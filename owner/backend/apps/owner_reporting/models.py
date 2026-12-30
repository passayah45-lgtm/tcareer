from django.db import models


class Seat(models.Model):
    """One installation seat, never provisioned by a login or registration."""
    id = models.PositiveSmallIntegerField(primary_key=True)
    policy = models.CharField(max_length=64)
    activated = models.DateTimeField(null=True)
    suspended = models.BooleanField(default=False)
    revision = models.PositiveBigIntegerField(default=0)
    pending = models.CharField(max_length=64, blank=True)
    session = models.CharField(max_length=64, blank=True)
    expires = models.DateTimeField(null=True)
    mailbox_until = models.DateTimeField(null=True)
    choices = models.JSONField(default=dict)

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(id=1), name="one_owner_reporting_seat")]


class Decision(models.Model):
    at = models.DateTimeField(auto_now_add=True)
    policy = models.CharField(max_length=64)
    revision = models.PositiveBigIntegerField()
    operation = models.CharField(max_length=32)
    transaction = models.CharField(max_length=64, unique=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("policy", "revision"), name="owner_decision_revision")]


class Registration(models.Model):
    """Keyed event digest for deduplication. Never store a learner, address or message."""
    event = models.CharField(max_length=64, primary_key=True)
    policy = models.CharField(max_length=64)
    day = models.DateField()
    role = models.CharField(max_length=12)
    consent = models.CharField(max_length=64, blank=True)
    notice_deadline = models.DateTimeField(null=True)
    reserved = models.BooleanField(default=False)

    class Meta:
        indexes = [
            models.Index(fields=["policy", "day", "role"], name="owner_registration_day"),
            models.Index(fields=["policy", "consent", "notice_deadline"],
                         condition=models.Q(reserved=False, notice_deadline__isnull=False),
                         name="owner_notice_due"),
        ]
