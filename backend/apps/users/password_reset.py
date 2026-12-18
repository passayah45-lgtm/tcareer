import hashlib
import secrets
from datetime import timedelta
from django.db import models, transaction
from django.utils import timezone
from common.models import BaseModel


def allows_email_reset(user):
    # Use the underlying classification: a temporary hold must not turn
    # an administrator into an ordinary email-recovery account.
    from common.permission_service import PRIVILEGED_PLATFORM_ROLES

    return user.is_active and not user.is_superuser and user.role not in PRIVILEGED_PLATFORM_ROLES


class PasswordResetToken(BaseModel):
    """
    Time-limited single-use token for password reset.

    We store a SHA-256 hash of the token, not the token itself.
    The plaintext token is sent in the email link and never stored.
    This prevents database breaches from exposing valid reset tokens.

    Token lifetime: 1 hour.
    Single use: used_at is set on consumption, subsequent uses are rejected.
    """

    user = models.ForeignKey(
        "users.User",
        on_delete=models.CASCADE,
        related_name="password_reset_tokens",
    )
    token_hash = models.CharField(max_length=64, unique=True, db_index=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    TOKEN_LIFETIME_HOURS = 1

    class Meta:
        db_table = "password_reset_tokens"
        default_permissions = ()

    def __str__(self):
        return f"Reset token for {self.user.email} (expires {self.expires_at})"

    @classmethod
    @transaction.atomic
    def create_for_user(cls, user) -> str | None:
        """
        Generate a new reset token for a user.
        Invalidates any existing unused tokens.
        Returns the plaintext token, or None when email recovery is not permitted.
        """
        from .models import User

        user = User.objects.select_for_update().filter(pk=user.pk).first()
        if user is None or not allows_email_reset(user):
            return None
        cls.objects.filter(user=user, used_at=None).delete()

        plaintext = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(plaintext.encode()).hexdigest()

        cls.objects.create(
            user=user,
            token_hash=token_hash,
            expires_at=timezone.now() + timedelta(hours=cls.TOKEN_LIFETIME_HOURS),
        )
        return plaintext

    @classmethod
    def validate(cls, token: str, *, for_update=False):
        """
        Validate a plaintext token.
        Returns the PasswordResetToken if valid, None otherwise.
        """
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        try:
            rows = cls.objects.select_related("user")
            if for_update:
                # Match the user-before-token lock order used by account changes.
                from .models import User

                owner = cls.objects.filter(token_hash=token_hash).values("user_id")
                if not User.objects.select_for_update().filter(pk__in=owner).first():
                    return None
                rows = rows.select_for_update(of=("self",))
            reset_token = rows.get(token_hash=token_hash)
        except cls.DoesNotExist:
            return None

        if reset_token.used_at is not None or not allows_email_reset(reset_token.user):
            return None

        if reset_token.expires_at < timezone.now():
            return None

        return reset_token

    def consume(self) -> None:
        """Mark the token as used. After this it cannot be used again."""
        self.used_at = timezone.now()
        self.save(update_fields=["used_at"])
