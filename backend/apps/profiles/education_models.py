from django.conf import settings
from django.db import models
from django.db.models import Q
from uuid import uuid4
from common.models import BaseModel
from .english_specialties import SPECIALTIES, EXAMS, LEVELS, SKILLS, GOALS


def choices(values):
    return [(v, v.replace("_", " ").title()) for v in values]


class EnglishResource(BaseModel):
    """Reviewed catalogue metadata; never grants an LMS enrollment."""
    title = models.CharField(max_length=120)
    course = models.OneToOneField("courses.Course", null=True, blank=True, on_delete=models.PROTECT)
    category = models.CharField(max_length=24, choices=choices(dict.fromkeys([*SPECIALTIES, *SKILLS, *EXAMS])))
    objective = models.CharField(max_length=32, choices=choices(GOALS))
    level = models.CharField(max_length=32, choices=choices(LEVELS))
    definition = models.JSONField(default=dict, blank=True)
    audio_file = models.SlugField(blank=True, help_text="Reviewed first-party MP3 asset name (without extension)")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+", null=True)
    approved_at = models.DateTimeField(null=True)
    withdrawn = models.BooleanField(default=False)
    local_qa = models.BooleanField(default=False)

    class Meta:
        permissions = [("approve_english_resource","Independently approve English learning resources")]
        constraints = [models.CheckConstraint(condition=Q(reviewer__isnull=True) | ~Q(author=models.F("reviewer")),
                                               name="english_resource_independent")]

    def __str__(self):
        return self.title


class ProficiencyFramework(BaseModel):
    # An ordered scale is immutable through the API. Revisions get their own identity.
    name = models.CharField(max_length=80, unique=True)
    levels = models.JSONField()


class LearningLanguage(BaseModel):
    language = models.OneToOneField("geo.Language", on_delete=models.PROTECT)
    display_name = models.CharField(max_length=100)
    native_name = models.CharField(max_length=100)
    script = models.CharField(max_length=80)
    direction = models.CharField(max_length=3, choices=choices(("ltr", "rtl")))
    description = models.CharField(max_length=600, blank=True)
    position = models.PositiveIntegerField(default=0)
    framework = models.ForeignKey(ProficiencyFramework, null=True, on_delete=models.PROTECT)
    state = models.CharField(max_length=16, default="configured", choices=choices(
        ("configured", "preparation", "published", "unavailable", "archived")))
    version = models.UUIDField(default=uuid4, editable=False)

    class Meta:
        permissions = [("manage_learning_languages", "Configure learning languages and scales")]
        constraints = [models.CheckConstraint(condition=~Q(state="published") | Q(framework__isnull=False),
                                              name="published_learning_scale")]


class LanguageScope(BaseModel):
    """Narrow an explicitly approved academic responsibility to a language and appointment version."""
    appointment = models.ForeignKey("users.StaffAppointment", on_delete=models.PROTECT)
    appointment_version = models.UUIDField()
    programme = models.ForeignKey(LearningLanguage, on_delete=models.PROTECT)
    revoked_at = models.DateTimeField(null=True)
    review_offers = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["appointment", "programme", "appointment_version"],
                                               name="one_language_scope_per_version")]


class ProfessionalCategory(BaseModel):
    """Shared subject directory; language and academic authority belong to editions."""
    name = models.CharField(max_length=100)
    seed_key = models.SlugField(unique=True, null=True, editable=False)
    icon = models.CharField(max_length=20, blank=True, default="")
    description = models.CharField(max_length=500, blank=True)
    industry = models.CharField(max_length=100, blank=True)
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT)
    position = models.PositiveIntegerField(default=0)
    archived = models.BooleanField(default=False)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ["position", "name", "pk"]
        constraints = [models.UniqueConstraint(models.functions.Lower("name"), name="professional_category_name_ci")]


class PracticeAttempt(BaseModel):
    resource = models.ForeignKey(EnglishResource, on_delete=models.PROTECT)
    learner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    answers = models.JSONField(default=list)
    result = models.JSONField(null=True)
    version = models.PositiveIntegerField(default=1)
    submitted_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["learner","resource"],condition=Q(submitted_at=None),
                                               name="english_one_open_practice")]


