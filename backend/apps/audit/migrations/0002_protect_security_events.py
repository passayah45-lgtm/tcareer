from django.db import migrations


def install(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute("""
        CREATE FUNCTION protect_admin_audit() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'Audit history cannot be deleted';
            END IF;
            -- Account deletion may detach the nullable FK. The immutable actor
            -- reference on new administrative events remains in the payload.
            IF NEW.actor_id IS NULL AND OLD.actor_id IS NOT NULL
                AND (to_jsonb(NEW) - 'actor_id') = (to_jsonb(OLD) - 'actor_id') THEN
                RETURN NEW;
            END IF;
            IF OLD.metadata->>'security_version' = '2'
                OR (to_jsonb(NEW) - 'created_at') IS DISTINCT FROM (to_jsonb(OLD) - 'created_at') THEN
                RAISE EXCEPTION 'Audit evidence is immutable';
            END IF;
            RETURN NEW;
        END $$;
        CREATE TRIGGER guard_admin_audit BEFORE DELETE OR UPDATE ON audit_logs
            FOR EACH ROW EXECUTE FUNCTION protect_admin_audit();
    """)


def uninstall(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute("DROP TRIGGER guard_admin_audit ON audit_logs; DROP FUNCTION protect_admin_audit();")


class Migration(migrations.Migration):
    dependencies = [("audit", "0001_initial")]
    operations = [migrations.RunPython(install, uninstall)]
