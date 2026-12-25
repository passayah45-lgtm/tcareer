from django.conf import settings
from django.db import migrations, models
from django.db.migrations.exceptions import IrreversibleError


def protect_choices(apps, schema_editor):
    model = apps.get_model("notifications", "FounderRegistrationChoice")
    if schema_editor.connection.vendor == "postgresql":
        table = schema_editor.quote_name(model._meta.db_table)
        schema_editor.execute(f"LOCK TABLE {table} IN ACCESS EXCLUSIVE MODE NOWAIT")
    if model.objects.using(schema_editor.connection.alias).exists():
        raise IrreversibleError("Retain registration choices. Use a preference-aware fallback.")


class Migration(migrations.Migration):
    dependencies = [
        ("notifications", "0016_operator_event"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(
            name="FounderRegistrationChoice",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("role", models.CharField(max_length=16)),
                ("enabled", models.BooleanField(default=False)),
                ("scope", models.CharField(max_length=64, editable=False)),
                ("revision", models.UUIDField(editable=False)),
                ("owner", models.ForeignKey(on_delete=models.PROTECT, to=settings.AUTH_USER_MODEL)),
            ],
            options={"constraints": [
                models.UniqueConstraint(fields=["owner", "role"], name="unique_founder_registration_role"),
                models.CheckConstraint(condition=models.Q(role__in=["student", "instructor", "recruiter"]),
                                       name="founder_registration_role"),
            ]},
        ),
        migrations.RunPython(migrations.RunPython.noop, reverse_code=protect_choices),
    ]
