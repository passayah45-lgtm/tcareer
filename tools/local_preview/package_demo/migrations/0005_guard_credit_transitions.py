from django.db import migrations
from importlib import import_module

ALLOCATION=import_module("package_demo.migrations.0002_frozen_terms").CREATE.split(
    "CREATE FUNCTION l10_allocation_guard()",1)[1].split("CREATE TRIGGER l10_match_allocation",1)[0]
SQL="""
CREATE OR REPLACE FUNCTION l10_allocation_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE remaining integer;
BEGIN
 PERFORM id FROM package_demo_purchase WHERE id=NEW.purchase_id FOR UPDATE;
 IF NOT EXISTS(SELECT 1 FROM package_demo_confirmation WHERE purchase_id=NEW.purchase_id AND accepted)
 THEN RAISE EXCEPTION 'Missing confirmed purchase' USING ERRCODE='23514'; END IF;
 IF NEW.kind='allocation' THEN
   IF NOT EXISTS(SELECT 1 FROM package_demo_purchase WHERE id=NEW.purchase_id AND quantity=NEW.units)
   THEN RAISE EXCEPTION 'Incorrect allocation' USING ERRCODE='23514'; END IF;
 ELSIF NEW.kind='reserve' THEN
   SELECT COALESCE(sum(CASE WHEN kind IN ('allocation','release') THEN units WHEN kind='reserve' THEN -units ELSE 0 END),0)
     INTO remaining FROM package_demo_movement WHERE purchase_id=NEW.purchase_id;
   IF remaining<1 OR NOT EXISTS(SELECT 1 FROM profiles_lessonschedule s JOIN package_demo_purchase p
     ON p.learner_id=s.learner_id JOIN package_demo_revision r ON p.version_id=r.id
     JOIN profiles_languageteachingoffer o ON o.id=r.offer_id AND o.instructor_id=s.instructor_id
     WHERE s.id=NEW.schedule_id AND s.kind='regular_demo' AND s.status='confirmed' AND p.id=NEW.purchase_id
       AND o.language_id=r.language AND s.finishes-s.begins=make_interval(mins=>r.minutes::int))
   THEN RAISE EXCEPTION 'Incorrect reservation' USING ERRCODE='23514'; END IF;
 ELSE
   IF NOT EXISTS(SELECT 1 FROM package_demo_movement r JOIN profiles_lessonschedule s ON s.id=r.schedule_id
    WHERE r.purchase_id=NEW.purchase_id AND r.schedule_id=NEW.schedule_id AND r.kind='reserve' AND
    ((NEW.kind='release' AND s.status='cancelled') OR (NEW.kind='consume' AND s.status='completed'
       AND EXISTS(SELECT 1 FROM package_demo_delivery d WHERE d.reservation_id=r.id))))
   THEN RAISE EXCEPTION 'Unmatched credit decision' USING ERRCODE='23514'; END IF;
 END IF; RETURN NEW;
END $$;
CREATE TRIGGER freeze_delivery BEFORE UPDATE OR DELETE ON package_demo_delivery FOR EACH ROW EXECUTE FUNCTION l10_frozen();
CREATE TRIGGER freeze_change BEFORE UPDATE OR DELETE ON package_demo_change FOR EACH ROW EXECUTE FUNCTION l10_frozen();"""


class Migration(migrations.Migration):
    dependencies=[("package_demo","0004_change_delivery_remove_movement_demo_movement_shape_and_more")]
    operations=[migrations.RunSQL(SQL,"DROP TRIGGER freeze_change ON package_demo_change; DROP TRIGGER freeze_delivery ON package_demo_delivery; CREATE OR REPLACE FUNCTION l10_allocation_guard()"+ALLOCATION)]
