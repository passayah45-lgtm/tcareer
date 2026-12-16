from django.db import models
from django.conf import settings
from uuid import uuid4


class DemoQuote(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    request_id = models.UUIDField()
    offer = models.ForeignKey("profiles.LanguageTeachingOffer", on_delete=models.PROTECT)
    snapshot = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("actor","request_id"), name="demo_lesson_quote_request")]


class DemoResult(models.Model):
    quote = models.OneToOneField(DemoQuote, on_delete=models.PROTECT)
    request_id = models.UUIDField(unique=True)
    outcome = models.CharField(max_length=10, choices=(("success","Success"),("failure","Failure")))
    created_at = models.DateTimeField(auto_now_add=True)


class ReviewClock(models.Model):
    booking = models.OneToOneField("profiles.TrialBooking", primary_key=True, on_delete=models.PROTECT,
                                   related_name="review_clock")
    wait_until = models.DateTimeField()
    started_at = models.DateTimeField(null=True, editable=False)
    revoked = models.BooleanField(default=False)
    extension_case = models.CharField(max_length=16,blank=True,default="")
