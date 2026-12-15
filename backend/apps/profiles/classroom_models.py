from django.conf import settings
from django.db import models
from django.db.models import Q

from common.models import BaseModel
from uuid import uuid4


class PreparationNote(models.Model):
    booking = models.OneToOneField("profiles.TrialBooking", primary_key=True, on_delete=models.CASCADE)
    body = models.CharField(max_length=4000, blank=True)
    token = models.UUIDField(default=uuid4, editable=False)


class Classroom(BaseModel):
    # Null means a historical room without complete interaction counters.
    insight_counts = models.JSONField(null=True)
    activity_version = models.PositiveIntegerField(default=0, db_default=0)
    interaction_state = models.JSONField(default=dict,db_default={})
    chat_version = models.PositiveIntegerField(default=0, db_default=0)
    learner_board = models.BooleanField(default=True)
    learner_notes = models.BooleanField(default=True)
    permission_version = models.PositiveIntegerField(default=1)
    board_version = models.PositiveIntegerField(default=1, db_default=1)
    notes_version = models.PositiveIntegerField(default=1, db_default=1)
    active_page = models.PositiveIntegerField(default=1)
    page_generation = models.PositiveIntegerField(default=1)
    workspace_version = models.PositiveIntegerField(default=1)
    next_page = models.PositiveIntegerField(null=True)
    switch_action = models.CharField(max_length=12, blank=True, default="")
    booking = models.ForeignKey("profiles.TrialBooking", null=True, on_delete=models.PROTECT)
    regular_schedule = models.ForeignKey("profiles.LessonSchedule",null=True,on_delete=models.PROTECT)
    start = models.DateTimeField()
    end = models.DateTimeField()
    closed = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["booking"], condition=Q(closed=False),
                                               name="one_current_trial_classroom"),
                       models.CheckConstraint(name="classroom_one_schedule_origin",condition=(
                           Q(booking__isnull=False,regular_schedule__isnull=True) |
                           Q(booking__isnull=True,regular_schedule__isnull=False))),
                       models.UniqueConstraint(fields=["regular_schedule"],condition=Q(closed=False),
                                               name="one_current_regular_classroom")]


class ClassroomLease(BaseModel):
    document_generation = models.PositiveIntegerField(default=0)
    drained_version = models.PositiveIntegerField(default=0)
    room = models.ForeignKey(Classroom, on_delete=models.PROTECT)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    family = models.CharField(max_length=64)
    proof_digest = models.CharField(max_length=64)
    auth_until = models.DateTimeField()
    connected = models.BooleanField(default=False)
    joined_before = models.BooleanField(default=False)
    presence_generation = models.PositiveIntegerField(default=0, editable=False)
    revoked = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["room", "user"], condition=Q(revoked=False),
                                               name="one_current_trial_admission"),
                       models.UniqueConstraint(fields=["room","user","presence_generation"],
                           condition=Q(presence_generation__gt=0), name="unique_media_presence_generation")]


class ClassroomEvent(BaseModel):
    # Only trusted, media-confirmed intervals have this field. Null preserves historical uncertainty.
    verified_through = models.DateTimeField(null=True)
    page_number = models.PositiveIntegerField(null=True)
    room = models.ForeignKey(Classroom, on_delete=models.PROTECT)
    lease = models.ForeignKey(ClassroomLease, null=True, on_delete=models.PROTECT)
    kind = models.CharField(max_length=20)


class AttendanceConfirmation(BaseModel):
    # Null preserves historical decisions made before this distinction was recorded.
    is_correction = models.BooleanField(null=True, editable=False)
    previous = models.OneToOneField("self",null=True,on_delete=models.PROTECT,related_name="correction")
    booking = models.ForeignKey("profiles.TrialBooking", null=True,on_delete=models.PROTECT, related_name="attendance_reviews")
    regular_schedule = models.ForeignKey("profiles.LessonSchedule",null=True,on_delete=models.PROTECT)
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    client_id = models.UUIDField()
    outcome = models.CharField(max_length=16)
    explanation = models.CharField(max_length=600,blank=True)
    local_qa = models.BooleanField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["booking","client_id"],name="one_attendance_confirmation_request"),
            models.CheckConstraint(name="attendance_one_schedule_origin",condition=(
                Q(booking__isnull=False,regular_schedule__isnull=True) |
                Q(booking__isnull=True,regular_schedule__isnull=False,local_qa=True))),
            models.UniqueConstraint(fields=["regular_schedule","client_id"],name="one_regular_attendance_request"),
            models.UniqueConstraint(fields=["regular_schedule"],condition=Q(is_correction=True),name="one_regular_attendance_correction"),
            models.UniqueConstraint(fields=["booking"],condition=Q(is_correction=True),name="one_teacher_attendance_correction"),
            models.CheckConstraint(condition=Q(outcome__in=["attended","partial","absent","technical","early_finish","teacher_absent","not_held","review","unknown"]),
                                   name="known_attendance_outcome"),
        ]


