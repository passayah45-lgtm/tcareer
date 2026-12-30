from django.db import migrations, models
from django.db.migrations.exceptions import IrreversibleError


def preserve_history(apps, schema_editor):
    events = apps.get_model("notifications", "OwnerRegistrationEvent")
    if events.objects.using(schema_editor.connection.alias).exists():
        raise IrreversibleError("Preserve owner registration events; do not drop this table.")


class Migration(migrations.Migration):
    dependencies = [("notifications", "0017_founder_registration_choice")]
    operations = [
        migrations.CreateModel(
            name="OwnerRegistrationEvent",
            fields=[
                ("event", models.CharField(primary_key=True, serialize=False, max_length=64)),
                ("policy", models.CharField(max_length=64)),
                ("role", models.CharField(max_length=12)),
                ("occurred", models.DateTimeField()),
                ("consumed", models.BooleanField(default=False)),
            ],
            options={
                "constraints": [models.CheckConstraint(
                    condition=models.Q(role__in=("student", "instructor", "recruiter")), name="owner_event_role")],
                "indexes": [models.Index(fields=["policy", "occurred"], condition=models.Q(consumed=False),
                                         name="owner_pending_source")],
            },
        ),
        migrations.RunPython(migrations.RunPython.noop, preserve_history),
    ]
