from django.db import migrations


PRESERVE_HISTORY="""
    LOCK TABLE package_demo_revision IN SHARE ROW EXCLUSIVE MODE;
    DO $$ BEGIN IF EXISTS (SELECT 1 FROM package_demo_revision)
    THEN RAISE EXCEPTION 'Preserve package history: rollback refused'; END IF; END $$;
"""


class Migration(migrations.Migration):
    dependencies=[("package_demo","0006_change_urgent")]
    operations=[migrations.RunSQL("""
        CREATE FUNCTION tc_demo_schedule_contract() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE s profiles_lessonschedule%ROWTYPE;
        BEGIN
          IF NEW.kind <> 'regular_demo' THEN RETURN NULL; END IF;
          SELECT * INTO STRICT s FROM profiles_lessonschedule WHERE id=NEW.id;
          IF NOT EXISTS (
            SELECT 1 FROM package_demo_movement m
            JOIN package_demo_purchase p ON p.id=m.purchase_id
            JOIN package_demo_revision v ON v.id=p.version_id
            JOIN profiles_instructorprofile i ON i.user_id=v.actor_id
            WHERE m.schedule_id=s.id AND m.kind='reserve' AND p.learner_id=s.learner_id
              AND i.id=s.instructor_id AND s.finishes-s.begins=make_interval(mins=>v.minutes::int)
          ) OR NOT EXISTS (
            SELECT 1 FROM package_demo_change c WHERE c.schedule_id=s.id
            AND ((c.kind='confirmed' AND c.before=s.begins) OR (c.kind='accept' AND c.after=s.begins))
          ) OR (s.status='completed' AND NOT EXISTS (
            SELECT 1 FROM package_demo_movement WHERE schedule_id=s.id AND kind='consume'
          )) OR (s.status='cancelled' AND NOT EXISTS (
            SELECT 1 FROM package_demo_change WHERE schedule_id=s.id AND kind='cancel'
          )) OR s.status NOT IN ('confirmed','cancelled','completed') THEN
            RAISE EXCEPTION 'Regular lesson must match its reservation and decision' USING ERRCODE='23514';
          END IF;
          IF TG_OP='UPDATE' AND (OLD.status<>'confirmed' AND OLD IS DISTINCT FROM NEW
               OR OLD.id<>NEW.id OR OLD.kind<>NEW.kind OR OLD.learner_id<>NEW.learner_id
               OR OLD.instructor_id<>NEW.instructor_id) THEN
            RAISE EXCEPTION 'Historical regular lesson is immutable' USING ERRCODE='23514';
          END IF;
          RETURN NULL;
        END $$;
        CREATE CONSTRAINT TRIGGER tc_demo_schedule_integrity AFTER INSERT OR UPDATE
        ON profiles_lessonschedule DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
        EXECUTE FUNCTION tc_demo_schedule_contract();
    """,PRESERVE_HISTORY+"DROP TRIGGER tc_demo_schedule_integrity ON profiles_lessonschedule; DROP FUNCTION tc_demo_schedule_contract();")]
