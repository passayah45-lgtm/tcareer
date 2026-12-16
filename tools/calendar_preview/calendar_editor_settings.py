"""Full application routes, exclusively for the disposable loopback calendar editor."""

from calendar_preview_settings import *  # noqa: F403,F401

ROOT_URLCONF = "config.urls"
CSRF_TRUSTED_ORIGINS = ["http://localhost:3442"]

import os
from pathlib import Path

FRONTEND_URL = "http://localhost:3442"
LESSON_EMAIL_CAPTURE_DIR = Path(os.environ["LOCALAPPDATA"]) / "TCareer-Calendar-Private" / "lesson-mail"
LESSON_EMAIL_CAPTURE_INLINE = True
ENGLISH_CHAT_LOCAL_PILOT = True
