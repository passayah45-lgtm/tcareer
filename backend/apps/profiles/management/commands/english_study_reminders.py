"""Optional local in-app digest. No mail, recording, or external delivery."""
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from apps.notifications.models import Notification, NotificationCategory, NotificationPreference, NotificationService, NotificationType
from apps.profiles.advanced_study import learner_zone
from apps.profiles.education_models import StudySequence, StudyWord
from apps.profiles.english_plan import study_view
from apps.profiles.english_study import demo
from apps.profiles.postlesson_models import LessonHomework


@transaction.atomic
def remind(pk):
    seq=StudySequence.objects.select_for_update(of=("self",)).select_related("learner").filter(
        pk=pk,local_qa=demo(),learner__is_active=True,learner__role="student",weekly_targets__reminders=True).first()
    if not seq:
        return False
    user=seq.learner
    if NotificationPreference.objects.filter(user=user,category=NotificationCategory.COURSE_UPDATES,in_app_enabled=False).exists():
        return False
    day=timezone.localdate(timezone=learner_zone(user))
    key=f"english-study:{seq.pk}:{day}"
    if Notification.objects.filter(event_key=key).exists():
        return False
    dest="/language-learning/plan"
    if LessonHomework.objects.filter(booking__learner=user,state__in=("assigned","revision_requested")).exists():
        message="There is English homework to work on."
        dest="/language-learning/progress?view=homework"+("&demo=1" if seq.local_qa else "")
    elif StudyWord.objects.filter(sequence=seq,due__lte=day).exists():
        message="You have vocabulary ready for revision."
    else:
        plan=study_view(user)
        if plan["checkpoints"]:
            message="Your unfinished English learning is ready to continue."
            dest="/language-learning/continue"
        elif plan["recommendations"] or seq.weekly_targets.keys()-{"reminders"}:
            message="Your English study plan is ready to review."
        else:
            return False
    notice=NotificationService.notify(user,NotificationType.LESSON_LEARNING_UPDATE,
        "Your English study reminder",message,dest,event_key=key)
    return notice is not None


def process_reminders():
    rows=StudySequence.objects.filter(local_qa=demo(),weekly_targets__reminders=True).values_list("pk",flat=True)
    return sum(remind(pk) for pk in rows.iterator())


class Command(BaseCommand):
    help="Process opted-in English study reminders once per learner-local day, using only in-app notifications."

    def handle(self,*args,**options):
        self.stdout.write(f"In-app study reminders created: {process_reminders()}")
