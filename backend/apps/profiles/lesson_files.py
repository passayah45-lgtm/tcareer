"""Private staged uploads; booking locks serialize publication, expiry and quotas."""
from datetime import timedelta
import hashlib
import json
import logging
import os
import re
from pathlib import Path, PureWindowsPath
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore
import unicodedata
from uuid import UUID, uuid4

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage
from django.db import transaction
from django.db.models import Sum
from django.http import FileResponse, HttpResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import NotFound, Throttled, ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from .classroom_chat import LessonChat
from .classroom_models import ClassroomAttachment
from .lesson_management import scope

logger=logging.getLogger(__name__)


def limit(key,default):
    return getattr(settings,"CLASSROOM_"+key,default)


def storage():
    root=getattr(settings,"CLASSROOM_FILES_ROOT",None)
    if not root: raise NotFound()
    return FileSystemStorage(location=root,file_permissions_mode=0o600,directory_permissions_mode=0o700)


def describe(a):
    return {"id":a.pk,"name":a.name,"type":a.mime,"size":a.size,"duration_ms":a.duration_ms,"pages":a.pages}


_decoders=BoundedSemaphore(3)


def codec(data,kind):
    if not _decoders.acquire(timeout=1):
        raise Throttled(2,"Other files are being checked. Please try again.")
    try: return _decode(data,kind)
    finally: _decoders.release()


def _decode(data,kind):
    with TemporaryDirectory(prefix="lesson-validation-") as tmp:
        source,target=Path(tmp)/"source",Path(tmp)/"validated"
        source.write_bytes(data)
        try:
            child_env={k:v for k,v in os.environ.items() if k.upper() in {"SYSTEMROOT","WINDIR","PATH","TEMP","TMP","TMPDIR","LANG"}}
            child_env.update(PYTHONPATH=os.pathsep.join(sys.path),PYTHONDONTWRITEBYTECODE="1")
            r=subprocess.run([sys.executable,str(Path(__file__).with_name("lesson_file_codec.py")),str(source),str(target),
                              kind,str(limit("VIDEO_SECONDS",300) if kind in ("mp4","webm") else limit("VOICE_SECONDS",120))],
                             timeout=60 if kind in ("mp4","webm") else 18,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL,check=True,env=child_env)
            return target.read_bytes(),json.loads(r.stdout)
        except (subprocess.SubprocessError,OSError,ValueError) as exc:
            logger.info("lesson_file_validation_unavailable_or_rejected",extra={"failure_class":type(exc).__name__})
            raise ValidationError("This file could not be safely opened. Choose a supported file or record the message again.") from None


def discard(rows,fs):
    keys=list(rows.values_list("blob",flat=True))
    rows.delete()
    transaction.on_commit(lambda:[fs.delete(k) for k in keys],robust=True)


def expire(booking_id,fs):
    rows=ClassroomAttachment.objects.filter(room__booking_id=booking_id,message=None,created_at__lt=timezone.now()-timedelta(hours=2))
    discard(rows,fs)


def validate_lesson_upload(request):
    maximum=limit("FILE_BYTES",25*1024**2)
    length=request.META.get("CONTENT_LENGTH","")
    video_max=limit("VIDEO_BYTES",50*1024**2)
    if not length.isdecimal() or not 0<int(length)<=max(maximum,video_max)+65536: raise ValidationError("Choose a smaller file.")
    upload=request.FILES.get("file")
    if not upload or len(request.FILES.getlist("file"))!=1: raise ValidationError("Choose one file.")
    name=unicodedata.normalize("NFC",upload.name)
    if (not 1<=len(name)<=120 or PureWindowsPath(name).is_reserved() or name.rstrip(". ")!=name or name.startswith(".")
            or any(not c.isprintable() or c in '/\\:<>"|?*' for c in name)):
        raise ValidationError("Rename the file and try again.")
    kind=request.data.get("kind","file")
    ext=Path(name).suffix.lower()[1:]
    voice=kind=="voice"
    if kind not in ("file","voice") or (ext not in ("ogg","webm") if voice else ext not in ("pdf","jpg","jpeg","png","txt","docx","pptx","xlsx","webm","mp4")):
        raise ValidationError("Choose a supported teaching document, image or voice recording.")
    cap=limit("VOICE_BYTES",5*1024**2) if voice else video_max if ext in ("webm","mp4") else maximum
    if not 0<upload.size<=cap: raise ValidationError("This file exceeds the upload limit.")
    try: key=UUID(request.data.get("client_id",""))
    except (TypeError,ValueError,AttributeError): raise ValidationError("Choose the file again.") from None
    data=upload.read()
    digest=hashlib.sha256(data).hexdigest()
    safe,meta=codec(data,"voice" if voice else ext)
    if len(safe)>cap: raise ValidationError("This file is too large after validation.")
    return key,name,voice,digest,safe,meta


