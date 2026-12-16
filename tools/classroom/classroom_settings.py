from config.settings.test import *  # noqa: F403,F401
import os

if DATABASES["default"]["NAME"] != "tcareer_classroom_dev" or DATABASES["default"]["HOST"] != "127.0.0.1":
    raise RuntimeError("A disposable loopback classroom database is required.")
DATABASES["default"]["TEST"] = {"NAME": "test_tcareer_classroom_dev"}
CLASSROOM_LOCAL = True
LOCAL_COURSE_LABELS = {
    "local-english-requests-qa-moveeducation": "Personal review edition",
    "local-english-requests-qa-moveeduauto": "Practice test edition",
}
ROOT_URLCONF = "qa_clock.local_urls"
LESSON_DEMO_USD_GNF = "9000"
LESSON_DEMO_RATE_DATE = "2026-12-01"
from pathlib import Path
import sys
_development = Path(os.environ.get("TCAREER_DEVELOPMENT_ROOT", "D:/T-Career-Development"))
_runtime = _development / "classroom-runtime" / "python"
_academic_samples = _development / "academic-demo-assets"
if _academic_samples.is_dir():
    STATICFILES_DIRS=[*globals().get("STATICFILES_DIRS",[]),_academic_samples]
if _runtime.is_dir():
    sys.path.append(str(_runtime))
CLASSROOM_FILES_ROOT = Path(os.environ["LOCALAPPDATA"]) / "TCareer-Classroom-Private" / "lesson-files"
INSTALLED_APPS = [*INSTALLED_APPS, "qa_clock"]
CLASSROOM_REVIEW_CLOCK = os.environ.get("TCAREER_LOCAL_QA_CLOCK") == "1"
CLASSROOM_REVIEW_WAIT_HOURS = int(os.environ.get("TCAREER_QA_WAIT_HOURS", "24"))
if not 1 <= CLASSROOM_REVIEW_WAIT_HOURS <= 48:
    raise RuntimeError("Local QA waiting time must be between 1 and 48 hours.")
CLASSROOM_SIGNAL_URL = "ws://localhost:7890"
CLASSROOM_SECRET = os.environ["CLASSROOM_SECRET"]
CLASSROOM_CONTROL = os.environ["CLASSROOM_CONTROL"]
CLASSROOM_EARLY_TEACHER = int(os.environ.get("CLASSROOM_EARLY_TEACHER", 10))
CLASSROOM_EARLY_LEARNER = int(os.environ.get("CLASSROOM_EARLY_LEARNER", 10))
CLASSROOM_GRACE = int(os.environ.get("CLASSROOM_GRACE", 5))
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "host.docker.internal", "testserver"]
CSRF_TRUSTED_ORIGINS = ["http://localhost:3457"]
FRONTEND_URL = CSRF_TRUSTED_ORIGINS[0]