class AcademicItem(BaseModel):
    """Stable editorial identity; editing a draft never changes a live release."""
    kind = models.CharField(max_length=12, choices=choices(("curriculum","resource","question")))
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    language = models.ForeignKey("geo.Language", on_delete=models.PROTECT)
    local_qa = models.BooleanField(default=False)
    draft = models.JSONField(default=dict)
    state = models.CharField(max_length=16, default="draft", choices=choices(
        ("draft","submitted","changes","approved","published","archived")))
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+")
    token = models.UUIDField(default=uuid4, editable=False)
    live = models.ForeignKey("AcademicRelease", null=True, on_delete=models.PROTECT, related_name="+")

    class Meta:
        permissions = [("publish_academicitem","Publish or archive reviewed academic material")]
        constraints = [models.CheckConstraint(condition=Q(reviewer=None)|~Q(reviewer=models.F("author")),
                                              name="academic_independent_review")]


class AcademicRelease(BaseModel):
    item = models.ForeignKey(AcademicItem, on_delete=models.PROTECT, related_name="releases")
    number = models.PositiveIntegerField()
    content = models.JSONField()
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    publisher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    practice = models.OneToOneField(EnglishResource, null=True, on_delete=models.PROTECT, related_name="academic_release")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["item","number"], name="academic_release_number")]


class AcademicDecision(BaseModel):
    item = models.ForeignKey(AcademicItem, on_delete=models.PROTECT, related_name="decisions")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    action = models.CharField(max_length=16)
    area = models.CharField(max_length=24, blank=True)
    comment = models.CharField(max_length=1600, blank=True)
    snapshot = models.JSONField(default=dict)


class StudySequence(BaseModel):
    learner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    local_qa = models.BooleanField(default=False)
    priorities = models.JSONField(default=list)
    revision_booking = models.ForeignKey("profiles.TrialBooking", null=True, on_delete=models.PROTECT)
    revision_kind = models.CharField(max_length=16, blank=True)
    revision_at = models.DateTimeField(null=True)
    sequence_at = models.DateTimeField(null=True)
    weekly_targets = models.JSONField(default=dict, blank=True)
    targets_version = models.PositiveIntegerField(default=1)
    recall_started_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["learner","local_qa"],name="english_study_owner")]


class StudyWord(BaseModel):
    sequence = models.ForeignKey(StudySequence, on_delete=models.CASCADE)
    source_key = models.CharField(max_length=120)
    source_label = models.CharField(max_length=180)
    content = models.JSONField()
    due = models.DateField()
    interval = models.PositiveSmallIntegerField(default=0)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["sequence","source_key"], name="study_word_origin")]
        indexes = [models.Index(fields=["sequence","due"])]


class WordRecall(BaseModel):
    word = models.ForeignKey(StudyWord, on_delete=models.CASCADE)
    request_key = models.UUIDField()
    rating = models.CharField(max_length=10, choices=choices(("again","difficult","good","easy")))
    reviewed_on = models.DateField()
    next_due = models.DateField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["word","request_key"], name="study_recall_once")]


class DailyPracticeChoice(BaseModel):
    sequence = models.ForeignKey(StudySequence, on_delete=models.CASCADE)
    resource = models.ForeignKey(EnglishResource, on_delete=models.PROTECT)
    day = models.DateField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["sequence","resource","day"], name="study_choice_once")]


class TeacherRating(BaseModel):
    learner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    instructor = models.ForeignKey("profiles.InstructorProfile", on_delete=models.PROTECT)
    booking = models.ForeignKey("profiles.TrialBooking", on_delete=models.PROTECT)
    local_qa = models.BooleanField(default=False)
    stars = models.PositiveSmallIntegerField()
    comment = models.CharField(max_length=1200, blank=True)
    visible = models.BooleanField(default=False)
    response = models.CharField(max_length=800, blank=True)
    response_visible = models.BooleanField(default=False)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        permissions = [("moderate_teacher_rating","Moderate English teacher reviews")]
        constraints = [models.UniqueConstraint(fields=["learner","instructor","local_qa"], name="english_one_teacher_rating"),
                       models.CheckConstraint(condition=Q(stars__gte=1,stars__lte=5), name="english_rating_range")]


class RatingEvent(BaseModel):
    rating = models.ForeignKey(TeacherRating, related_name="events", on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    kind = models.CharField(max_length=16)
    version = models.PositiveIntegerField()
    evidence = models.JSONField(default=dict)
