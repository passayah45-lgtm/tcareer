from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .models import LearnerLanguageProfile


def learner_zone(user):
    name = LearnerLanguageProfile.objects.filter(user=user,language_id="en").values_list("timezone",flat=True).first()
    try:
        return ZoneInfo(name or "UTC")
    except (ValueError,ZoneInfoNotFoundError):
        return ZoneInfo("UTC")
