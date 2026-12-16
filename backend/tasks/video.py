import logging
from celery import shared_task
from django.db import transaction
from common.storage import object_storage_paused

logger = logging.getLogger(__name__)


@shared_task(
    bind=True,
    autoretry_for=(Exception,),
    retry_kwargs={"max_retries": 3, "countdown": 30},
    name="tasks.video.trigger_transcoding",
)
def trigger_transcoding(self, s3_key: str, lesson_id: str, video_lesson_id: str = "", actor_id=None) -> None:
    if object_storage_paused():
        logger.warning("Video processing deferred: object storage is paused.")
        return
    failure = _submit(s3_key, lesson_id, video_lesson_id, actor_id)
    if failure:
        raise failure


@transaction.atomic
def _submit(s3_key, lesson_id, video_lesson_id, actor_id):
    """
    Triggers AWS MediaConvert transcoding after a video upload completes.
    Stores the returned job ID on the VideoLesson for webhook correlation.
    """
    from apps.courses.models import VideoLesson, TranscodingStatus
    from apps.users.models import User
    from common.permission_service import PermissionService
    from common.audit import security_event

    video = VideoLesson.objects.select_for_update(of=("self",)).select_related("lesson__course").filter(
        lesson_id=lesson_id, original_s3_key=s3_key, lesson__deleted_at=None,
        lesson__course__deleted_at=None).first()
    actor = User.objects.filter(pk=actor_id, is_active=True, role="instructor").first()
    if not video or str(video.pk) != str(video_lesson_id) or not actor or not PermissionService.can_publish_course(actor, video.lesson.course):
        security_event("transcode", actor, "denied", target=getattr(video, "pk", None))
        return
    if video.mediaconvert_job_id or video.transcoding_status not in (TranscodingStatus.PROCESSING, TranscodingStatus.FAILED):
        return

    try:
        from services.aws.mediaconvert import submit_transcoding_job
        job_id = submit_transcoding_job(
            s3_key=s3_key,
            lesson_id=lesson_id,
            video_lesson_id=video_lesson_id,
        )
        if video_lesson_id:
            VideoLesson.objects.filter(id=video_lesson_id, original_s3_key=s3_key).update(
                mediaconvert_job_id=job_id,
                transcoding_status=TranscodingStatus.PROCESSING,
            )
        logger.info("Transcoding job %s submitted for lesson %s", job_id, lesson_id)
    except Exception as exc:
        logger.error("Transcoding submission failed for lesson %s: %s", lesson_id, type(exc).__name__)
        if video_lesson_id:
            VideoLesson.objects.filter(id=video_lesson_id, original_s3_key=s3_key).update(
                transcoding_status=TranscodingStatus.FAILED,
            )
        return exc
