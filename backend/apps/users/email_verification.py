import hashlib
import secrets
from datetime import timedelta
from django.db import models
from django.utils import timezone
from common.models import BaseModel


class EmailVerificationToken(BaseModel):
    """
    Time-limited single-use token for email verification.

    Same pattern as PasswordResetToken:
    - SHA-256 hash stored, plaintext sent in email
    - Expires after 24 hours
    - Single use enforced by used_at field
    """

    user = models.ForeignKey(
        "users.User",
        on_delete=models.CASCADE,
        related_name="email_verification_tokens",
    )
    token_hash = models.CharField(max_length=64, unique=True, db_index=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    # Registration tokens never carry an address change.
    original_email = models.EmailField(null=True, editable=False)
    next_email = models.EmailField(null=True, editable=False)
    current_confirmed = models.BooleanField(null=True, editable=False)

    TOKEN_LIFETIME_HOURS = 24

    class Meta:
        db_table = "email_verification_tokens"

    def __str__(self):
        return f"Verification token for {self.user.email}"

    @classmethod
    def create_for_user(cls, user, *, next_email=None, current_confirmed=None) -> str:
        """
        Generate a new verification token for a user.
        Invalidates any existing unused tokens.
        Returns the plaintext token to be sent in the email.
        """
        if next_email:
            cls.objects.filter(user=user, used_at=None, next_email__isnull=False).update(used_at=timezone.now())
        else:
            cls.objects.filter(user=user, used_at=None, next_email__isnull=True).delete()
        plaintext = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(plaintext.encode()).hexdigest()
        cls.objects.create(
            user=user,
            token_hash=token_hash,
            expires_at=timezone.now() + (timedelta(minutes=15) if next_email else timedelta(hours=cls.TOKEN_LIFETIME_HOURS)),
            original_email=user.email if next_email else None,
            next_email=next_email, current_confirmed=current_confirmed,
        )
        return plaintext

    @classmethod
    def validate(cls, token: str, *, for_update=False, change_user=None):
        """Validate a plaintext token. Returns the token object if valid."""
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        try:
            rows = cls.objects.select_related("user")
            if change_user is None:
                rows = rows.filter(next_email__isnull=True)
            else:
                rows = rows.filter(user=change_user, original_email=change_user.email, next_email__isnull=False)
            if for_update:
                rows = rows.select_for_update(of=("self",))
            obj = rows.get(token_hash=token_hash)
        except cls.DoesNotExist:
            return None
        if obj.used_at is not None:
            return None
        if obj.expires_at < timezone.now():
            return None
        return obj

    def consume(self) -> None:
        self.used_at = timezone.now()
        self.save(update_fields=["used_at"])
