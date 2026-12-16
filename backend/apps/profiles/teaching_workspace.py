"""Structural edits serialize on the same booking lock as document commits and revocation."""
import json
import logging
from urllib.request import Request, urlopen
from django.conf import settings
from django.db import transaction
from django.db.models import Max
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from common.english import EnglishView
from .classroom import allowed
from .classroom_models import ClassroomEvent, ClassroomLease, TeachingPage
from .lesson_management import scope

MAX_PAGES = 12
MAX_CREATED = 120


def notify_switch(room_id, version):
    """Best-effort invalidation only; the existing renewal remains the fallback."""
    payload=json.dumps({"room":str(room_id),"version":version}).encode()
    try:
        req=Request("http://127.0.0.1:3459/workspace-changed",data=payload,
                    headers={"X-Classroom-Control":settings.CLASSROOM_CONTROL})
        with urlopen(req,timeout=.4): pass
    except OSError:
        logging.getLogger(__name__).warning("Local classroom page notification unavailable",exc_info=True)


def pages(room):
    return TeachingPage.objects.filter(room=room, deleted_at=None).order_by("position", "number")


def event(room, lease, kind, number):
    return ClassroomEvent.objects.create(room=room, lease=lease, kind=kind, page_number=number)


def project(room, lease):
    rows = list(pages(room).values("number","title","revision","modified_at","background"))
    if not rows:
        rows=[{"number":1,"title":"Page 1","revision":0,"modified_at":None,"background":"white"}]
    return {"active":room.active_page,"generation":room.page_generation,"version":room.workspace_version,
            "pending":room.next_page,"drained":lease.drained_version==room.workspace_version,"pages":rows,
            "permissions":{"board":room.learner_board,"notes":room.learner_notes,"version":room.permission_version}}


def copy_into(source, target):
    target.snapshot=source.snapshot
    target.revision=1 if source.revision else 0
    target.modified_at=timezone.now() if source.revision else None
    target.background=source.background
    target.save(update_fields=["snapshot","revision","modified_at","background"])


def finalize(room,lease):
    if not room.next_page or ClassroomLease.objects.filter(room=room,revoked=False,
            document_generation=room.page_generation).exclude(drained_version=room.workspace_version).exists():
        return
    source=pages(room).get(number=room.active_page)
    if room.switch_action=="delete":
        source.deleted_at=timezone.now()
        source.save(update_fields=["deleted_at"])
    elif room.switch_action=="duplicate":
        copy_into(source,pages(room).get(number=room.next_page))
    event(room,lease,"page_switched",room.next_page)
    room.active_page=room.next_page
    room.next_page=None
    room.switch_action=""
    room.page_generation+=1
    room.workspace_version+=1
    room.save(update_fields=["active_page","next_page","switch_action","page_generation","workspace_version"])


def workspace(room,lease):
    # Called from already booking-locked admission and renewal transactions.
    finalize(room,lease)
    return project(room,lease)


