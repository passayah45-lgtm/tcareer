from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("notifications", "0015_staff_invitation_type")]
    operations = [
        migrations.AddField(
            model_name="emaildelivery",
            name="operator_event",
            field=models.CharField(max_length=100, unique=True, null=True, editable=False),
        ),
    ]
