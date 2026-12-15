from django.db import migrations


class Migration(migrations.Migration):
    dependencies=[("package_demo","0011_instruction_mandate")]
    operations=[migrations.RunSQL("""
        CREATE OR REPLACE FUNCTION l10_instruction_mandate() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF NOT EXISTS (SELECT FROM package_demo_learningagreement a
                JOIN package_demo_revision r ON r.offer_id=a.offer_id
                WHERE a.id=NEW.agreement_id AND r.id=NEW.version_id)
                OR EXISTS (SELECT FROM package_demo_planinstruction pi
                  JOIN package_demo_revision initial_terms ON initial_terms.id=pi.version_id
                  JOIN package_demo_revision proposed_terms ON proposed_terms.id=NEW.version_id
                  WHERE pi.agreement_id=NEW.agreement_id
                  AND (initial_terms.actor_id,initial_terms.language)
                      IS DISTINCT FROM (proposed_terms.actor_id,proposed_terms.language))
            THEN RAISE EXCEPTION 'Original teacher and language mandate required' USING ERRCODE='23514';
            END IF;
            RETURN NEW;
        END $$;
        """,migrations.RunSQL.noop)]