class WorkspaceAction(EnglishView):
    permission_classes=[IsAuthenticated]

    def get(self,request,pk,lease_id):
        b=get_object_or_404(scope(request.user),pk=pk)
        lease=get_object_or_404(ClassroomLease.objects.select_related("room"),pk=lease_id,user=request.user,room__booking=b)
        if not request.auth or request.auth.get("sid")!=lease.family or not allowed(lease):raise PermissionDenied()
        return Response(project(lease.room,lease),headers={"Cache-Control":"private, no-store"})

    @transaction.atomic
    def post(self,request,pk,lease_id):
        b=get_object_or_404(scope(request.user).select_for_update(of=("self",)),pk=pk)
        lease=get_object_or_404(ClassroomLease.objects.select_related("room"),pk=lease_id,user=request.user,room__booking=b)
        if not request.auth or request.auth.get("sid")!=lease.family or not allowed(lease):
            raise PermissionDenied()
        room=lease.room
        data=request.data
        if not isinstance(data,dict): raise ValidationError("Check the teaching page action.")
        op=data.get("action")
        if op!="ready" and b.instructor.user_id!=request.user.pk: raise PermissionDenied()
        if type(data.get("version")) is not int or data["version"]!=room.workspace_version:
            return Response({"code":"lesson_changed"},status=409)
        if op=="permissions":
            if room.next_page: return Response({"code":"lesson_changed"},status=409)
            if type(data.get("board")) is not bool or type(data.get("notes")) is not bool:
                raise ValidationError("Choose editing permissions for both tools.")
            if (room.learner_board,room.learner_notes)!=(data["board"],data["notes"]):
                room.permission_version+=1
                if room.learner_board!=data["board"]:room.board_version=room.permission_version
                if room.learner_notes!=data["notes"]:room.notes_version=room.permission_version
                room.learner_board,room.learner_notes=data["board"],data["notes"]
                room.workspace_version+=1
                room.save(update_fields=["learner_board","learner_notes","board_version","notes_version","permission_version","workspace_version"])
                event(room,lease,"permissions_"+str(int(room.learner_board))+str(int(room.learner_notes)),room.active_page)
        elif op=="ready":
            if room.next_page:
                lease.drained_version=room.workspace_version
                lease.save(update_fields=["drained_version"])
                finalize(room,lease)
        elif op=="retry" and room.next_page:
            room.workspace_version+=1
            room.save(update_fields=["workspace_version"])
        elif room.next_page:
            if op!="abort":return Response({"code":"lesson_changed"},status=409)
            if room.switch_action in ("add","duplicate"):
                pages(room).filter(number=room.next_page).update(deleted_at=timezone.now())
            room.next_page=None
            room.switch_action=""
            room.workspace_version+=1
            room.save(update_fields=["next_page","switch_action","workspace_version"])
            event(room,lease,"page_switch_aborted",room.active_page)
        else:
            TeachingPage.objects.get_or_create(room=room,number=1)
            current=list(pages(room).defer("snapshot"))
            ids=[p.number for p in current]
            number=data.get("page")
            if type(number) is not int or number not in ids:raise ValidationError("Choose an available page.")
            page=current[ids.index(number)]
            target=None
            if op in ("add","duplicate"):
                last=TeachingPage.objects.filter(room=room).aggregate(n=Max("number"))["n"] or 0
                if len(ids)>=MAX_PAGES or last>=MAX_CREATED:raise ValidationError("Page limit reached.")
                target=TeachingPage.objects.create(room=room,number=last+1,position=max(p.position for p in current)+1,
                    title=f"Page {last+1}" if op=="add" else page.title[:73]+" (copy)")
                if op=="duplicate" and number!=room.active_page:copy_into(page,target)
            elif op=="background":
                if number!=room.active_page:return Response({"code":"lesson_changed"},status=409)
                color=data.get("background")
                if color not in TeachingPage.BACKGROUNDS:raise ValidationError("Choose a board background from the palette.")
                if color==page.background:return Response(project(room,lease),headers={"Cache-Control":"private, no-store"})
                page.background=color
                page.save(update_fields=["background"])
            elif op=="rename":
                name=data.get("title")
                if not isinstance(name,str) or not 1<=len(name.strip())<=80 or not name.strip().isprintable():
                    raise ValidationError("Enter a page title of 1 to 80 characters.")
                page.title=name.strip();page.save(update_fields=["title"])
            elif op=="reorder":
                order=data.get("order")
                if not isinstance(order,list) or len(order)!=len(ids) or any(type(n) is not int for n in order) or set(order)!=set(ids):
                    raise ValidationError("Choose a valid page order.")
                for p in current:p.position=order.index(p.number)+1
                TeachingPage.objects.bulk_update(current,["position"])
            elif op=="delete":
                if len(ids)==1 or data.get("confirm") is not True:raise ValidationError("Confirm removal and keep at least one page.")
                if number!=room.active_page:
                    page.deleted_at=timezone.now();page.save(update_fields=["deleted_at"])
                else:target=next(p for p in current if p.number!=number)
            elif op=="select": target=page
            else:raise ValidationError("Choose a valid page action.")
            if target and (op!="duplicate" or number==room.active_page) and target.number!=room.active_page:
                room.next_page=target.number;room.switch_action=op
            room.workspace_version+=1
            room.save(update_fields=["next_page","switch_action","workspace_version"])
            event(room,lease,"page_"+op,target.number if op in ("add","duplicate") else number)
            finalize(room,lease)
        if (op in ("select","add","delete","duplicate","ready","abort","retry","background")
                and room.workspace_version != data["version"]
                and (getattr(settings,"CLASSROOM_LOCAL",False) or getattr(settings,"PILOT_LIVE",False))):
            transaction.on_commit(lambda:notify_switch(room.pk,room.workspace_version))
        return Response(project(room,lease),headers={"Cache-Control":"private, no-store"})
