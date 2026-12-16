"""Common occupancy only. Educational and commercial terms stay in their owning models."""
from uuid import uuid4
from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateTimeRangeField,RangeOperators
from django.db import models
from django.db.models import F,Q
from django.db.models.functions import Coalesce


def occupancy(person):
    main=models.Func("begins","finishes",function="tstzrange",output_field=DateTimeRangeField())
    extra=models.Func(Coalesce("extra_from","begins"),Coalesce("extra_until","begins"),
                      function="tstzrange",output_field=DateTimeRangeField())
    times=models.Func(main,extra,function="tstzmultirange",output_field=DateTimeRangeField())
    return ExclusionConstraint(name=f"lesson_{person}_occupancy",
        expressions=[(person,RangeOperators.EQUAL),(times,RangeOperators.OVERLAPS)],condition=Q(status="confirmed"))


COLLISIONS={"lesson_instructor_occupancy","lesson_learner_occupancy"}


class LessonSchedule(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid4,editable=False)
    kind=models.CharField(max_length=16)
    instructor=models.ForeignKey("profiles.InstructorProfile",on_delete=models.PROTECT)
    learner=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    begins=models.DateTimeField()
    finishes=models.DateTimeField()
    extra_from=models.DateTimeField(null=True)
    extra_until=models.DateTimeField(null=True)
    status=models.CharField(max_length=16)

    class Meta:
        constraints=[occupancy("instructor"),occupancy("learner"),
            models.CheckConstraint(name="lesson_schedule_shape",condition=Q(finishes__gt=F("begins"),
                kind__in=["trial","regular_demo"],status__in=["confirmed","cancelled","completed","no_show"])
                &(Q(extra_from=None,extra_until=None)|Q(extra_from__isnull=False,extra_until__isnull=False,extra_until__gt=F("extra_from"))))]
