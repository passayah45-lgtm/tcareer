"""Run only the lesson outbox sweep in the isolated preview (no external broker)."""
import time

import django
from django.conf import settings
from django.db import close_old_connections


def main():
    django.setup()
    from apps.notifications import lesson_capture
    from apps.notifications.lesson_receipts import recover

    if (settings.SETTINGS_MODULE != "calendar_editor_settings"
            or not lesson_capture.enabled()
            or settings.DATABASES["default"]["NAME"] != "tcareer_s3_calendar_preview"):
        raise RuntimeError("The isolated calendar capture environment is required.")
    while True:
        close_old_connections()
        recover()
        time.sleep(60)


if __name__ == "__main__":
    main()
