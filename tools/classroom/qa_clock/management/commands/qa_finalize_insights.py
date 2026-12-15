"""Local-only polling adapter when the isolated review stack has no Celery broker."""
import logging
import time
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections
from apps.profiles import qa_timing
from apps.profiles.lesson_insights import finalize_due


class Command(BaseCommand):
    def add_arguments(self,parser):
        parser.add_argument("--watch",action="store_true")

    def handle(self,*args,watch=False,**options):
        if not qa_timing.model():
            raise CommandError("This command requires the isolated classroom database.")
        while True:
            try:
                close_old_connections()
                count=finalize_due()
            except Exception:
                if not watch: raise
                logging.getLogger(__name__).exception("Local lesson finalization will retry")
            else:
                if not watch:
                    self.stdout.write(f"Finalized {count} QA lesson(s).")
                    return
            time.sleep(30)
