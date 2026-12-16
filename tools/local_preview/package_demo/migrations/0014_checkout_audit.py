from django.db import migrations


class Migration(migrations.Migration):
    dependencies=[("package_demo","0013_checkoutabandonment_checkoutreceipt")]
    operations=[migrations.RunSQL("""
        CREATE TRIGGER freeze_checkout_receipt BEFORE UPDATE OR DELETE ON package_demo_checkoutreceipt
            FOR EACH ROW EXECUTE FUNCTION l10_frozen();
        CREATE TRIGGER freeze_checkout_abandonment BEFORE UPDATE OR DELETE ON package_demo_checkoutabandonment
            FOR EACH ROW EXECUTE FUNCTION l10_frozen();
        CREATE FUNCTION l10_checkout_close_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE target uuid;
        BEGIN
            IF TG_TABLE_NAME='package_demo_checkoutabandonment' THEN
                target:=NEW.agreement_id;
            ELSE
                SELECT agreement_id INTO target FROM package_demo_lessoncycle WHERE purchase_id=NEW.purchase_id;
                IF target IS NULL THEN RETURN NEW; END IF;
            END IF;
            PERFORM 1 FROM package_demo_learningagreement WHERE id=target FOR UPDATE;
            IF TG_TABLE_NAME='package_demo_checkoutabandonment' THEN
                IF EXISTS(SELECT FROM package_demo_lessoncycle c JOIN package_demo_confirmation d
                   ON c.purchase_id=d.purchase_id WHERE c.agreement_id=target)
                THEN RAISE EXCEPTION 'Decided checkout cannot be abandoned' USING ERRCODE='23514'; END IF;
            ELSIF EXISTS(SELECT FROM package_demo_checkoutabandonment x WHERE x.agreement_id=target)
                THEN RAISE EXCEPTION 'Abandoned checkout cannot be confirmed' USING ERRCODE='23514';
            END IF;
            RETURN NEW;
        END $$;
        CREATE TRIGGER guard_checkout_end BEFORE INSERT ON package_demo_checkoutabandonment
            FOR EACH ROW EXECUTE FUNCTION l10_checkout_close_guard();
        CREATE TRIGGER guard_checkout_decision BEFORE INSERT ON package_demo_confirmation
            FOR EACH ROW EXECUTE FUNCTION l10_checkout_close_guard();
        ""","""
        DROP TRIGGER guard_checkout_decision ON package_demo_confirmation;
        DROP TRIGGER guard_checkout_end ON package_demo_checkoutabandonment;
        DROP FUNCTION l10_checkout_close_guard();
        DROP TRIGGER freeze_checkout_abandonment ON package_demo_checkoutabandonment;
        DROP TRIGGER freeze_checkout_receipt ON package_demo_checkoutreceipt;
        """)]
