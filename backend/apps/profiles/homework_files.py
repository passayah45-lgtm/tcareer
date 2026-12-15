from uuid import uuid4
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from common.english import EnglishView, conflict
from .homework import hw, WRITING
from .lesson_reports import participant_booking, writable, private
from .lesson_files import describe, storage, protected_file_response, validate_lesson_upload, limit
from .postlesson_models import HomeworkFile


def writer(request,pk,aid,lock=False):
    b=participant_booking(request.user,pk,lock)
    if b.learner_id!=request.user.pk:raise PermissionDenied()
    a=hw(b,aid,False)
    if not writable(b) or a.state not in WRITING:conflict("homework_closed","This assignment is not open for changes.")
    return a


class HomeworkUploads(EnglishView):
    permission_classes=[IsAuthenticated]
    parser_classes=[MultiPartParser]

    def post(self,request,pk,aid):
        writer(request,pk,aid)
        key,name,voice,digest,data,meta=validate_lesson_upload(request)
        blob=None;fs=storage()
        try:
            with transaction.atomic():
                a=writer(request,pk,aid,True)
                old=a.files.filter(owner=request.user,client_id=key).first()
                if old:
                    if old.digest!=digest or (not voice and name!=old.name) or voice!=old.mime.startswith("audio/"):
                        conflict("homework_file_changed","Choose the file again.")
                    return private(describe(old))
                rows=HomeworkFile.objects.filter(assignment__booking_id=pk)
                if (rows.aggregate(n=Sum("size"))["n"] or 0)+len(data)>limit("LESSON_FILE_BYTES",150*1024**2) or rows.filter(submitted=False).count()>=25:
                    raise ValidationError("This lesson has reached its homework upload limit.")
                blob=fs.save(uuid4().hex,ContentFile(data))
                item=a.files.create(owner=request.user,client_id=key,digest=digest,blob=blob,size=len(data),
                                    name="Voice message.ogg" if voice else name,**meta)
        except Exception:
            if blob:fs.delete(blob)
            raise
        return private(describe(item))


class RemoveUpload(EnglishView):
    permission_classes=[IsAuthenticated]

    @transaction.atomic
    def delete(self,request,pk,aid,key):
        a=writer(request,pk,aid,True)
        f=a.files.filter(owner=request.user,client_id=key,submitted=False).first()
        if f and str(f.pk) not in a.learner_draft.get("files",[]):
            blob=f.blob;f.delete();transaction.on_commit(lambda:storage().delete(blob))
        return Response(status=204)


class HomeworkDownload(EnglishView):
    permission_classes=[IsAuthenticated]

    def get(self,request,pk,aid,file_id):
        b=participant_booking(request.user,pk);teacher=request.user.pk==b.instructor.user_id
        a=hw(b,aid,teacher);f=get_object_or_404(a.files,pk=file_id)
        if not f.submitted and f.owner_id!=request.user.pk:raise NotFound()
        return protected_file_response(request,f)
