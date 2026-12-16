"""Forward, reverse and reapply only on a new synthetic loopback database."""
from datetime import timedelta
import os
from pathlib import Path
from uuid import uuid4

import learning_gate as seed
import portable_role_gate as qa


def main():
    assert Path(os.environ["TCAREER_EVIDENCE_DIR"]).resolve().is_relative_to(qa.BASE.parent/"evidence")
    database="l10_rehearse_"+uuid4().hex[:12]
    seed.create_database(database)
    seed.configure(database)
    from django.core.management import call_command
    from django.db import DatabaseError,connection
    from django.utils import timezone
    from apps.geo.models import Currency,Language
    from apps.profiles.models import InstructorProfile,LanguageTeachingOffer
    from apps.profiles.booking_models import TrialBooking
    from apps.profiles.shared_schedule import LessonSchedule
    from apps.users.models import User
    def migrate(target):
        call_command("migrate","profiles",target,interactive=False,verbosity=0)
    call_command("migrate",interactive=False,verbosity=0)
    migrate("0039")
    teacher=User.objects.create_user("teacher@rehearsal.example.test",role="instructor")
    learner=User.objects.create_user("learner@rehearsal.example.test",role="student")
    inst,_=InstructorProfile.objects.get_or_create(user=teacher)
    lang,_=Language.objects.get_or_create(code="en",defaults={"name_en":"English"})
    usd,_=Currency.objects.get_or_create(code="USD",defaults={"name":"US Dollar"})
    offer=LanguageTeachingOffer.objects.create(instructor=inst,language=lang,currency=usd,
        display_name="Demo",experience_years=1,levels=["A2"],specializations=["general"],
        trial_minutes=30,price=0,timezone="UTC")
    start=timezone.now()
    for i,status in enumerate(["confirmed","completed","cancelled"]):
        a=start+timedelta(days=i)
        TrialBooking.objects.create(instructor=inst,learner=learner,offer=offer,currency=usd.pk,
            teacher_name="Demo",minutes=30,price=0,offer_revision=offer.revision,
            teacher_timezone="UTC",learner_timezone="UTC",start=a,end=a+timedelta(minutes=30),status=status)
    def snapshot():
        return list(TrialBooking.objects.order_by("id").values())
    original=snapshot()
    for stage in ["backfill","reapply"]:
        migrate("0042")
        assert snapshot()==original
        assert list(LessonSchedule.objects.order_by("id").values_list("id","begins","finishes","status"))==[
            (r["id"],r["start"],r["end"],r["status"]) for r in original]
        print(stage,": all trial columns unchanged; three occupancy records reconciled")
        if stage=="backfill":
            migrate("0039")
            assert snapshot()==original
            print("Reverse: all trial columns unchanged")
    LessonSchedule.objects.create(kind="regular_demo",instructor=inst,learner=learner,
        begins=start+timedelta(days=9),finishes=start+timedelta(days=9,minutes=45),status="confirmed")
    try:
        migrate("0039")
    except DatabaseError as exc:
        if "rollback refused" not in str(exc):raise
    else:
        raise AssertionError("Rollback did not protect regular history")
    assert LessonSchedule.objects.count()==4 and snapshot()==original
    with connection.cursor() as cur:
        cur.execute("SELECT count(*) FROM django_migrations WHERE app='profiles' AND name LIKE '0042%'")
        assert cur.fetchone()==(1,)
    print("Protected rollback refused before schema changes;",database)


if __name__=="__main__":
    main()