class ObservationPeriod(models.Model):
    """One interval per uninterrupted guard run, not per person or heartbeat."""
    start = models.DateTimeField()
    through = models.DateTimeField(db_index=True)


class LessonFinding(models.Model):
    booking = models.ForeignKey("profiles.TrialBooking",on_delete=models.PROTECT)
    scheduled_start = models.DateTimeField()
    closed_at = models.DateTimeField(null=True)
    finalized_at = models.DateTimeField(auto_now_add=True)
    policy_percent = models.PositiveSmallIntegerField()
    outcome = models.CharField(max_length=16)
    original_seconds = models.PositiveIntegerField(null=True)
    extra_seconds = models.PositiveIntegerField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["booking","scheduled_start"],name="one_lesson_finding_per_schedule")]


class ClassroomMessage(BaseModel):
    room = models.ForeignKey(Classroom, on_delete=models.PROTECT, related_name="chat_messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    client_id = models.UUIDField()
    sequence = models.PositiveIntegerField()
    body = models.CharField(max_length=2000)
    received = models.BooleanField(default=False)
    seen = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["room","sender","client_id"], name="unique_class_chat_send"),
            models.UniqueConstraint(fields=["room","sequence"], name="ordered_class_chat"),
        ]


class ClassroomAttachment(BaseModel):
    room = models.ForeignKey(Classroom, on_delete=models.PROTECT)
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    message = models.ForeignKey(ClassroomMessage, null=True, on_delete=models.PROTECT, related_name="attachments")
    client_id = models.UUIDField()
    name = models.CharField(max_length=120)
    mime = models.CharField(max_length=128)
    size = models.PositiveIntegerField()
    digest = models.CharField(max_length=64)
    blob = models.CharField(max_length=96, unique=True)
    duration_ms = models.PositiveIntegerField(null=True)
    pages = models.PositiveIntegerField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["room","sender","client_id"], name="unique_lesson_upload")]


class ClassroomActivity(BaseModel):
    room = models.ForeignKey(Classroom, on_delete=models.PROTECT, related_name="activities")
    client_id = models.UUIDField()
    page = models.PositiveSmallIntegerField()
    position = models.PositiveSmallIntegerField()
    revision = models.PositiveIntegerField(default=1)
    definition = models.JSONField()
    state = models.CharField(max_length=10, default="draft")
    answers = models.JSONField(null=True)
    attachment = models.ForeignKey(ClassroomAttachment, null=True, on_delete=models.PROTECT)
    grade = models.JSONField(null=True)
    feedback = models.CharField(max_length=2400, blank=True)
    shared_feedback = models.CharField(max_length=2400, blank=True)
    released = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["room","client_id"],name="unique_class_activity_create"),
            models.UniqueConstraint(fields=["room","position"],name="ordered_class_activity",
                                    deferrable=models.Deferrable.DEFERRED),
            models.UniqueConstraint(fields=["room"],condition=Q(state="active"),name="one_live_class_activity"),
            models.CheckConstraint(condition=Q(state__in=["draft","active","completed"]),name="valid_class_activity_state"),
        ]


class TeachingPage(models.Model):
    BACKGROUNDS = ("white", "blue", "cream")
    background = models.CharField(max_length=8, default="white", db_default="white")
    has_drawing = models.BooleanField(null=True)
    has_notes = models.BooleanField(null=True)
    title = models.CharField(max_length=80, default="Page 1")
    position = models.PositiveIntegerField(default=1)
    deleted_at = models.DateTimeField(null=True)
    modified_at = models.DateTimeField(null=True)
    room = models.ForeignKey(Classroom, on_delete=models.PROTECT)
    number = models.PositiveSmallIntegerField(default=1)
    revision = models.PositiveIntegerField(default=0)
    snapshot = models.BinaryField(default=bytes)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["room", "number"], name="unique_classroom_page")]


class LessonExtension(BaseModel):
    room = models.OneToOneField(Classroom, on_delete=models.PROTECT)
    requester = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    responder = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+")
    decided_at = models.DateTimeField(null=True)
    minutes = models.PositiveSmallIntegerField()
    reason = models.CharField(max_length=24)
    explanation = models.CharField(max_length=240, blank=True)
    original_end = models.DateTimeField()
    proposed_end = models.DateTimeField()
    status = models.CharField(max_length=12, default="pending")

    class Meta:
        constraints = [
            models.CheckConstraint(name="lesson_extra_valid_minutes",condition=models.Q(minutes__in=[15,30,35,40,45])),
            models.CheckConstraint(name="lesson_extra_independent",condition=~models.Q(requester=models.F("responder"))),
            models.CheckConstraint(name="lesson_extra_valid_state",condition=(
                models.Q(status__in=["pending","expired","revoked"], responder__isnull=True,decided_at__isnull=True) |
                models.Q(status__in=["accepted","declined","conflicted"], responder__isnull=False,decided_at__isnull=False))),
        ]
