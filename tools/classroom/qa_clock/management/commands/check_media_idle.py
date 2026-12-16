"""Read-only local preflight. A waiting QA invitation is not a running lesson."""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone
from apps.profiles.classroom import dashboard_timeline, scheduled
from apps.profiles.classroom_models import Classroom, ClassroomLease


class Command(BaseCommand):
    def handle(self, **options):
        if (not settings.CLASSROOM_LOCAL or not settings.CLASSROOM_REVIEW_CLOCK
                or connection.settings_dict["NAME"] != "tcareer_classroom_dev"):
            raise CommandError("Local QA clock and guarded database are required.")
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            now=timezone.now()
            live=dashboard_timeline(scheduled().filter(status="confirmed"),None,None,now).filter(
                active_from__lte=now,active_until__gt=now)
            clocks=live.count()
            rooms=Classroom.objects.filter(booking__in=live,closed=False).count()
            leases=ClassroomLease.objects.filter(revoked=False,auth_until__gt=now).count()
        self.stdout.write(f"{now.isoformat()} active_lesson_clocks={clocks} active_classrooms={rooms} unexpired_leases={leases}")
        if clocks or rooms or leases:
            raise CommandError("Postpone media maintenance.")
