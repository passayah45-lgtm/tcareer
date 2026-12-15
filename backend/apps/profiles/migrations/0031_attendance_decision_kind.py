from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("profiles", "0030_teachingpage_background")]
    operations = [
        migrations.AddField(model_name="attendanceconfirmation", name="is_correction",
                            field=models.BooleanField(null=True, editable=False)),
        migrations.AddConstraint(model_name="attendanceconfirmation", constraint=models.UniqueConstraint(
            fields=["booking"], condition=models.Q(is_correction=True), name="one_teacher_attendance_correction")),
    ]

