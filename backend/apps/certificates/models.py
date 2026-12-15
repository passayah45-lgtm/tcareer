"""
Certificate models for T-Career.

A certificate is issued when:
1. The student has completed all published lessons in a course.
2. The student has passed the course quiz.

Both conditions are checked in the certificate service before issuance.

The cert_number is a human-readable unique identifier used in QR codes
and public verification URLs. Format: TC-XXXXXXXXXX (10 hex chars uppercase).
This format is readable, memorable, and safe to expose publicly.
"""

from django.conf import settings
from django.db import models
from common.models import BaseModel


class Certificate(BaseModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="certificates",
        db_index=True,
    )
    course = models.ForeignKey(
        "courses.Course",
        on_delete=models.PROTECT,
        related_name="certificates",
        db_index=True,
    )
    enrollment = models.OneToOneField(
        "courses.Enrollment",
        on_delete=models.PROTECT,
        related_name="certificate",
    )
    cert_number = models.CharField(
        max_length=20,
        unique=True,
        db_index=True,
        help_text="Public identifier. Format: TC-XXXXXXXXXX",
    )
    pdf_url = models.URLField(
        max_length=500,
        blank=True,
        default="",
        help_text="S3 URL of the generated PDF certificate.",
    )
    is_revoked = models.BooleanField(
        default=False,
        db_index=True,
        help_text="Revoked certificates still exist but show as invalid on verification.",
    )
    revoked_reason = models.TextField(blank=True, default="")
    issued_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "certificates"
        indexes = [
            models.Index(fields=["user", "is_revoked"]),
            models.Index(fields=["cert_number"]),
        ]

    def __str__(self):
        return f"{self.cert_number} - {self.user.email} - {self.course.title}"

    @property
    def is_valid(self) -> bool:
        return not self.is_revoked

    @property
    def verify_url(self) -> str:
        from django.conf import settings
        return f"{settings.FRONTEND_URL}/verify/{self.cert_number}"


class CertificationRevision(BaseModel):
    """New standards or questions always create a new edition, never an in-place edit."""
    series = models.UUIDField()
    edition = models.PositiveIntegerField()
    language = models.ForeignKey("profiles.LearningLanguage", on_delete=models.PROTECT)
    framework = models.ForeignKey("profiles.ProficiencyFramework", on_delete=models.PROTECT)
    category = models.ForeignKey("profiles.ProfessionalCategory", null=True, on_delete=models.PROTECT)
    prerequisite = models.ForeignKey("self", null=True, on_delete=models.PROTECT)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    standards = models.JSONField()
    state = models.CharField(max_length=16, default="draft")

    class Meta:
        permissions = [(f"certify_{action}", f"Language certification: {action}")
                       for action in ("author", "review", "publish", "evaluate", "issue", "revoke")]
        constraints = [
            models.UniqueConstraint(fields=["series", "edition"], name="certification_edition"),
            models.UniqueConstraint(fields=["series"], condition=models.Q(state="published"),
                                    name="single_live_certification"),
            models.CheckConstraint(condition=~models.Q(author=models.F("reviewer")), name="certification_independent"),
        ]


class CertificationMandateDecision(models.Model):
    """Append-only operation decisions for an existing versioned academic mandate."""
    id = models.BigAutoField(primary_key=True)
    scope = models.ForeignKey("profiles.LanguageScope", on_delete=models.PROTECT)
    appointment = models.ForeignKey("users.StaffAppointment", on_delete=models.PROTECT)
    holder = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    appointment_version = models.UUIDField()
    language = models.ForeignKey("geo.Language", on_delete=models.PROTECT)
    operation = models.CharField(max_length=12)
    decision = models.CharField(max_length=12)
    evidence = models.CharField(max_length=240)
    recorded_at = models.DateTimeField(auto_now_add=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+")

    class Meta:
        indexes = [models.Index(fields=["scope", "operation", "-id"], name="cert_mandate_latest")]
        constraints = [
            models.CheckConstraint(condition=models.Q(operation__in=["author", "review", "publish", "evaluate", "issue", "revoke"]), name="cert_mandate_operation"),
            models.CheckConstraint(condition=models.Q(decision__in=["confirmed", "revoked", "needs_review"]), name="cert_mandate_decision"),
            models.CheckConstraint(condition=~models.Q(evidence=""), name="cert_mandate_evidence"),
            models.CheckConstraint(condition=~models.Q(recorded_by=models.F("holder")), name="cert_no_self_grant"),
        ]


class CertificationDecision(BaseModel):
    revision = models.ForeignKey(CertificationRevision, related_name="decisions", on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action = models.CharField(max_length=16)
    remarks = models.CharField(max_length=600, blank=True)


class CertificationStart(BaseModel):
    revision = models.ForeignKey(CertificationRevision, related_name="starts", on_delete=models.PROTECT)
    learner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    ordinal = models.PositiveIntegerField()
    blueprint = models.JSONField()
    digest = models.CharField(max_length=64)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["revision", "learner", "ordinal"],
                                               name="certification_ordinal")]


class CertificationSubmission(BaseModel):
    start = models.OneToOneField(CertificationStart, related_name="submission", on_delete=models.PROTECT)
    responses = models.JSONField()


class CertificationResult(BaseModel):
    submission = models.OneToOneField(CertificationSubmission, related_name="result", on_delete=models.PROTECT)
    evaluator = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    rationale = models.CharField(max_length=600, blank=True)
    scores = models.JSONField()
    percentage = models.PositiveSmallIntegerField()
    passed = models.BooleanField()


class LanguageCredential(BaseModel):
    result = models.OneToOneField(CertificationResult, related_name="credential", on_delete=models.PROTECT)
    learner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    revision = models.ForeignKey(CertificationRevision, on_delete=models.PROTECT)
    issuer = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="+", on_delete=models.PROTECT)
    cert_number = models.CharField(max_length=36, unique=True)
    evidence = models.JSONField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["revision", "learner"], name="one_language_award")]


class CredentialRevocation(BaseModel):
    credential = models.OneToOneField(LanguageCredential, related_name="revocation", on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    reason = models.CharField(max_length=600)
