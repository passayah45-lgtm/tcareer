"""Lesson-specific, socket-bound authority. Only the local validator can commit a snapshot."""
import base64
import binascii
import json
import re
import secrets

from django.conf import settings
from django.core import signing
from django.db import transaction
from django.db.models import Exists, OuterRef
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.cache import never_cache
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from django.utils.decorators import method_decorator

from common.english import EnglishView
from .classroom import allowed, enabled, record
from .classroom_models import Classroom, ClassroomActivity, ClassroomEvent, ClassroomLease, ClassroomMessage, TeachingPage
from .teaching_workspace import pages as visible_pages, event
from .lesson_management import scope
from .booking_models import TrialBooking

SALT = "tcareer.teaching-page.v1"
LIMIT = 256 * 1024


@method_decorator(never_cache, name="dispatch")
class SavedMaterials(EnglishView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        b = get_object_or_404(scope(request.user).filter(status__in=("confirmed", "completed", "cancelled")), pk=pk)
        index = request.query_params.get("session","0")
        if not re.fullmatch(r"0|[1-9][0-9]{0,5}",index):
            raise ValidationError("Choose a saved session.")
        index = int(index)
        if request.query_params.get("workspace")=="1":
            rooms=Classroom.objects.filter(booking=b).filter(
                Exists(TeachingPage.objects.filter(room_id=OuterRef("pk"),deleted_at=None)) |
                Exists(ClassroomMessage.objects.filter(room_id=OuterRef("pk"))) |
                Exists(ClassroomActivity.objects.filter(room_id=OuterRef("pk"),state="completed"))
            ).order_by("-created_at","-pk")
            room=rooms[index:index+1].first()
            rows=list(visible_pages(room).values("number","title","modified_at","revision","background")) if room else []
            number=request.query_params.get("page")
            if number is not None and not re.fullmatch(r"[1-9][0-9]{0,3}",number): raise ValidationError("Choose a saved page.")
            selected=int(number) if number else (rows[0]["number"] if rows else None)
            page=get_object_or_404(visible_pages(room),number=selected) if selected else None
            return Response({"pages":rows,"selected":selected,"chat_session":room.pk if room else None,"has_earlier":rooms[index+1:index+2].exists(),
                "snapshot":base64.b64encode(page.snapshot).decode("ascii") if page and page.snapshot else None})
        pages = TeachingPage.objects.filter(room__booking=b, number=1, revision__gt=0,deleted_at=None).order_by("-room__created_at","-pk")
        page = pages.only("snapshot")[index:index+1].first()
        return Response({"snapshot": base64.b64encode(page.snapshot).decode("ascii") if page else None,
                         "has_earlier": bool(page and pages[index+1:index+2].exists())})


class NotebookGrant(EnglishView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, pk, lease_id):
        b = get_object_or_404(scope(request.user).select_for_update(of=("self",)), pk=pk)
        lease = get_object_or_404(ClassroomLease, room__booking=b, pk=lease_id, user=request.user)
        challenge = request.data.get("challenge")
        if not isinstance(challenge, str) or not re.fullmatch(r"[0-9a-f]{48}", challenge):
            raise ValidationError("Reconnect to the teaching page.")
        if not request.auth or request.auth.get("sid") != lease.family or not allowed(lease):
            raise PermissionDenied()
        room=lease.room
        page=request.data.get("page",1)
        generation=request.data.get("generation",1)
        if (type(page) is not int or type(generation) is not int or (page,generation)!=(room.active_page,room.page_generation)
                or (room.next_page and lease.document_generation!=generation)):
            raise PermissionDenied()
        lease.document_generation=generation
        lease.save(update_fields=["document_generation"])
        if page==1:TeachingPage.objects.get_or_create(room=room,number=1)
        return Response({"grant": signing.dumps([str(pk),str(lease.pk),challenge,page,generation],salt=SALT)})


@csrf_exempt
@never_cache
@transaction.atomic
def notebook_store(request):
    if not enabled() or request.method != "POST" or not secrets.compare_digest(
            request.headers.get("X-Classroom-Control", ""), settings.CLASSROOM_CONTROL):
        return HttpResponse(status=404)
    if len(request.body) > 2 * LIMIT:
        return HttpResponse(status=413)
    try:
        data = json.loads(request.body)
        booking, lease_id, challenge, number, generation = signing.loads(data["grant"], salt=SALT, max_age=55)
        binding=f"{lease_id}:{number}:{generation}"
        if challenge != data["challenge"] or data.get("bound") not in (None,binding):
            return HttpResponse(status=403)
        # Same lock order as cancellation and rescheduling, including the final commit.
        TrialBooking.objects.select_for_update().get(pk=booking)
        lease = ClassroomLease.objects.select_for_update(of=("self",)).select_related(
            "room__booking__instructor__user","room__booking__learner","room__booking__offer"
        ).get(pk=lease_id, room__booking_id=booking)
        if not allowed(lease):
            return HttpResponse(status=403)
        room=lease.room
        if (number,generation)!=(room.active_page,room.page_generation):
            return HttpResponse(status=403)
        if data["op"]=="save" and room.next_page and lease.drained_version==room.workspace_version:
            return HttpResponse(status=403)
        page=visible_pages(room).get(number=number)
        learner = lease.user_id != room.booking.instructor.user_id
        if data["op"] == "save":
            # Only the authenticated sync worker supplies this classification.
            # Legacy workers can write for learners only in never-restricted rooms.
            if learner and (room.permission_version!=1 or "permission_version" in data):
                touched=data.get("touched")
                versions=(data.get("permission_version"),data.get("source_version",1))
                if (any(type(v) is not int or not 1<=v<=room.permission_version for v in versions) or not isinstance(touched,list)
                        or any(k not in ("board","notes") for k in touched)
                        or ("board" in touched and (not room.learner_board or min(versions)<room.board_version))
                        or ("notes" in touched and (not room.learner_notes or min(versions)<room.notes_version))):
                    return HttpResponse(status=423)
            if data["base"] != page.revision:
                return HttpResponse(status=409)
            new = base64.b64decode(data["snapshot"], validate=True)
            if not 0 < len(new) <= LIMIT:
                return HttpResponse(status=413)
            if new != bytes(page.snapshot):
                page.revision += 1
                page.snapshot = new
                page.modified_at=event(room,lease,"document_saved",number).created_at
                content=data.get("content") or {}
                page.has_drawing=content.get("board") if type(content.get("board")) is bool else None
                page.has_notes=content.get("notes") if type(content.get("notes")) is bool else None
                page.save(update_fields=["revision","snapshot","modified_at","has_drawing","has_notes"])
        elif data["op"] != "read":
            return HttpResponse(status=400)
        result = {"revision":page.revision}
        if data.get("policy") is True:
            result["permissions"]={"board":not learner or room.learner_board,"notes":not learner or room.learner_notes,
                                   "version":room.permission_version}
        if data.get("bind") is True:
            result["bound"] = binding
            if data.get("watch") is True: result["watch_room"]=str(room.pk)
        if data["op"] == "read" and data.get("since") != page.revision:
            result["snapshot"] = base64.b64encode(page.snapshot).decode("ascii")
        if data.get("save_time") is True and (data["op"] == "save" or "snapshot" in result):
            result["saved_at"] = page.modified_at
        return JsonResponse(result)
    except signing.SignatureExpired:
        # Private sync service must request a fresh participant-authorized grant.
        return HttpResponse(status=401)
    except (signing.BadSignature, ClassroomLease.DoesNotExist, TeachingPage.DoesNotExist, TrialBooking.DoesNotExist):
        return HttpResponse(status=403)
    except (KeyError, AttributeError, ValueError, TypeError, binascii.Error):
        return HttpResponse(status=400)
