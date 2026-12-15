from django.db import migrations


class Migration(migrations.Migration):
    dependencies=[("package_demo","0010_cycle_integrity")]
    operations=[migrations.RunSQL("""
        CREATE FUNCTION l10_instruction_mandate() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF NOT EXISTS (SELECT FROM package_demo_learningagreement a
                JOIN package_demo_revision r ON r.offer_id=a.offer_id
                WHERE a.id=NEW.agreement_id AND r.id=NEW.version_id)
                OR EXISTS (SELECT FROM package_demo_planinstruction old
                  JOIN package_demo_revision prior ON prior.id=old.version_id
                  JOIN package_demo_revision next ON next.id=NEW.version_id
                  WHERE old.agreement_id=NEW.agreement_id
                  AND (prior.actor_id,prior.language) IS DISTINCT FROM (next.actor_id,next.language))
            THEN RAISE EXCEPTION 'Original teacher and language mandate required' USING ERRCODE='23514';
            END IF;
            RETURN NEW;
        END $$;
        CREATE TRIGGER match_instruction_mandate BEFORE INSERT ON package_demo_planinstruction
        FOR EACH ROW EXECUTE FUNCTION l10_instruction_mandate();
        ""","DROP TRIGGER match_instruction_mandate ON package_demo_planinstruction; DROP FUNCTION l10_instruction_mandate();")]
