import time
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from apps.users.services import _google_keys


@pytest.fixture(scope="session")
def signing_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def google_token(monkeypatch, settings, signing_key):
    # Substitute only Google's public key discovery, not token validation.
    monkeypatch.setattr(_google_keys, "get_signing_key_from_jwt",
                        lambda _: SimpleNamespace(key=signing_key.public_key()))

    def sign(**claims):
        now = int(time.time())
        payload = {
            "iss": "https://accounts.google.com", "aud": settings.GOOGLE_OAUTH_CLIENT_ID,
            "sub": "12345", "iat": now, "exp": now + 300,
            "email": "google@example.com", "name": "Google User", "hd": "example.com",
            "picture": "https://lh3.googleusercontent.com/photo", "email_verified": "true",
            **claims,
        }
        return jwt.encode(payload, signing_key, algorithm="RS256", headers={"kid": "test"})

    return sign
