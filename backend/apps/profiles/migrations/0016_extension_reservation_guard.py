from django.db import migrations


def guard(extra=False):
    keys="'status','version','updated_at','scheduled_start','scheduled_end'"
    if extra:
        keys+=",'extra_from','extra_until'"
    consent="""
        IF (NEW.extra_from,NEW.extra_until) IS DISTINCT FROM (OLD.extra_from,OLD.extra_until) THEN
          IF NEW.extra_until IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM profiles_lessonextension x JOIN profiles_classroom r ON r.id=x.room_id
            WHERE r.booking_id=NEW.id AND NOT r.closed AND x.status='accepted'
              AND r.start=coalesce(NEW.scheduled_start,NEW.start) AND r.end=coalesce(NEW.scheduled_end,NEW.end)
              AND x.original_end=NEW.extra_from AND x.proposed_end=NEW.extra_until
          ) THEN RAISE EXCEPTION 'Missing extension agreement' USING ERRCODE='23514'; END IF;
          IF NEW.extra_until IS NULL AND NEW.status='confirmed' AND
              (NEW.scheduled_start,NEW.scheduled_end) IS NOT DISTINCT FROM (OLD.scheduled_start,OLD.scheduled_end)
          THEN RAISE EXCEPTION 'Reservation still active' USING ERRCODE='23514'; END IF;
        END IF;
    """ if extra else ""
    return f"""CREATE OR REPLACE FUNCTION tcareer_trial_immutable_terms() RETURNS trigger LANGUAGE plpgsql AS $$
      BEGIN
        IF (to_jsonb(NEW) - ARRAY[{keys}]) IS DISTINCT FROM (to_jsonb(OLD) - ARRAY[{keys}]) THEN
          RAISE EXCEPTION 'Confirmed trial terms are immutable' USING ERRCODE='23514';
        END IF;
        {consent}
        RETURN NEW;
      END; $$;"""


class Migration(migrations.Migration):
    dependencies=[("profiles","0015_controlled_lesson_extensions")]
    operations=[migrations.RunSQL(guard(True),guard())]
