"""Repair the new demo-only trigger without rolling back protected fixture data."""
from importlib import import_module
from django.db import migrations

previous=import_module("package_demo.migrations.0007_schedule_reservation_contract")
function=previous.Migration.operations[0].sql.split("CREATE CONSTRAINT TRIGGER",1)[0]
corrected=function.replace("CREATE FUNCTION","CREATE OR REPLACE FUNCTION",1).replace(
    "JOIN profiles_instructorprofile ","JOIN instructor_profiles ")


class Migration(migrations.Migration):
    dependencies=[("package_demo","0007_schedule_reservation_contract")]
    operations=[migrations.RunSQL(corrected,previous.PRESERVE_HISTORY)]
