from django.db import migrations


TABLES = ("revision","publication","purchase","confirmation","movement")
CREATE = """
CREATE FUNCTION l10_frozen() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Synthetic commercial records are append-only' USING ERRCODE='23514';
END $$;
CREATE FUNCTION l10_allocation_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM package_demo_purchase p JOIN package_demo_confirmation c
        ON c.purchase_id=p.id WHERE p.id=NEW.purchase_id AND c.accepted AND NEW.units=p.quantity)
    THEN RAISE EXCEPTION 'Allocation requires the exact confirmed purchase quantity' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER l10_match_allocation BEFORE INSERT ON package_demo_movement
FOR EACH ROW EXECUTE FUNCTION l10_allocation_guard();
""" + "".join(f"CREATE TRIGGER freeze_{t} BEFORE UPDATE OR DELETE ON package_demo_{t} "
              "FOR EACH ROW EXECUTE FUNCTION l10_frozen();" for t in TABLES)
DROP = "".join(f"DROP TRIGGER freeze_{t} ON package_demo_{t};" for t in TABLES) + """
DROP TRIGGER l10_match_allocation ON package_demo_movement;
DROP FUNCTION l10_allocation_guard();
DROP FUNCTION l10_frozen();
"""


class Migration(migrations.Migration):
    dependencies=[("package_demo","0001_initial")]
    operations=[migrations.RunSQL(CREATE,DROP)]
