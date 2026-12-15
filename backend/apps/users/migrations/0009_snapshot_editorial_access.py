"""One-time identification of pre-governance grants, not an ongoing import."""
from django.db import migrations
from django.db.models import Q


DEPARTMENTS = {
    "academic":"Academic","executive":"Executive administration","technology":"Technology",
    "data":"Data and analytics","finance":"Finance","operations":"Operations",
    "trust":"Trust, security and compliance","support":"Customer support",
    "career":"Career and partnerships","marketing":"Marketing and growth","hr":"Human resources",
}


def snapshot(apps, schema_editor):
    db=schema_editor.connection.alias
    dept=apps.get_model("users","StaffDepartment").objects.using(db)
    for code,name in DEPARTMENTS.items():
        dept.get_or_create(code=code, defaults={"name":name})
    appointments=apps.get_model("users","StaffAppointment").objects.using(db)
    audit=apps.get_model("audit","AuditLog").objects.using(db)
    users=apps.get_model("users","User").objects.using(db).filter(is_active=True,is_staff=True,is_superuser=False)
    for role,model,code in (("academic_author","academicitem","add_academicitem"),
                            ("academic_reviewer","englishresource","approve_english_resource"),
                            ("academic_publisher","academicitem","publish_academicitem")):
        perm=apps.get_model("auth","Permission").objects.using(db).filter(content_type__app_label="profiles",content_type__model=model,codename=code).first()
        if not perm:continue
        for uid in users.filter(Q(user_permissions=perm)|Q(groups__permissions=perm)).values_list("pk",flat=True).distinct().iterator():
            row,new=appointments.get_or_create(holder_id=uid,department_id="academic",role=role,source="legacy",pathway="",defaults={"state":"active"})
            if new:audit.create(action="staff.legacy_snapshot",target_type="StaffAppointment",target_id=str(row.pk),
                metadata={"department":"academic","role":role,"scope":"English","source":"existing Django grant"})


class Migration(migrations.Migration):
    dependencies=[("users","0008_staff_appointments"),("profiles","0034_academic_curricula_and_releases"),("audit","0001_initial")]
    operations=[migrations.RunPython(snapshot,migrations.RunPython.noop)]
