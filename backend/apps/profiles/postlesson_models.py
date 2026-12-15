"""Educational records are separate from booking, attendance and LMS outcomes."""
from django.conf import settings
from django.db import models
from common.models import BaseModel


class LessonReportVersion(BaseModel):
    booking = models.ForeignKey("profiles.TrialBooking", on_delete=models.PROTECT, related_name="report_versions")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    sequence = models.PositiveIntegerField()
    previous = models.UUIDField(null=True)
    request_id = models.UUIDField()
    published = models.BooleanField(default=False)
    content = models.JSONField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["booking","request_id"], name="unique_lesson_report_request"),
                       models.UniqueConstraint(fields=["booking","sequence"], name="lesson_report_sequence")]


class FeedbackReadReceipt(models.Model):
    revision = models.ForeignKey(LessonReportVersion, on_delete=models.CASCADE, related_name="read_receipts")
    learner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    viewed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["revision", "learner"], name="unique_learner_feedback_read")]


class LessonHomework(BaseModel):
    booking = models.ForeignKey("profiles.TrialBooking",on_delete=models.PROTECT,related_name="homework")
    definition = models.JSONField()
    category = models.CharField(max_length=16)
    guidance = models.CharField(max_length=1500,blank=True)
    submission_format = models.CharField(max_length=24,default="responses")
    resources = models.JSONField(default=list)
    due = models.DateTimeField(null=True)
    state = models.CharField(max_length=20,default="draft")
    token = models.UUIDField()
    learner_draft = models.JSONField(default=dict)
    review_draft = models.JSONField(default=dict)


class HomeworkEvent(BaseModel):
    assignment = models.ForeignKey(LessonHomework,on_delete=models.PROTECT,related_name="events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    request_id = models.UUIDField()
    digest = models.CharField(max_length=64)
    action = models.CharField(max_length=20)
    sequence = models.PositiveIntegerField()
    submission = models.ForeignKey("self",null=True,on_delete=models.PROTECT)
    content = models.JSONField(default=dict)
    class Meta:
        constraints=[models.UniqueConstraint(fields=["assignment","request_id"],name="unique_homework_event")]


class HomeworkFile(BaseModel):
    assignment=models.ForeignKey(LessonHomework,on_delete=models.PROTECT,related_name="files")
    owner=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    client_id=models.UUIDField()
    blob=models.CharField(max_length=96,unique=True)
    name=models.CharField(max_length=120)
    mime=models.CharField(max_length=128)
    size=models.PositiveIntegerField()
    digest=models.CharField(max_length=64)
    duration_ms=models.PositiveIntegerField(null=True)
    pages=models.PositiveIntegerField(null=True)
    submitted=models.BooleanField(default=False)
    class Meta:
        constraints=[models.UniqueConstraint(fields=["assignment","owner","client_id"],name="unique_homework_file_upload")]

