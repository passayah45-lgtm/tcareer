from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("profiles", "0029_lessonhomework_homeworkfile_homeworkevent")]
    operations = [
        migrations.AddField(
            model_name="teachingpage", name="background",
            field=models.CharField(max_length=8, default="white", db_default="white"),
        ),
    ]
