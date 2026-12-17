"""Owner-only learner photos. Keys are internal, never portfolio or recruiter URLs."""
import io
import logging
import os
import re
import uuid
from pathlib import Path

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage
from django.db import transaction
from django.http import HttpResponse
from PIL import Image, ImageOps
from rest_framework.exceptions import APIException, NotFound, PermissionDenied, ValidationError

from common.storage import get_s3_client, object_storage_paused
from . import private_photo_files as vps

logger = logging.getLogger(__name__)
MAX_SIZE = 5 * 1024 * 1024


class PhotoUnavailable(APIException):
    status_code = 503
    default_detail = "Photo storage is unavailable. Try again later."


def local_root():
    root = getattr(settings, "LEARNER_PHOTO_TEST_ROOT", "")
    if (root and os.environ.get("DJANGO_SETTINGS_MODULE") == "config.settings.test"
            and settings.EMAIL_BACKEND == "django.core.mail.backends.locmem.EmailBackend"):
        directory = Path(root).resolve()
        if directory.is_relative_to(Path(settings.MEDIA_ROOT).resolve()):
            return None
        return directory
    return None


def available():
    if getattr(settings, "FREE_PILOT", False):
        return False
    if settings.LEARNER_PHOTO_VPS:
        return object_storage_paused() and not settings.LEARNER_PHOTO_STORAGE_VERIFIED and vps.ready()
    if object_storage_paused():
        return False
    return bool(local_root() or (
        getattr(settings, "LEARNER_PHOTO_STORAGE_VERIFIED", False)
        and settings.AWS_S3_VERIFICATION_BUCKET and settings.AWS_S3_BUCKET_NAME
        and settings.AWS_S3_VERIFICATION_BUCKET != settings.AWS_S3_BUCKET_NAME
    ))


def normalized(file):
    if not file or not 0 < file.size <= MAX_SIZE:
        raise ValidationError("Choose a JPEG, PNG or WebP photo up to 5 MB.")
    try:
        with Image.open(file, formats=("JPEG", "PNG", "WEBP")) as source:
            if (source.width * source.height > 16_000_000 or getattr(source, "is_animated", False)
                    or Image.MIME[source.format] != file.content_type):
                raise ValueError
            source.load()
            source.thumbnail((768, 768))
            image = ImageOps.exif_transpose(source).convert("RGB")
            out = io.BytesIO()
            image.save(out, "JPEG", quality=88)
            return out.getvalue()
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise ValidationError("Use a valid, still JPEG, PNG or WebP photo up to 16 megapixels.") from exc


def storage(action, user_id, key, data=None):
    if not available():
        raise PhotoUnavailable()
    prefix = vps.PREFIX if settings.LEARNER_PHOTO_VPS else "learner-photos"
    if not key or not re.fullmatch(rf"{prefix}/{re.escape(str(user_id))}/[a-f0-9]{{32}}\.jpg", key):
        raise PermissionDenied()
    try:
        if settings.LEARNER_PHOTO_VPS:
            return vps.access(action, key, data, MAX_SIZE)
        if directory := local_root():
            store = FileSystemStorage(location=directory, file_permissions_mode=0o600)
            if action == "read":
                with store.open(key) as source:
                    return source.read(MAX_SIZE)
            if action == "delete":
                return store.delete(key)
            if store.save(key, ContentFile(data)) != key:
                raise PhotoUnavailable()
            return
        client = get_s3_client()
        args = dict(Bucket=settings.AWS_S3_VERIFICATION_BUCKET, Key=key)
        if action == "read":
            body = client.get_object(**args)["Body"]
            try:
                return body.read(MAX_SIZE)
            finally:
                body.close()
        if action == "delete":
            return client.delete_object(**args)
        client.put_object(**args, Body=data, ContentType="image/jpeg", CacheControl="private, no-store")
    except Exception as exc:
        raise PhotoUnavailable() from exc


def read_photo(user):
    profile = getattr(user, "learner_profile", None)
    if not profile or not profile.photo_key:
        raise NotFound()
    response = HttpResponse(storage("read", user.pk, profile.photo_key), content_type="image/jpeg")
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


def replace(user, profile, data):
    old_key = profile.photo_key
    prefix = vps.PREFIX if settings.LEARNER_PHOTO_VPS else "learner-photos"
    if old_key and not old_key.startswith(f"{prefix}/{user.pk}/"):
        raise PhotoUnavailable()
    if data is not None:
        key = f"{prefix}/{user.pk}/{uuid.uuid4().hex}.jpg"
        storage("write", user.pk, key, data)
    else:
        key = None
        if old_key and not available():
            raise PhotoUnavailable()
    profile.photo_key = key
    try:
        profile.save(update_fields=["photo_key", "updated_at"])
    except Exception:
        if key:
            try:
                storage("delete", user.pk, key)
            except APIException:
                logger.error("Uncommitted learner photo needs storage reconciliation")
        raise
    if not key and user.avatar_url:
        user.avatar_url = ""
        user.save(update_fields=["avatar_url", "updated_at"])
    if old_key:
        def discard_old():
            try:
                storage("delete", user.pk, old_key)
            except APIException:
                logger.error("Retired learner photo needs storage reconciliation")
        transaction.on_commit(discard_old)
