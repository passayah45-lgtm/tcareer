from uuid import uuid4

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class Revision(models.Model):
    offer = models.ForeignKey("profiles.LanguageTeachingOffer", related_name="demo_package_revisions", on_delete=models.PROTECT)
    number = models.PositiveIntegerField()
    offer_version = models.PositiveIntegerField()
    teacher_name = models.CharField(max_length=80)
    language = models.CharField(max_length=32)
    currency = models.CharField(max_length=3)
    unit = models.DecimalField(max_digits=11, decimal_places=3)
    minutes = models.PositiveSmallIntegerField()
    quantities = models.JSONField()
    monthly = models.JSONField(default=list)
    validity_days = models.PositiveSmallIntegerField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["offer","number"],name="demo_product_version_once"),
            models.CheckConstraint(condition=Q(unit__gt=0, minutes__gte=5, minutes__lte=120,
                validity_days__gt=0, number__gt=0),name="demo_product_positive_terms"),
        ]


class Publication(models.Model):
    version = models.OneToOneField(Revision,on_delete=models.PROTECT)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    at = models.DateTimeField(default=timezone.now)


class Purchase(models.Model):
    id = models.UUIDField(primary_key=True,default=uuid4,editable=False)
    learner = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    version = models.ForeignKey(Revision,on_delete=models.PROTECT)
    request = models.UUIDField()
    source = models.CharField(max_length=10, default="package")
    quantity = models.PositiveSmallIntegerField()
    total = models.DecimalField(max_digits=13,decimal_places=3)
    created = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["learner","request"],name="demo_quote_key_once"),
            models.CheckConstraint(condition=Q(total__gt=0) & (Q(source="package",quantity__in=[1,4,8,12]) | Q(source="cycle",quantity__in=[4,8,12,16])),name="demo_quote_valid"),
        ]


class Confirmation(models.Model):
    id = models.UUIDField(primary_key=True,default=uuid4,editable=False)
    purchase = models.OneToOneField(Purchase,on_delete=models.PROTECT)
    request = models.UUIDField(unique=True)
    accepted = models.BooleanField()
    at = models.DateTimeField(default=timezone.now)
    authority = models.CharField(max_length=40,default="local-fixture-command")


class Movement(models.Model):
    """Credits are counts, never currency. No field or API for editing a balance."""
    id = models.UUIDField(primary_key=True,default=uuid4,editable=False)
    purchase = models.ForeignKey(Purchase,on_delete=models.PROTECT,related_name="movements")
    schedule = models.ForeignKey("profiles.LessonSchedule",null=True,on_delete=models.PROTECT)
    request = models.UUIDField(null=True,unique=True)
    kind = models.CharField(max_length=12)
    units = models.PositiveSmallIntegerField()
    at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["purchase"],condition=Q(kind="allocation"),name="demo_allocate_once"),
            models.UniqueConstraint(fields=["schedule"],condition=Q(kind="reserve"),name="demo_reserve_once"),
            models.UniqueConstraint(fields=["schedule"],condition=Q(kind__in=["release","consume"]),name="demo_reserve_closed_once"),
            models.CheckConstraint(condition=Q(kind="allocation",units__in=[1,4,8,12,16],schedule=None) |
                Q(kind__in=["reserve","release","consume"],units=1,schedule__isnull=False,request__isnull=False),name="demo_movement_shape"),
        ]


class LearningAgreement(models.Model):
    """Only present in the opt-in local demo. No platform membership or billing rights."""
    id = models.UUIDField(primary_key=True,default=uuid4,editable=False)
    learner = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    offer = models.ForeignKey("profiles.LanguageTeachingOffer",on_delete=models.PROTECT)
    request = models.UUIDField(unique=True)
    created = models.DateTimeField(default=timezone.now)


class CheckoutReceipt(models.Model):
    request = models.UUIDField(primary_key=True)
    agreement = models.ForeignKey(LearningAgreement,on_delete=models.PROTECT)
    at = models.DateTimeField(default=timezone.now)


class CheckoutAbandonment(models.Model):
    agreement = models.OneToOneField(LearningAgreement,on_delete=models.PROTECT,related_name="abandonment")
    at = models.DateTimeField(default=timezone.now)


class PlanInstruction(models.Model):
    agreement = models.ForeignKey(LearningAgreement,related_name="instructions",on_delete=models.PROTECT)
    version = models.ForeignKey(Revision,on_delete=models.PROTECT)
    quantity = models.PositiveSmallIntegerField()
    renew = models.BooleanField()
    request = models.UUIDField(unique=True)
    at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints=[models.CheckConstraint(condition=Q(quantity__in=[4,8,12,16]),name="demo_monthly_quantity")]


class LessonCycle(models.Model):
    agreement = models.ForeignKey(LearningAgreement,related_name="cycles",on_delete=models.PROTECT)
    number = models.PositiveIntegerField()
    instruction = models.ForeignKey(PlanInstruction,on_delete=models.PROTECT)
    purchase = models.OneToOneField(Purchase,on_delete=models.PROTECT,related_name="cycle")
    begins = models.DateTimeField()
    ends = models.DateTimeField()

    class Meta:
        constraints=[models.UniqueConstraint(fields=["agreement","number"],name="demo_one_cycle_number"),
            models.UniqueConstraint(fields=["agreement","begins"],name="demo_one_cycle_start"),
            models.CheckConstraint(condition=Q(number__gt=0,ends__gt=models.F("begins")),name="demo_cycle_period")]


class Change(models.Model):
    urgent=models.BooleanField(default=False)
    schedule=models.ForeignKey("profiles.LessonSchedule",on_delete=models.PROTECT)
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    request=models.UUIDField(unique=True)
    kind=models.CharField(max_length=16)
    previous=models.ForeignKey("self",null=True,on_delete=models.PROTECT)
    before=models.DateTimeField()
    after=models.DateTimeField(null=True)
    reason=models.CharField(max_length=500)
    at=models.DateTimeField(default=timezone.now)


class Delivery(models.Model):
    reservation=models.OneToOneField(Movement,on_delete=models.PROTECT)
    operator=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    request=models.UUIDField(unique=True)
    reason=models.CharField(max_length=500)
    evidence=models.JSONField()
    at=models.DateTimeField(default=timezone.now)

    class Meta:
        permissions=[("confirm_demo_delivery","Confirm evidenced synthetic lesson delivery locally")]
