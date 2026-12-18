from django.db import migrations, models
from django.db.migrations.exceptions import IrreversibleError
import django.db.models.deletion


def preserve_custody(apps, schema_editor):
    model = apps.get_model("users", "HeldEnrollment")
    db = schema_editor.connection
    if db.vendor == "postgresql":
        table = schema_editor.quote_name(model._meta.db_table)
        schema_editor.execute(f"LOCK TABLE {table} IN ACCESS EXCLUSIVE MODE NOWAIT")
    if model._base_manager.using(db.alias).exists():
        raise IrreversibleError("Retain the protected enrollment table during application rollback.")


class Migration(migrations.Migration):
    dependencies = [("users", "0014_private_learner_details")]
    operations = [
        migrations.CreateModel(
            name="HeldEnrollment",
            fields=[
                ("owner", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT,
                                              primary_key=True, related_name="+", serialize=False, to="users.user")),
                ("sealed", models.BinaryField(editable=False)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"db_table": "held_admin_enrollment", "default_permissions": ()},
        ),
        migrations.RunPython(migrations.RunPython.noop, reverse_code=preserve_custody),
    ]
