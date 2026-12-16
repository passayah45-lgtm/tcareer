from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from datetime import timedelta
from apps.profiles.booking_models import TrialBooking
from apps.profiles.classroom_models import ClassroomAttachment
from apps.profiles.lesson_files import expire, storage


class Command(BaseCommand):
    help = "Expire abandoned lesson uploads only. Published files are never removed."

    def handle(self, **options):
        ids=ClassroomAttachment.objects.filter(message=None,created_at__lt=timezone.now()-timedelta(hours=2)).order_by().values_list("room__booking_id",flat=True).distinct()
        fs=storage()
        for booking in ids.iterator():
            with transaction.atomic():
                TrialBooking.objects.select_for_update().get(pk=booking)
                expire(booking,fs)
