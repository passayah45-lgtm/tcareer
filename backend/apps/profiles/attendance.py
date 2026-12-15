"""Participant-only summaries; media evidence and teacher judgments are independent."""
from datetime import timedelta
from django.db import transaction
from django.db.models import Case, When, Value, IntegerField
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from common.english import EnglishView, StrictInput, conflict, validated
from . import qa_timing
from .classroom import timing
from .classroom_models import Classroom, ClassroomActivity, ClassroomEvent, ClassroomMessage, ClassroomAttachment
from .lesson_management import scope
from . import lesson_insights as insights
from .classroom_models import LessonFinding


class Decision(StrictInput):
    previous = serializers.UUIDField(allow_null=True)
    client_id = serializers.UUIDField()
    outcome = serializers.ChoiceField(choices=("attended","partial","absent","technical","teacher_absent","not_held","early_finish","review","unknown"))
    explanation = serializers.CharField(max_length=600,allow_blank=True,default="")


def merged(spans):
    result=[]
    for start,end in sorted(spans):
        if end<=start:
            continue
        if result and start<=result[-1][1]:
            result[-1]=(result[-1][0],max(result[-1][1],end))
        else:
            result.append((start,end))
    return result


def seconds(spans):
    return int(sum((end-start).total_seconds() for start,end in spans))


def together(left,right):
    i=j=0
    matches=[]
    while i<len(left) and j<len(right):
        start,end=max(left[i][0],right[j][0]),min(left[i][1],right[j][1])
        if start<end:
            matches.append((start,end))
        if left[i][1]<=right[j][1]: i+=1
        else: j+=1
    return seconds(matches)


def evidence(events,uid,windows,now):
    spans=[];first=last=None
    uncertain=False;interrupts=returns=0;seen={};entered=set();state="not_verified";measured=False
    closed_rooms={room for room,(_,_,closed) in windows.items() if closed}
    for room,lease,actor,kind,at,verified in events:
        if actor!=uid: continue
        start,end,closed=windows[room]
        if kind in ("joined","reconnected","coverage_gap"):
            first=min(first or at,at)
            if kind!="coverage_gap" and room in entered: returns+=1
            entered.add(room);seen[lease]=(room,verified)
            state="rejoined" if returns else "joined"
            if kind=="coverage_gap" or verified is None: uncertain=True
            measured |= verified is not None
            if verified is not None and start is not None:
                # No credit for waiting, early access, or a service outage after the last observation.
                spans.append((max(start,at),min(verified,end,now)))
        elif lease in seen and kind in ("explicit_leave","disconnected","released","left","access_revoked"):
            _,last_seen=seen.pop(lease)
            if last_seen and min(end,at)-last_seen>timedelta(seconds=12): uncertain=True
            if kind=="explicit_leave":
                state="left";last=min(at,end)
            elif kind=="disconnected":
                if at<end and not (closed and at>=closed):
                    interrupts+=1;state="interrupted";last=at
            elif kind in ("released","left") and at<end:
                # The server revoked a verified media lease, but nobody acknowledged Leave.
                state="interrupted";interrupts+=1;last=at
            else:
                state="unconfirmed";uncertain=True
    for room,last_seen in seen.values():
        if last_seen and min(now,windows[room][1])-last_seen>timedelta(seconds=12):
            uncertain=True;state="unconfirmed"
    if entered and entered.issubset(closed_rooms): state="closed"
    intervals=merged(spans)
    return {"state":state,"first_joined":first,"last_departure":last,
            "connected_seconds":seconds(intervals) if measured else None,
            "interruptions":interrupts,"reconnections":returns,"incomplete":uncertain},intervals


