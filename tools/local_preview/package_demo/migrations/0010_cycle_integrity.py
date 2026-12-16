from django.db import migrations


TABLES=("learningagreement","planinstruction","lessoncycle")
GUARD="""
CREATE FUNCTION l10_cycle_match() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM package_demo_learningagreement a
        JOIN package_demo_planinstruction i ON i.agreement_id=a.id
        JOIN package_demo_revision r ON r.id=i.version_id AND r.offer_id=a.offer_id
        JOIN package_demo_purchase p ON p.version_id=r.id AND p.learner_id=a.learner_id
        WHERE a.id=NEW.agreement_id AND i.id=NEW.instruction_id AND p.id=NEW.purchase_id
        AND p.source='cycle' AND i.quantity=p.quantity AND p.total=r.unit*p.quantity
        AND r.monthly @> jsonb_build_array(p.quantity))
    THEN RAISE EXCEPTION 'Monthly terms do not match credit lot' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER match_lesson_cycle BEFORE INSERT ON package_demo_lessoncycle
FOR EACH ROW EXECUTE FUNCTION l10_cycle_match();
CREATE FUNCTION l10_cycle_decision() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (SELECT FROM package_demo_purchase WHERE id=NEW.purchase_id AND source='cycle')
       AND NOT EXISTS (SELECT FROM package_demo_lessoncycle WHERE purchase_id=NEW.purchase_id)
    THEN RAISE EXCEPTION 'Missing subscription cycle' USING ERRCODE='23514'; END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER match_monthly_confirmation BEFORE INSERT ON package_demo_confirmation
FOR EACH ROW EXECUTE FUNCTION l10_cycle_decision();
"""


class Migration(migrations.Migration):
    dependencies=[("package_demo","0009_learningagreement_lessoncycle_planinstruction_and_more")]
    operations=[migrations.RunSQL(GUARD+"".join(
        f"CREATE TRIGGER freeze_{t} BEFORE UPDATE OR DELETE ON package_demo_{t} FOR EACH ROW EXECUTE FUNCTION l10_frozen();"
        for t in TABLES), reverse_sql="".join(f"DROP TRIGGER freeze_{t} ON package_demo_{t};" for t in TABLES)+
        "DROP TRIGGER match_monthly_confirmation ON package_demo_confirmation; DROP FUNCTION l10_cycle_decision();"
        "DROP TRIGGER match_lesson_cycle ON package_demo_lessoncycle; DROP FUNCTION l10_cycle_match();")]
