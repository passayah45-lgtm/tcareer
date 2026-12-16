from django.db import migrations


INSTALL="""
CREATE TABLE l10_funding_fence (
    learner_id uuid NOT NULL, teacher_id uuid NOT NULL, offer_id uuid NOT NULL, language varchar(32) NOT NULL,
    PRIMARY KEY (learner_id,teacher_id,offer_id,language)
);
CREATE VIEW l10_funded_periods AS
SELECT c.id AS cycle_id,c.agreement_id,p.learner_id,r.actor_id AS teacher_id,r.offer_id,r.language,c.begins,c.ends
FROM package_demo_lessoncycle c JOIN package_demo_purchase p ON p.id=c.purchase_id
JOIN package_demo_revision r ON r.id=p.version_id
JOIN package_demo_confirmation d ON d.purchase_id=p.id WHERE d.accepted;
CREATE VIEW l10_historical_overlap_review AS
SELECT a.cycle_id AS first_cycle,b.cycle_id AS second_cycle FROM l10_funded_periods a
JOIN l10_funded_periods b USING (learner_id,teacher_id,offer_id,language)
WHERE a.cycle_id<b.cycle_id AND a.begins<b.ends AND b.begins<a.ends;
CREATE FUNCTION l10_check_funded_period() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE lot record;
BEGIN
    IF NOT NEW.accepted THEN RETURN NEW; END IF;
    SELECT c.id,c.begins,c.ends,p.learner_id,r.actor_id,r.offer_id,r.language INTO lot
    FROM package_demo_lessoncycle c JOIN package_demo_purchase p ON p.id=c.purchase_id
    JOIN package_demo_revision r ON r.id=p.version_id WHERE p.id=NEW.purchase_id;
    IF NOT FOUND THEN RETURN NEW; END IF;
    -- The update serializes concurrent writers, including the first funding in a scope.
    INSERT INTO l10_funding_fence VALUES(lot.learner_id,lot.actor_id,lot.offer_id,lot.language)
    ON CONFLICT (learner_id,teacher_id,offer_id,language) DO UPDATE SET language=EXCLUDED.language;
    IF EXISTS(SELECT FROM l10_funded_periods f WHERE f.learner_id=lot.learner_id AND f.teacher_id=lot.actor_id
        AND f.offer_id=lot.offer_id AND f.language=lot.language AND f.begins<lot.ends AND f.ends>lot.begins)
    THEN RAISE EXCEPTION 'A funded subscription already covers this period'
        USING ERRCODE='23P01',CONSTRAINT='l10_one_funded_period'; END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER l10_guard_funded_period BEFORE INSERT ON package_demo_confirmation
FOR EACH ROW EXECUTE FUNCTION l10_check_funded_period();
"""


class Migration(migrations.Migration):
    dependencies=[("package_demo","0014_checkout_audit")]
    operations=[migrations.RunSQL(INSTALL,"""
        DROP TRIGGER l10_guard_funded_period ON package_demo_confirmation;
        DROP FUNCTION l10_check_funded_period();
        DROP VIEW l10_historical_overlap_review;
        DROP VIEW l10_funded_periods;
        DROP TABLE l10_funding_fence;
        """)]
