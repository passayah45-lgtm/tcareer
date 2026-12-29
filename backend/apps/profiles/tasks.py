from celery import shared_task
from .lesson_insights import finalize_due


@shared_task(name="apps.profiles.finalize_lesson_insights")
def finalize_lesson_insights():
    return finalize_due()


@shared_task(name="apps.profiles.english_study_reminders")
def english_study_reminders():
    from .management.commands.english_study_reminders import process_reminders
    return process_reminders()


@shared_task(name="apps.profiles.english_trial_reminders")
def english_trial_reminders():
    from django.conf import settings

    if not settings.ENGLISH_TRIAL_REMINDERS_ENABLED:
        return 0
    from .trial_reminders import remind_due

    return remind_due()
