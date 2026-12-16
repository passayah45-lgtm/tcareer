import re
import time
from django.core.management.base import BaseCommand,CommandError
from apps.profiles import qa_timing
from apps.profiles.classroom_models import ClassroomActivity,LessonFinding


class Command(BaseCommand):
    def add_arguments(self,parser):
        parser.add_argument("pair")

    def handle(self,*args,pair,**kwargs):
        if not qa_timing.model() or not re.fullmatch(r"qa-suite[a-z0-9]+clock",pair):
            raise CommandError("Disposable normal-clock regression pair required.")
        for _ in range(24):
            finding=LessonFinding.objects.filter(booking__learner__email=f"student-{pair}@classroom.example.test",
                booking__review_clock__started_at__isnull=False).first()
            if finding:
                if (finding.outcome!="attended" or finding.original_seconds<1440 or
                        finding.booking.report_versions.exists() or finding.booking.homework.exists() or
                        finding.booking.attendance_reviews.exists() or ClassroomActivity.objects.filter(room__booking=finding.booking).exists()):
                    raise CommandError("The media-only lesson did not produce the expected independent result.")
                self.stdout.write("Media-only lesson finalized in PostgreSQL without a report request, activity or teacher confirmation.")
                return
            time.sleep(5)
        raise CommandError("The background finalizer did not finish within two minutes.")
