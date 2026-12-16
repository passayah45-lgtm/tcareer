from importlib import import_module
from django.db import migrations

prior = import_module("apps.profiles.migrations.0016_extension_reservation_guard").guard(True)
corrected = prior.replace("coalesce(NEW.scheduled_start,NEW.start)", "coalesce(NEW.scheduled_start,(to_jsonb(NEW)->>'start')::timestamptz)").replace(
    "coalesce(NEW.scheduled_end,NEW.end)", "coalesce(NEW.scheduled_end,(to_jsonb(NEW)->>'end')::timestamptz)")


class Migration(migrations.Migration):
    dependencies=[("profiles","0016_extension_reservation_guard")]
    operations=[migrations.RunSQL(corrected,prior)]
