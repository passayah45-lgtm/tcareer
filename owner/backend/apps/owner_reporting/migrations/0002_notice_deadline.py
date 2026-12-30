"""Old events stay ineligible. Never synthesize an original event time."""
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("owner_reporting", "0001_initial")]
    operations = [
        migrations.AddField(
            model_name="registration", name="notice_deadline", field=models.DateTimeField(null=True),
        ),
        migrations.AddIndex(
            model_name="registration",
            index=models.Index(fields=["policy", "consent", "notice_deadline"],
                               condition=models.Q(reserved=False, notice_deadline__isnull=False),
                               name="owner_notice_due"),
        ),
    ]