class LessonUploads(LessonChat):
    http_method_names=["post","options"]
    parser_classes=[MultiPartParser]

    def post(self,request,pk,lease_id):
        self.authority(request,pk,lease_id)
        fs=storage()
        key,name,voice,digest,safe,meta=validate_lesson_upload(request)
        blob=None
        try:
            with transaction.atomic():
                booking,room=self.authority(request,pk,lease_id,lock=True)
                expire(booking.pk,fs)
                rows=ClassroomAttachment.objects.filter(room__booking=booking)
                old=rows.filter(room=room,sender=request.user,client_id=key).first()
                if old:
                    if old.digest!=digest or old.mime.startswith("audio/")!=voice or (not voice and old.name!=name):
                        raise ValidationError("Choose the file again.")
                    return Response(describe(old))
                used=rows.aggregate(n=Sum("size"))["n"] or 0
                if used+len(safe)>limit("LESSON_FILE_BYTES",150*1024**2) or rows.filter(sender=request.user,message=None).count()>=25:
                    raise ValidationError("This lesson has reached its file limit. Remove unused uploads or choose a smaller file.")
                blob=fs.save(uuid4().hex,ContentFile(safe))
                item=rows.create(room=room,sender=request.user,client_id=key,name="Voice message.ogg" if voice else name,
                                 digest=digest,blob=blob,size=len(safe),**meta)
            return Response(describe(item),status=201)
        except Exception:
            if blob: fs.delete(blob)
            raise


class CancelUpload(LessonChat):
    http_method_names=["delete","options"]

    @transaction.atomic
    def delete(self,request,pk,lease_id,client_id):
        _,room=self.authority(request,pk,lease_id,lock=True)
        discard(ClassroomAttachment.objects.filter(room=room,sender=request.user,client_id=client_id,message=None),storage())
        return HttpResponse(status=204)


def video_range(fs,a,value):
    m=re.fullmatch(r"bytes=(\d{0,12})-(\d{0,12})",value)
    if m and any(m.groups()):
        left,right=m.groups()
        start=int(left) if left else max(0,a.size-int(right))
        end=min(int(right),a.size-1) if left and right else a.size-1
        if 0<=start<=end<a.size:
            def chunks():
                with fs.open(a.blob,"rb") as f:
                    f.seek(start);remaining=end-start+1
                    while remaining:
                        chunk=f.read(min(65536,remaining))
                        if not chunk:break
                        remaining-=len(chunk)
                        yield chunk
            return StreamingHttpResponse(chunks(),status=206,content_type=a.mime,headers={
                "Content-Range":f"bytes {start}-{end}/{a.size}","Content-Length":str(end-start+1)})
    return HttpResponse(status=416,headers={"Content-Range":f"bytes */{a.size}"})


class SharedFile(LessonChat):
    http_method_names=["get","head","options"]

    def get(self,request,pk,room_id,file_id):
        booking=get_object_or_404(scope(request.user).filter(status__in=("confirmed","completed","cancelled")),pk=pk)
        a=get_object_or_404(ClassroomAttachment,pk=file_id,room_id=room_id,room__booking=booking,message__isnull=False)
        return protected_file_response(request,a)


def protected_file_response(request,a):
    fs=storage();mime=a.mime
    preview=request.query_params.get("page")
    if preview is not None:
        if not preview.isascii() or not preview.isdigit() or len(preview)>3 or not a.pages or not 1<=int(preview)<=a.pages:
            raise ValidationError("Choose an available PDF page.")
        with fs.open(a.blob,"rb") as f: data,_=codec(f.read(),"page:"+preview)
        stream=ContentFile(data);mime="image/png"
    else: stream=None
    if mime.startswith("video/") and "Range" in request.headers:
        response=video_range(fs,a,request.headers["Range"])
    else:
        response=FileResponse(stream or fs.open(a.blob,"rb"),as_attachment=True,filename=a.name if preview is None else "page.png",content_type=mime)
    if mime.startswith("video/"):response["Accept-Ranges"]="bytes"
    response["Cache-Control"]="private, no-store"
    response["X-Content-Type-Options"]="nosniff"
    response["Content-Security-Policy"]="default-src 'none'; sandbox"
    return response
