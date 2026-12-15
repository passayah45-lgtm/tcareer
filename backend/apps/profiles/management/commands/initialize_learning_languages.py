"""Bootstrap only missing catalogue records. Existing language and programme settings win."""
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.geo.models import Language
from apps.profiles.education_models import LearningLanguage, ProficiencyFramework
from apps.profiles.english_specialties import LEVELS

INITIAL = [
    ("en", "English", "English", "Latin"),
    ("fr", "French", "Français", "Latin"),
    ("es", "Spanish", "Español", "Latin"),
    ("zh-CN", "Mandarin Chinese", "普通话", "Simplified Han"),
    ("ar", "Arabic", "العربية", "Arabic"),
    ("hi", "Hindi", "हिन्दी", "Devanagari"),
    ("de", "German", "Deutsch", "Latin"),
    ("pt-BR", "Portuguese", "Português", "Latin"),
    ("ja", "Japanese", "日本語", "Kanji and kana"),
    ("ko", "Korean", "한국어", "Hangul"),
    ("ru", "Russian", "Русский", "Cyrillic"),
]


class Command(BaseCommand):
    @transaction.atomic
    def handle(self, **options):
        cefr, _ = ProficiencyFramework.objects.get_or_create(name="CEFR", defaults={"levels": LEVELS})
        count = 0
        for position, (code, name, native, script) in enumerate(INITIAL):
            aliases = {"zh-CN": ["cmn", "zh"], "pt-BR": ["pt"]}.get(code, [])
            language = Language.objects.filter(code__iexact=code).first()
            if not language:
                language = Language.objects.filter(code__in=aliases).first()
            if not language:
                language = Language.objects.create(code=code, name_en=name, name_local=native,
                                                   direction="rtl" if code == "ar" else "ltr")
            _, created = LearningLanguage.objects.get_or_create(language=language, defaults={
                "display_name": name if code == "zh-CN" else language.name_en,
                "native_name": native if code == "zh-CN" else language.name_local,
                "direction": language.direction, "script": script, "position": position,
                "framework": cefr if code == "en" else None,
                "state": "published" if code == "en" else "preparation",
            })
            count += created
        self.stdout.write(f"Added {count} learning languages.")
