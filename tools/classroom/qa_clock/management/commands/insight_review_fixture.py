"""Explicit local acceptance fixtures; never installed in normal Django settings."""
from datetime import UTC,datetime,timedelta
from uuid import uuid4
from django.core.management.base import BaseCommand,CommandError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from apps.profiles import qa_timing
from apps.profiles.booking_models import scheduled,TrialBooking
from apps.profiles.classroom_models import Classroom,ClassroomActivity,ClassroomEvent,ClassroomLease,ClassroomMessage
from apps.profiles.lesson_insights import finalize


class Command(BaseCommand):
    def add_arguments(self,parser):
        parser.add_argument("purpose",choices=["completed","scheduled"])
        parser.add_argument("--rich",action="store_true",help="Add synthetic shared work to a new completed QA lesson.")
        parser.add_argument("--start",help="Optional future scheduled start with an explicit UTC offset.")

    @transaction.atomic
    def handle(self,*args,purpose,start=None,rich=False,**kwargs):
        if not qa_timing.model() or not timezone.is_aware(timezone.now()):
            raise CommandError("Only the disposable classroom database is supported.")
        if rich and purpose!="completed": raise CommandError("Rich examples require a completed QA lesson.")
        old=scheduled().filter(instructor__user__email="instructor-qa-canvasowner@classroom.example.test",
            learner__email="student-qa-canvasowner@classroom.example.test",minutes=30,price=0).first()
        if not old: raise CommandError("Existing owner demo accounts are required.")
        now=timezone.now()
        requested=start
        if requested:
            start=datetime.fromisoformat(requested)
            if purpose!="scheduled" or not timezone.is_aware(start) or start<=now:
                raise CommandError("Choose a future scheduled start with an explicit timezone.")
            start=start.astimezone(UTC)
        else:
            start=(now-timedelta(days=7) if purpose=="completed" else now+timedelta(hours=1)).replace(second=0,microsecond=0)
        length=timedelta(minutes=30)
        while scheduled().filter(Q(instructor=old.instructor)|Q(learner=old.learner),status="confirmed").filter(
                Q(begins__lt=start+length,finishes__gt=start)|Q(extra_from__lt=start+length,extra_until__gt=start)).exists():
            if requested: raise CommandError("This QA time is occupied. Existing lessons were not changed.")
            start+=(-length if purpose=="completed" else length)
        end=start+length
        b=TrialBooking.objects.create(instructor=old.instructor,learner=old.learner,offer=old.offer,
            teacher_name=old.teacher_name,minutes=30,start=start,end=end,price=0,currency=old.currency,
            offer_revision=old.offer_revision,teacher_timezone=old.teacher_timezone,learner_timezone=old.learner_timezone)
        if purpose=="completed":
            room=Classroom.objects.create(booking=b,start=start,end=end,closed=True,insight_counts={})
            def event(kind,at,lease=None,verified=None):
                e=ClassroomEvent.objects.create(room=room,lease=lease,kind=kind,verified_through=verified)
                ClassroomEvent.objects.filter(pk=e.pk).update(created_at=at)
            for user,delay in [(old.instructor.user,0),(old.learner,2)]:
                lease=ClassroomLease.objects.create(room=room,user=user,revoked=True,joined_before=True,auth_until=end,
                    family="expired-qa-example",proof_digest="unusable")
                if rich and user==old.learner:
                    # Two connected intervals total 28 minutes; the gap is not credited.
                    event("joined",start,lease,start+timedelta(minutes=10))
                    event("disconnected",start+timedelta(minutes=10),lease)
                    event("reconnected",start+timedelta(minutes=12),lease,end)
                else:
                    event("joined",start+timedelta(minutes=delay),lease,end)
                event("explicit_leave",end,lease)
            event("terminated",end+timedelta(minutes=5))
            ClassroomActivity.objects.create(room=room,client_id=uuid4(),page=1,position=1,state="completed",
                definition={"kind":"grammar","title":"QA: present simple","instructions":"Complete the sentence.","reveal":"manual",
                            "content":{"questions":[{"kind":"blank","choices":[],"prompt":"She ___ daily.","expected":["reads"],"explanation":""}]}},
                answers=["reads"],grade={"possible":1,"correct":1,"incorrect":0,"submitted":1,"results":[True]},released=True,shared_feedback="Correct verb form.")
            message=ClassroomMessage.objects.create(room=room,sender=old.instructor.user,sequence=1,client_id=uuid4(),
                body="This is a simulated QA example, not a real lesson.")
            if rich:
                from qa_clock.insight_example import populate
                populate(room,message)
            finalize(b.pk)
        self.stdout.write(f"Disposable {purpose} QA lesson: {b.pk}; UTC: {start.isoformat()} to {end.isoformat()}")
