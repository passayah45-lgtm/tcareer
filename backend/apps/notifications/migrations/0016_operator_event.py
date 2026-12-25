from django.db import migrations, models
from django.db.migrations.exceptions import IrreversibleError


def protect_event_history(apps, schema_editor):
    delivery = apps.get_model("notifications", "EmailDelivery")
    connection = schema_editor.connection
    if connection.vendor == "postgresql":
        # Keep writers out from the check through DROP COLUMN, or abort without waiting.
        table = schema_editor.quote_name(delivery._meta.db_table)
        schema_editor.execute(f"LOCK TABLE {table} IN ACCESS EXCLUSIVE MODE NOWAIT")
    if delivery._base_manager.using(connection.alias).filter(operator_event__isnull=False).exists():
        raise IrreversibleError("Operator events exist. Retain 0016 and roll back application code only.")


class Migration(migrations.Migration):
    dependencies = [("notifications", "0015_staff_invitation_type")]
    operations = [
        migrations.AddField(
            model_name="emaildelivery",
            name="operator_event",
            field=models.CharField(max_length=100, unique=True, null=True, editable=False),
        ),
        migrations.RunPython(migrations.RunPython.noop, reverse_code=protect_event_history),
    ]
