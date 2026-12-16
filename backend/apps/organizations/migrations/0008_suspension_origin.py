from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("organizations", "0007_dataexportjob_file_deleted_at_and_more")]
    operations = [
        migrations.AddField(
            model_name="organization",
            name="suspension_origin",
            field=models.CharField(blank=True, default="", editable=False, max_length=20),
        ),
    ]
