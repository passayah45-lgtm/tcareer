"""Current classroom signals; no interaction transcript or participation analytics."""
from django.conf import settings
from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied, Throttled
from rest_framework.response import Response
from common.english import StrictInput, conflict, validated
from .classroom_chat import LessonChat
from .classroom_models import ClassroomLease

REACTIONS=("understood","confused","question","finished","appreciation","repeat")
ROLES=("teacher","learner")


def snapshot(room,now,lease=None):
    state=room.interaction_state
    out={"version":state.get("version",0),"inbox":[{"role":e["role"],"revision":e["revision"],"value":e["value"],
         "ttl_ms":int((e["until"]-now.timestamp())*1000)} for e in state.get("outbox",[])
         if e["to"]==str(lease) and e["until"]>now.timestamp()]}
    for role in ROLES:
        hand=state.get("hand_"+role,{})
        reaction=state.get("reaction_"+role,{})
        out[role]={"hand":hand.get("value","lowered"),"hand_version":hand.get("revision",0),
                   "reaction_version":reaction.get("revision",0),"reaction":reaction.get("value")
                   if now.timestamp()-reaction.get("time",0)<6 else None}
    return out


def depart(room,role):
    key="hand_"+role
    if room.interaction_state.get(key,{}).get("value")=="raised":
        old=room.interaction_state[key]
        room.interaction_state[key]={"value":"lowered","revision":old["revision"]+1}
        room.interaction_state["version"]+=1
        room.save(update_fields=["interaction_state"])


class Signal(StrictInput):
    client_id=serializers.UUIDField()
    action=serializers.ChoiceField(choices=("raise","lower","acknowledge",*REACTIONS))
    target=serializers.ChoiceField(choices=ROLES)
    version=serializers.IntegerField(min_value=0,max_value=2147483647)


class Interactions(LessonChat):
    http_method_names=["post","options"]

    @transaction.atomic
    def post(self,request,pk,lease_id):
        booking,room=self.authority(request,pk,lease_id,lock=True)
        if isinstance(request.data,dict) and set(request.data)=={"seen"}:
            seen=request.data["seen"]
            if type(seen) is not int or seen<1 or seen>2147483647:
                raise serializers.ValidationError("Choose a current reaction.")
            pending=room.interaction_state.get("outbox",[])
            keep=[e for e in pending if not (e["to"]==str(lease_id) and e["revision"]<=seen)]
            if len(keep)!=len(pending):
                room.interaction_state["outbox"]=keep
                room.save(update_fields=["interaction_state"])
            return HttpResponse(status=204)
        data=validated(Signal,request.data)
        role="learner" if request.user.pk==booking.learner_id else "teacher"
        action,target=data["action"],data["target"]
        if (target!=role and not (role=="teacher" and action in ("acknowledge","lower"))) or (action=="acknowledge" and target==role):
            raise PermissionDenied()
        reaction=action in REACTIONS
        key=("reaction_" if reaction else "hand_")+target
        state=room.interaction_state
        old=state.get(key,{})
        now=timezone.now()
        event=str(data["client_id"])
        if old.get("id")==event and old.get("actor")==role and old.get("action")==action:
            return Response(snapshot(room,now,lease_id))
        if old.get("revision",0)!=data["version"]:
            conflict("signal_changed","The classroom has changed. Check the current state and try again.")
        if not reaction and ((action=="raise")== (old.get("value")=="raised")):
            conflict("signal_changed","Check the current hand state and try again.")
        pace=("reaction" if reaction else "hand")+"_last_"+role
        delay=getattr(settings,"CLASSROOM_REACTION_INTERVAL",4) if reaction else getattr(settings,"CLASSROOM_HAND_INTERVAL",0.75)
        if now.timestamp()-state.get(pace,0)<delay:
            raise Throttled(delay,"Give your lesson partner a moment before sending another signal.")
        state[pace]=now.timestamp()
        state[key]={"id":event,"actor":role,"action":action,"revision":data["version"]+1,
                    "value":action if reaction else {"raise":"raised","lower":"lowered","acknowledge":"acknowledged"}[action],
                    "time":now.timestamp()}
        state["version"]=state.get("version",0)+1
        if reaction:
            pending=[e for e in state.get("outbox",[]) if e["until"]>now.timestamp()]
            peer=ClassroomLease.objects.filter(room=room,revoked=False,auth_until__gt=now).exclude(user=request.user).values_list("pk",flat=True).first()
            if peer:
                pending.append({"to":str(peer),"role":role,"revision":data["version"]+1,"value":action,"until":now.timestamp()+32})
            state["outbox"]=pending[-16:]
        counts=room.insight_counts
        if counts is not None and (reaction or action in ("raise","acknowledge")):
            metric="reactions" if reaction else action
            counts[metric]=counts.get(metric,0)+1
        room.save(update_fields=["interaction_state","insight_counts"])
        return Response(snapshot(room,now,lease_id))
