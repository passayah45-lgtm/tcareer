from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils.text import slugify

from apps.profiles.education_models import ProfessionalCategory

INITIAL = (
    "Job Interview English", "Business English", "Information Technology", "Data Science and Analytics",
    "Healthcare", "Mining and Geology", "Engineering", "Banking and Finance", "Tourism and Hospitality",
    "Aviation", "Education and Research", "Agriculture", "Logistics and Transportation",
    "Law and Public Administration", "Entrepreneurship",
)


class Command(BaseCommand):
    help = "Initialize shared professional subjects without publishing courses or changing administrator edits."

    @transaction.atomic
    def handle(self, **options):
        created = 0
        for position, name in enumerate(INITIAL, 1):
            key = slugify(name)
            if ProfessionalCategory.objects.filter(seed_key=key).exists():
                continue
            row, new = ProfessionalCategory.objects.get_or_create(name__iexact=name, defaults={
                "name": name, "seed_key": key, "position": position * 10,
                "industry": "" if name in ("Business English", "Job Interview English", "Entrepreneurship") else name,
            })
            if not new and row.seed_key is None:
                ProfessionalCategory.objects.filter(pk=row.pk, seed_key=None).update(seed_key=key)
            created += new
        self.stdout.write(f"{created} professional categories created; no courses published.")