def participation(b,teacher):
    rows=ClassroomActivity.objects.filter(room__booking=b).exclude(state="draft").values_list(
        "definition__kind","definition__title","state","answers","grade","released","shared_feedback")
    result=dict(started=0,ended=0,completed=0,responses=0,objective_answered=0,correct=0,incorrect=0,work=[],
                released_results=0,grammar=0,reading_responses=0,speaking=0,released_feedback=0)
    for kind,title,state,answers,grade,released,feedback in rows:
        result["started"]+=1
        result["ended"]+=int(state=="completed")
        if answers is None: continue
        result["completed"]+=1; result["responses"]+=1
        grade=grade or {}
        result["objective_answered"]+=grade.get("possible",0)
        if teacher or released:
            for k in ("correct","incorrect"): result[k]+=grade.get(k,0)
        result["released_results"]+=int(bool(released and grade.get("possible")))
        result["released_feedback"]+=int(bool(feedback))
        result["grammar"]+=int(kind=="grammar")
        result["reading_responses"]+=len(answers) if kind=="reading" else 0
        result["speaking"]+=int(kind=="speaking")
        result["work"].append({"title":title,"kind":kind,"feedback":feedback or None,
            "score":{"correct":grade["correct"],"possible":grade["possible"]} if released and grade.get("possible") else None})
    # Aggregate only published messages and their attachments; never duplicate media or text.
    messages=ClassroomMessage.objects.filter(room__booking=b)
    files=ClassroomAttachment.objects.filter(room__booking=b,message__isnull=False)
    result.update(text_messages=messages.exclude(body="").count(),files=files.count(),
                  voice=files.filter(mime__startswith="audio/").count(),video=files.filter(mime__startswith="video/").count())
    return result


def deadline(b,now):
    return timing(b,now,now)["access_end"]


def analysis(b,now):
    qa=qa_timing.designation(b);until=deadline(b,now)
    rooms=list(Classroom.objects.filter(booking=b).select_related("lessonextension").order_by("created_at"))
    events=list(ClassroomEvent.objects.filter(room__booking=b,kind__in=("joined","reconnected","coverage_gap",
        "explicit_leave","disconnected","released","left","access_revoked","terminated")).order_by("created_at",
        "lease__presence_generation",Case(When(kind__in=("explicit_leave","released","left","access_revoked"),then=Value(1)),
            default=Value(0),output_field=IntegerField()),"pk")
        .values_list("room_id","lease_id","lease__user_id","kind","created_at","verified_through"))
    closed={room:at for room,_,_,kind,at,_ in events if kind=="terminated"}
    windows={}
    for room in rooms:
        current=(room.start,room.end)==(b.begins,b.finishes)
        ext=getattr(room,"lessonextension",None)
        end=until if current else ext.proposed_end if ext and ext.status=="accepted" else room.end
        closed_at=closed.get(room.pk)
        if closed_at: end=min(end,closed_at)
        windows[room.pk]=(qa.started_at if qa and current else room.start,end,closed_at or (end if now>=end else None))
    # A moved lesson cannot earn attendance from its former scheduled window.
    current_ids={r.pk for r in rooms if (r.start,r.end)==(b.begins,b.finishes)}
    events=[e for e in events if e[0] in current_ids]
    cutoff=until
    if b.status=="cancelled":
        cancelled=b.activity.filter(kind="cancelled").values_list("created_at",flat=True).first()
        cutoff=min(until,cancelled) if cancelled else (closed.get(rooms[-1].pk) if rooms else None)
    if cutoff:
        windows={k:(a,min(z,cutoff),c) for k,(a,z,c) in windows.items()}
    learner,ls=evidence(events,b.learner_id,windows,now)
    instructor,ts=evidence(events,b.instructor.user_id,windows,now)
    start=qa.started_at if qa else b.begins
    return dict(learner=learner,instructor=instructor,shared=together(ts,ls) if all(
        x["connected_seconds"] is not None for x in [instructor,learner]) else None,
        start=start,cutoff=cutoff,observed_close=max((closed[r] for r in current_ids if r in closed),default=None),
        finished=b.status=="cancelled" or now>=until,
        finding=insights.calculate(b,now,start,cutoff,instructor,learner,ts,ls))


def correction_policy(reviews, finding):
    history=list(reviews.values("pk","previous_id","outcome","created_at","is_correction").order_by("created_at","pk"))
    by_id={r["pk"]:r for r in history}
    ambiguous=False
    for r in history:
        changed=r["is_correction"]
        if changed is None:
            previous=by_id.get(r["previous_id"])
            if previous:
                changed=previous["outcome"]!=r["outcome"]
            elif (not r["previous_id"] and finding and finding.finalized_at<=r["created_at"]
                  and not LessonFinding.objects.filter(booking_id=finding.booking_id,finalized_at__lte=r["created_at"]).exclude(pk=finding.pk).exists()):
                changed=finding.outcome!=r["outcome"]
            else:
                ambiguous=True
        if changed:return "used",r["created_at"]
    return ("review_required" if ambiguous else "available"),None


