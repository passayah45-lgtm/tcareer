"""Local-only RFC 822 sink. A replay after capture but before DB acknowledgement is safe."""

import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from django.conf import settings
from django.core.mail import EmailMultiAlternatives


def enabled():
    return settings.DEPLOY_ENVIRONMENT in ("development", "test", "local") and bool(
        getattr(settings, "LESSON_EMAIL_CAPTURE_DIR", None)
    )


def capture(delivery):
    if not enabled():
        raise RuntimeError("Local lesson capture is not configured.")
    folder = Path(settings.LESSON_EMAIL_CAPTURE_DIR)
    folder.mkdir(mode=0o700, exist_ok=True, parents=True)
    destination = folder / (str(delivery.pk) + ".eml")
    message = EmailMultiAlternatives(
        delivery.subject, delivery.body, settings.DEFAULT_FROM_EMAIL, [delivery.recipient_email]
    )
    message.attach_alternative(delivery.body_html, "text/html")
    data = message.message().as_bytes()
    with NamedTemporaryFile(dir=folder, delete=False) as temp:
        path = Path(temp.name)
    try:
        with path.open("wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        try:
            os.link(path, destination)
        except FileExistsError:
            pass
    finally:
        path.unlink(missing_ok=True)
    return "local-capture:" + str(delivery.pk)
