"""Read-only approval for registration notices. Never a login or recovery proof."""
import os
import re
import stat
from uuid import UUID

import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from django.conf import settings


ISSUER = "tcareer:registration-receipts:v1"
AUDIENCE = "https://tcareerjobs.com/platform/dashboard/registration-emails"
RECEIPT = "/run/secrets/tcareer-registration.jwt"


def separate_destination():
    # An incomplete configuration must not redirect registrations to the login inbox.
    return bool(settings.FOUNDER_REGISTRATION_VERIFY_KEY or settings.FOUNDER_REGISTRATION_GRANT_ID)


def read_receipt():
    # Reopen on each check so revocation also affects long-lived workers.
    if os.name != "posix":
        return None
    fd = os.open(RECEIPT, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o337
                or info.st_nlink != 1 or not 0 < info.st_size <= 4096):
            return None
        data = stream.read(4097)
        return data.strip() if len(data) == info.st_size else None


def verified_destination():
    """Return the pinned owner and exact mailbox, or nothing. Never log claims."""
    key = settings.FOUNDER_REGISTRATION_VERIFY_KEY
    grant = settings.FOUNDER_REGISTRATION_GRANT_ID
    if not isinstance(key, str) or not re.fullmatch("[0-9a-f]{64}", key) or not isinstance(grant, str):
        return None
    try:
        if str(UUID(grant)) != grant:
            return None
        token = read_receipt()
        if not token:
            return None
        claims = jwt.decode(
            token, Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)), algorithms=["EdDSA"],
            issuer=ISSUER, audience=AUDIENCE,
            options={"strict_aud": True, "require": ["sub", "jti", "iat", "exp", "email"]},
        )
        issued, expires = claims["iat"], claims["exp"]
        if (claims["jti"] != grant or claims.get("mailbox_verified") is not True
                or claims.get("registration_approved") is not True
                or type(issued) is not int or type(expires) is not int
                or not 0 < expires - issued <= 30 * 86400):
            return None
        owner = UUID(claims["sub"])
        email = claims["email"]
        if (str(owner) != claims["sub"] or not isinstance(email, str)
                or not re.fullmatch(r"[a-z0-9]{6,30}@gmail\.com", email)):
            return None
        return owner, email, grant
    except (OSError, jwt.InvalidTokenError, ValueError, TypeError, AttributeError, OverflowError):
        return None
