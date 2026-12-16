"""Explicit local operator decision on previously recorded, co-present media evidence."""
from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied,ValidationError
from common.permission_service import PermissionService
from apps.profiles.attendance import evidence,together
from apps.profiles.classroom_models import AttendanceConfirmation,Classroom,ClassroomEvent
from apps.profiles.shared_schedule import LessonSchedule
from apps.users.models import User
from .models import Delivery,Movement
from .scheduling import locked
from .services import local_only


def observed(s):
    now=timezone.now()
    if s.finishes>now:return None
    decisions=AttendanceConfirmation.objects.filter(regular_schedule=s)
    if decisions.exclude(teacher_id=s.instructor.user_id).exists() or decisions.filter(correction__isnull=True).exclude(outcome="attended").exists():
        return None
    rooms=Classroom.objects.filter(regular_schedule=s,booking=None,start=s.begins,end=s.finishes)
    if not rooms.exists() or rooms.filter(closed=False).exists():return None
    windows={pk:(s.begins,s.finishes,s.finishes) for pk in rooms.values_list("pk",flat=True)}
    qs=ClassroomEvent.objects.filter(room_id__in=windows,kind__in=[
        "joined","reconnected","coverage_gap","explicit_leave","disconnected","released","left","access_revoked"])
    if qs.exclude(lease__room_id=F("room_id")).exists() or qs.exclude(lease__user_id__in=[s.learner_id,s.instructor.user_id]).exists():
        return None
    rows=list(qs.order_by("created_at","pk").values_list("pk","room_id","lease_id","lease__user_id",
        "kind","created_at","verified_through"))
    events=[row[1:] for row in rows]
    left,ls=evidence(events,s.learner_id,windows,now)
    right,ts=evidence(events,s.instructor.user_id,windows,now)
    shared=together(ls,ts)
    pct=settings.LESSON_ATTENDANCE_PERCENT
    if not 1<=pct<=100 or left["incomplete"] or right["incomplete"] or shared*100<(s.finishes-s.begins).total_seconds()*pct:
        return None
    return {"original_seconds":shared,"policy_percent":pct,"events":[str(row[0]) for row in rows],
            "rooms":sorted(str(pk) for pk in windows),
            "attendance_decisions":sorted(str(pk) for pk in decisions.values_list("pk",flat=True))}


@transaction.atomic
def deliver(operator_id,schedule_id,key,reason):
    local_only()
    user=User.objects.get(pk=operator_id)
    if (not user.is_active or user.role!="internal" or not PermissionService.explicitly_granted(
            user,"package_demo.confirm_demo_delivery")):
        raise PermissionDenied()
    reason=reason.strip()
    if not reason or len(reason)>500:
        raise ValidationError({"reason":"Enter a reason of 1 to 500 characters."})
    reservation=Movement.objects.get(schedule_id=schedule_id,kind="reserve",schedule__kind="regular_demo")
    p=locked(reservation.purchase)
    s=LessonSchedule.objects.select_for_update().get(pk=schedule_id,kind="regular_demo")
    old=Delivery.objects.filter(reservation=reservation).first()
    if old:
        if (old.request,old.reason,old.operator_id)!=(key,reason,user.pk):
            raise ValidationError("A delivery decision is already recorded.")
        return old
    proof=observed(s)
    if s.status!="confirmed" or not proof:
        raise ValidationError("Delivery needs sufficient verified attendance from both participants.")
    d=Delivery.objects.create(operator=user,reservation=reservation,request=key,reason=reason,evidence=proof)
    s.status="completed"
    s.save(update_fields=["status"])
    Movement.objects.create(purchase=p,schedule=s,kind="consume",units=1,request=key)
    return d