def summary(b,actor):
    now=timezone.now();teacher=actor.pk==b.instructor.user_id
    local=qa_timing.model() is not None
    review=b.attendance_reviews.filter(local_qa=local,correction__isnull=True).first()
    data=analysis(b,now)
    cutoff=data["cutoff"];learner=data["learner"];instructor=data["instructor"]
    finding=LessonFinding.objects.filter(booking=b,scheduled_start=b.begins).first()
    if not finding and data["finished"]:
        finding=insights.finalize(b.pk)
    auto=finding.outcome if finding else None
    info=dict(title="English trial lesson",start=data["start"] or b.begins,
        timezone=getattr(b,"display_zone",None) or (b.teacher_timezone if teacher else b.learner_timezone),
        observed_close=data["observed_close"],
        state="finalized" if finding else "pending",cancelled=b.status=="cancelled",
        automatic=auto,final=review.outcome if review else auto,teacher_connection=instructor,
        together_seconds=data["shared"],original_seconds=finding.original_seconds if finding else None,
        extra_seconds=finding.extra_seconds if finding else None,threshold=finding.policy_percent if finding else data["finding"]["policy_percent"],
        resources=insights.resources(b))
    result={"local_qa":local,"minutes":b.minutes,"extra_minutes":round((b.extra_until-b.extra_from).total_seconds()/60) if b.extra_until else 0,
        "closing_time":cutoff,
        "learner":learner,"insights":info,"participation":participation(b,teacher),
        "outcome":review.outcome if review else None,"confirmed_at":review.created_at if review else None}
    if teacher:
        state,changed_at=correction_policy(b.attendance_reviews.filter(local_qa=local),finding)
        result.update(teacher=instructor,together_seconds=data["shared"],
            previous=review.pk if review else None,explanation=review.explanation if review else "",
            can_confirm=data["finished"] and state=="available",correction_state=state,corrected_at=changed_at)
    return result


class Attendance(EnglishView):
    permission_classes=[IsAuthenticated]

    def get(self,request,pk):
        b=get_object_or_404(scope(request.user),pk=pk)
        return Response(summary(b,request.user),headers={"Cache-Control":"private, no-store"})

    @transaction.atomic
    def post(self,request,pk):
        b=get_object_or_404(scope(request.user).select_for_update(of=("self",)),pk=pk)
        if request.user.pk!=b.instructor.user_id: raise PermissionDenied()
        data=validated(Decision,request.data);now=timezone.now()
        if b.status=="confirmed" and now<deadline(b,now):
            conflict("lesson_changed","Review attendance after the classroom closes.")
        local=qa_timing.model() is not None
        reviews=b.attendance_reviews.filter(local_qa=local)
        previous=data.pop("previous")
        old=reviews.filter(client_id=data["client_id"]).first()
        if old:
            if (old.outcome,old.explanation,old.previous_id)!=(data["outcome"],data["explanation"],previous):
                conflict("lesson_changed","Reopen the attendance review.")
        else:
            latest=reviews.filter(correction__isnull=True).values_list("pk",flat=True).first()
            if latest!=previous: conflict("lesson_changed","Reopen the attendance review.")
            finding=insights.finalize(b.pk)
            if not finding: conflict("lesson_changed","Review attendance after the classroom closes.")
            state,_=correction_policy(reviews,finding)
            if state!="available":conflict("attendance_review_closed","Further changes require an authorized review.")
            changed=data["outcome"]!=finding.outcome
            if changed and len(data["explanation"].strip())<8:
                raise serializers.ValidationError("Please explain why you are changing the attendance outcome in at least eight characters.")
            b.attendance_reviews.create(teacher=request.user,local_qa=local,previous_id=previous,is_correction=changed,**data)
        return Response(summary(b,request.user))
