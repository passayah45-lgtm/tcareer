import hashlib
import secrets


def digest(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def issue():
    raw=secrets.token_urlsafe(32)
    return raw,digest(raw)
