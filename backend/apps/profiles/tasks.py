from celery import shared_task
from .lesson_insights import finalize_due


@shared_task(name="apps.profiles.finalize_lesson_insights")
def finalize_lesson_insights():
    return finalize_due()


@shared_task(name="apps.profiles.english_study_reminders")
def english_study_reminders():
    from .management.commands.english_study_reminders import process_reminders
    return process_reminders()
