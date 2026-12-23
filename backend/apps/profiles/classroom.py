"""Two-person classroom admission. Booking rows are the lock root."""
import hashlib
import json
import secrets
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from django.conf import settings
from common import free_pilot
from django.db import transaction
from django.db.models import Case, DateTimeField, Exists, F, OuterRef, Q, Subquery, When
from django.db.models.functions import Coalesce
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken

from common.english import EnglishView
from .booking_models import scheduled
from .classroom_models import Classroom, ClassroomEvent, ClassroomLease, LessonExtension
from .lesson_management import scope
from .teaching_calendar import covered_by_verification
from . import qa_timing


def enabled():
    return ((getattr(settings, "CLASSROOM_LOCAL", False) or
             (free_pilot.enabled() and getattr(settings, "PILOT_LIVE", False)))
            and len(getattr(settings, "CLASSROOM_SECRET", "")) >= 40
            and len(getattr(settings, "CLASSROOM_CONTROL", "")) >= 40)


def permitted(b, teacher, continuation=False):
    now = timezone.now()
    role = "TEACHER" if teacher else "LEARNER"
    early = timedelta(minutes=getattr(settings, "CLASSROOM_EARLY_" + role, 10))
    start, end = b.scheduled_start or b.start, b.scheduled_end or b.end
    instructor = b.instructor
    if free_pilot.enabled() and not {str(instructor.user_id), str(b.learner_id)} <= settings.PILOT_ACCOUNTS:
        return False
    if (not enabled() or b.status != "confirmed" or b.price != 0 or b.offer.state == "suspended"
            or not instructor.user.is_active or instructor.user.role != "instructor"
            or instructor.verification_status != "verified" or not b.learner.is_active
            or b.learner.role != "student" or (instructor.verified_until and
                                              instructor.verified_until < timezone.localdate())
            or not covered_by_verification(b.extra_until or end, instructor.verified_until)):
        return False
    limit = b.extra_until or (verified_wrap_limit(b, end) if continuation else end)
    qa = qa_timing.designation(b)
    if not (qa_timing.usable(b,qa,now) if qa else start - early <= now < limit):
        return False
    return not scheduled().exclude(pk=b.pk).filter(Q(begins__lte=now,finishes__gt=now) |
        Q(extra_from__lte=now,extra_until__gt=now),status="confirmed").filter(
        Q(learner_id=b.learner_id) | Q(instructor_id=b.instructor_id)).exists()


def record(room, kind, lease=None, *, verified=None):
    ClassroomEvent.objects.create(room=room, kind=kind, lease=lease, verified_through=verified)


def observe_continuation(lease, now):
    # The guard observes serially, with a 10s watchdog. Never bridge an unobserved outage.
    evidence=ClassroomEvent.objects.filter(lease=lease,kind__in=("joined","reconnected","coverage_gap"),verified_through__isnull=False).order_by("-created_at","-pk").first()
    if evidence is None or now-evidence.verified_through>timedelta(seconds=12):
        record(lease.room,"coverage_gap",lease,verified=now)
    elif now-evidence.verified_through>=timedelta(seconds=4):
        ClassroomEvent.objects.filter(pk=evidence.pk).update(verified_through=now)


def wrap_limit(end):
    return end + timedelta(minutes=getattr(settings, "CLASSROOM_GRACE", 5))


def verified_wrap_limit(b, end):
    # A covered lesson can end just before expiry. Keep only the verified part of grace.
    limit = wrap_limit(end)
    until = b.instructor.verified_until
    if covered_by_verification(limit, until):
        return limit
    cutoff = datetime.combine(until + timedelta(days=1), datetime.min.time(),
                              tzinfo=timezone.get_current_timezone())
    return min(limit, cutoff.astimezone(UTC))


def following_start(pk, end, learner, instructor):
    return scheduled().exclude(pk=pk).filter(status="confirmed", begins__gte=end,
        begins__lt=wrap_limit(end)).filter(Q(learner_id=learner) | Q(instructor_id=instructor)
        ).order_by("begins").values_list("begins", flat=True)


def dashboard_timeline(rows, actor, family, now):
    """Classify before pagination. Disconnects are not booking outcomes."""
    room = dict(room__booking_id=OuterRef("pk"), room__closed=False,
                room__start=OuterRef("begins"), room__end=OuterRef("finishes"))
    seen = ClassroomEvent.objects.filter(**room, lease__user=actor, kind__in=("joined","reconnected"))
    can_continue = ClassroomLease.objects.filter(**room, user=actor, family=family, revoked=False,
                                                 joined_before=True, auth_until__gt=now)
    limit = Coalesce(Subquery(following_start(OuterRef("pk"), OuterRef("finishes"),
        OuterRef("learner_id"), OuterRef("instructor_id"))[:1]), wrap_limit(F("finishes")))
    starts, closes = [], [When(extra_until__isnull=False,then=F("extra_until"))]
    if qa_timing.model():
        starts.append(When(review_clock__isnull=False, then=F("review_clock__started_at")))
        closes.extend([
            When(review_clock__revoked=True, then=F("confirmed_at")),
            When(review_clock__started_at__isnull=False, then=F("review_clock__started_at")+qa_timing.DURATION),
            When(review_clock__isnull=False, then=F("review_clock__wait_until")),
        ])
    if enabled() and family:
        closes.append(When(Exists(can_continue), then=limit))
    return rows.annotate(active_from=Case(*starts, default=F("begins"),output_field=DateTimeField()),
                         active_until=Case(*closes, default=F("finishes"),output_field=DateTimeField()),
                         previously_joined=Exists(seen))


def timing(b, now, auth_until):
    qa = qa_timing.designation(b)
    if qa:
        limit = b.extra_until or qa_timing.deadline(qa)
        return {"qa_phase":"active" if qa.started_at else "waiting", "now":now,
                "qa_started_at":qa.started_at,"end":limit,"access_end":limit,
                "refresh_after":max(0,int((auth_until-now).total_seconds())-60)}
    if b.extra_until:
        return {"now":now,"end":b.extra_until,"access_end":b.extra_until,
                "refresh_after":max(0,int((auth_until-now).total_seconds())-60)}
    limit = verified_wrap_limit(b, b.finishes)
    following = following_start(b.pk,b.finishes,b.learner_id,b.instructor_id).first()
    return {"now": now, "end": b.finishes, "access_end": min(following, limit) if following else limit,
            "refresh_after": max(0, int((auth_until - now).total_seconds()) - 60)}


def revoke_leases(room):
    # Admission is serialized by the booking. Take existing lease locks in the
    # observer's order rather than relying on the UPDATE plan's physical order.
    live = ClassroomLease.objects.filter(room=room, revoked=False)
    ids = list(live.select_for_update().order_by("pk").values_list("pk", flat=True))
    if ids:
        live.filter(pk__in=ids).update(revoked=True)


def close_booking(booking):
    # The observer may hold a lease while its event's deferred room FK needs
    # KEY SHARE at commit. Closing changes no room key: NO KEY UPDATE allows
    # that commit while continuing to serialize competing room writers.
    for room in Classroom.objects.select_for_update(no_key=True).filter(booking=booking, closed=False).order_by("pk"):
        room.closed = True
        room.activities.filter(state="active").update(state="completed",revision=F("revision")+1)
        room.interaction_state={}
        room.save(update_fields=["closed","interaction_state"])
        LessonExtension.objects.filter(room=room,status="pending").update(status="revoked")
        revoke_leases(room)
        record(room, "access_revoked")
        record(room, "terminated")
    cls = qa_timing.model()
    if cls:
        cls.objects.filter(booking=booking).update(revoked=True)


def digest(raw):
    return hashlib.sha256(raw.encode()).hexdigest()


def media_tag(lease):
    # Public correlation label for the room's current media track owner, not an authorization token.
    return digest("presence:" + str(lease.pk))[:24]


def peer_presence(lease):
    peer = ClassroomLease.objects.filter(room_id=lease.room_id).exclude(
        user_id=lease.user_id).order_by("-presence_generation", "revoked", "-created_at", "-pk").first()
    if peer is None:
        return {"state": "waiting", "media_tag": None}
    events = ClassroomEvent.objects.filter(room_id=lease.room_id, lease__user_id=peer.user_id)
    if peer.revoked:
        state = "left" if events.filter(lease=peer, kind="explicit_leave").exists() else "interrupted"
    elif peer.connected:
        returned = (events.filter(lease=peer, kind="reconnected").exists() or
                    events.filter(kind__in=("joined", "reconnected")).exclude(lease=peer).exists())
        state = "rejoined" if returned else "connected"
    elif (peer.auth_until <= timezone.now() or timezone.now() >= peer.created_at+timedelta(seconds=90)
          or events.filter(lease=peer,kind="disconnected").exists()):
        state = "interrupted"
    elif events.filter(kind__in=("joined","reconnected")).exclude(lease=peer).exists():
        state = "reconnecting"
    else:
        state = "connecting"
    return {"state": state, "media_tag": media_tag(peer)}


def continuing_session(b, user, family):
    return bool(family) and ClassroomLease.objects.filter(room__booking=b, room__closed=False,
        room__start=b.begins, room__end=b.finishes, user=user, family=family,
        revoked=False, joined_before=True, auth_until__gt=timezone.now()).exists()


class Admission(EnglishView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, pk):
        if not enabled():
            raise NotFound()
        b = get_object_or_404(scope(request.user).select_for_update(of=("self",)), pk=pk)
        family = request.auth.get("sid") if request.auth else None
        continuing = continuing_session(b, request.user, family)
        if not family or request.data or not permitted(b, b.instructor.user_id == request.user.pk,continuing):
            raise PermissionDenied()
        room, fresh = Classroom.objects.get_or_create(booking=b, closed=False,
            defaults={"start": b.begins, "end": b.finishes, "insight_counts":{}})
        if fresh:
            record(room, "established")
        prior = ClassroomLease.objects.filter(room=room, user=request.user, revoked=False).first()
        if prior:
            prior.revoked = True
            prior.save(update_fields=["revoked"])
            record(room, "access_revoked", prior)
        proof = secrets.token_urlsafe(32)
        auth_until = datetime.fromtimestamp(request.auth["exp"], UTC)
        generation = ClassroomLease.objects.filter(room=room,user=request.user).order_by(
            "-presence_generation").values_list("presence_generation",flat=True).first() or 0
        lease = ClassroomLease.objects.create(room=room, user=request.user, family=family, presence_generation=generation+1,
            proof_digest=digest(proof), auth_until=auth_until, joined_before=continuing)
        now = timezone.now()
        qa = qa_timing.designation(b)
        grant_limit = b.extra_until or (qa_timing.deadline(qa) if qa else
                                       verified_wrap_limit(b, b.finishes) if continuing else b.finishes)
        grant = {"iss": getattr(settings, "CLASSROOM_ISSUER", "tcareer-local"), "sub": str(lease.pk), "nbf": now,
                 "exp": min(now + timedelta(seconds=90), grant_limit, auth_until),
                 "metadata": media_tag(lease),
                 "video": {"room": str(room.pk), "roomJoin": True, "canSubscribe": True,
                           "canPublish": True, "canPublishSources": ["camera", "microphone"],
                           "canPublishData": False}}
        from .lesson_extensions import extension_state
        from .teaching_workspace import workspace
        from .classroom_interactions import snapshot
        response = Response({"token": jwt.encode(grant, settings.CLASSROOM_SECRET, algorithm="HS256"),
                             "interactions":snapshot(room,now,lease.pk),
                             "activity_version":room.activity_version,
                             "extension":extension_state(b,lease,now),"workspace":workspace(room,lease),"chat_version":room.chat_version,
                             "lease": str(lease.pk), "peer_presence": peer_presence(lease),
                             "returning": ClassroomEvent.objects.filter(room=room, lease__user=request.user,
                                 kind__in=("joined", "reconnected")).exists(), **timing(b, now, auth_until),
                             "signal_url": settings.CLASSROOM_SIGNAL_URL,
                             **free_pilot.relay_options(lease, grant_limit)})
        response.set_cookie("tc_classroom", proof, path="/rtc", httponly=True,
                            samesite="Strict", secure=request.is_secure())
        return response


class LeaseAction(EnglishView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk, lease_id, operation):
        if operation != "status" or not enabled():
            raise NotFound()
        b = get_object_or_404(scope(request.user), pk=pk)
        lease = get_object_or_404(ClassroomLease.objects.select_related("room"),
                                  pk=lease_id, room__booking=b, user=request.user)
        if not request.auth or request.auth.get("sid") != lease.family:
            raise PermissionDenied()
        replaced = (lease.revoked and not lease.room.closed and b.status == "confirmed" and
                    ClassroomLease.objects.filter(room=lease.room, user=request.user,
                        presence_generation__gt=lease.presence_generation).exists())
        return Response({"replaced": replaced}, headers={"Cache-Control":"private, no-store"})

    @transaction.atomic
    def post(self, request, pk, lease_id, operation):
        if not enabled():
            raise NotFound()
        b = get_object_or_404(scope(request.user).select_for_update(of=("self",)), pk=pk)
        lease = get_object_or_404(ClassroomLease.objects.select_for_update(),
            pk=lease_id, room__booking=b, user=request.user)
        if not request.auth or request.auth.get("sid") != lease.family:
            raise PermissionDenied()
        if operation in ("leave", "release", "depart"):
            if lease.revoked or lease.room.closed:
                if operation == "depart" and not ClassroomEvent.objects.filter(
                        lease=lease, kind="explicit_leave").exists():
                    raise PermissionDenied()
                return HttpResponse(status=204)
            lease.revoked = True
            lease.connected = False
            lease.save(update_fields=["revoked", "connected"])
            # Legacy leave is also sent on unmount. Only depart is an explicit user action.
            if operation=="depart":
                from .classroom_interactions import depart
                depart(lease.room,"learner" if b.learner_id==request.user.pk else "teacher")
            record(lease.room, {"depart": "explicit_leave", "release": "released", "leave": "left"}[operation], lease)
        elif operation == "presentation" and allowed(lease):
            if not isinstance(request.data, dict) or set(request.data) != {"action"} or request.data["action"] not in ("start", "stop"):
                return Response({"detail": "Choose a screen-sharing action."}, status=400)
            command = Request("http://127.0.0.1:7890/presentation",
                data=json.dumps({"room": str(lease.room_id), "identity": str(lease.pk),
                                 "action": request.data["action"]}).encode(),
                headers={"Content-Type": "application/json", "X-Classroom-Control": settings.CLASSROOM_CONTROL})
            try:
                with urlopen(command, timeout=4) as result:
                    if result.status == 204:
                        return HttpResponse(status=204)
            except HTTPError as error:
                if error.code == 409:
                    return Response({"detail": "Your lesson partner is currently sharing their screen."}, status=409)
            except (OSError, URLError):
                pass
            return Response({"detail": "Screen sharing is unavailable. Please try again."}, status=503)
        elif operation == "renew" and allowed(lease, renewing=True):
            lease.auth_until = datetime.fromtimestamp(request.auth["exp"], UTC)
            lease.save(update_fields=["auth_until"])
            from .lesson_extensions import extension_state
            from .teaching_workspace import workspace
            now=timezone.now()
            from .classroom_interactions import snapshot
            return Response({**timing(b, now, lease.auth_until), "peer_presence": peer_presence(lease),"interactions":snapshot(lease.room,now,lease.pk),
                             "activity_version":lease.room.activity_version,
                             "extension":extension_state(b,lease,now),"workspace":workspace(lease.room,lease),"chat_version":lease.room.chat_version})
        else:
            raise PermissionDenied()
        return HttpResponse(status=204)


def allowed(lease, renewing=False):
    room = lease.room
    b = room.booking
    return (b is not None and not room.closed and not lease.revoked and (renewing or lease.auth_until > timezone.now())
            and room.start == (b.scheduled_start or b.start) and room.end == (b.scheduled_end or b.end)
            and lease.user_id in (b.learner_id, b.instructor.user_id)
            and permitted(b, b.instructor.user_id == lease.user_id, lease.joined_before)
            and not BlacklistedToken.objects.filter(token__jti="session:" + lease.family).exists())


@csrf_exempt
def media_gate(request):
    # Machine-only, never authenticated by browser session or caller-supplied role.
    if (not enabled() or request.method != "POST" or not secrets.compare_digest(
            request.headers.get("X-Classroom-Control", ""), settings.CLASSROOM_CONTROL)):
        return HttpResponse(status=404)
    leases = ClassroomLease.objects.select_related("room__booking__instructor__user",
        "room__booking__learner", "room__booking__offer")
    if len(request.body) > 16384:
        return HttpResponse(status=400)
    try:
        msg = json.loads(request.body)
        if msg["op"] == "admit":
            claims = jwt.decode(msg["grant"], settings.CLASSROOM_SECRET, algorithms=["HS256"],
                issuer=getattr(settings, "CLASSROOM_ISSUER", "tcareer-local"),
                options={"require": ["exp", "sub", "iss"]})
            lease = leases.get(pk=UUID(claims["sub"]))
            if (claims["video"]["room"] != str(lease.room_id) or not allowed(lease)
                    or not secrets.compare_digest(lease.proof_digest, digest(msg["proof"]))):
                return HttpResponse(status=403)
            result = {"ok": True}
            if lease.presence_generation > 1:
                result["handoff"] = {"room": str(lease.room_id), "identity": str(lease.pk)}
            return JsonResponse(result)
        if msg["op"] != "observe" or len(msg["members"]) > 64:
            return HttpResponse(status=400)
        present = {(UUID(r), UUID(p)) for r, p in msg["members"]}
        active = {(UUID(r), UUID(p)) for r, p in msg.get("active", [])} & present
        sharing = {(UUID(r), UUID(p)) for r,p in msg.get("sharing",[])} & active
    except (ValueError, TypeError, KeyError, AttributeError, ClassroomLease.DoesNotExist, jwt.PyJWTError):
        return HttpResponse(status=403)
    remove = set(present)
    with transaction.atomic():
        now = timezone.now()
        from .lesson_insights import observe_service, observe_share
        if "active" in msg:
            observe_service(now)
        cutoff = Q(end__lte=now-timedelta(minutes=getattr(settings,"CLASSROOM_GRACE",5)))
        if qa_timing.model():
            cutoff = (cutoff & Q(booking__review_clock__isnull=True)) | qa_timing.expired("booking__review_clock__", now)
        cutoff = (cutoff & Q(booking__extra_until__isnull=True)) | Q(booking__extra_until__lte=now)
        expired = Classroom.objects.filter(cutoff, closed=False, booking__isnull=False)
        # A skipped booking must not leave a room lock behind during the lease
        # scan. Follow booking -> room -> leases, rechecking expiry after a
        # concurrent extension, cancellation or move may have committed.
        candidates = expired.order_by("end", "pk").values_list("pk", "booking_id")[:32]
        for room_id, booking_id in candidates:
            if not scheduled().select_for_update(skip_locked=True).filter(pk=booking_id).exists():
                continue
            room = expired.select_for_update(of=("self",), skip_locked=True, no_key=True).filter(
                pk=room_id, booking_id=booking_id).first()
            if room is None:
                continue
            room.closed = True
            room.activities.filter(state="active").update(state="completed",revision=F("revision")+1)
            room.interaction_state={}
            room.save(update_fields=["closed","interaction_state"])
            revoke_leases(room)
            record(room, "terminated")
        active_users = {}
        for lease in leases.select_for_update(of=("self",)).filter(
                Q(pk__in=[p for _, p in present]) | Q(connected=True)).order_by("pk"):
            pair = (lease.room_id, lease.pk)
            here = pair in present and allowed(lease)
            if here:
                remove.discard(pair)
            here = here and pair in active
            if "sharing" in msg:
                observe_share(lease,now,here and pair in sharing)
            if here and qa_timing.designation(lease.room.booking):
                active_users.setdefault(lease.room.booking_id,set()).add(lease.user_id)
            if here and lease.connected:
                observe_continuation(lease,now)
            elif here != lease.connected:
                record(lease.room, ("reconnected" if lease.joined_before else "joined")
                       if here else "disconnected", lease, verified=now if here else None)
                lease.joined_before |= here
                lease.connected = here
                lease.save(update_fields=["joined_before", "connected"])
        for bid,users in active_users.items():
            if len(users)==2:
                qa_timing.observed_both(bid, timezone.now(), nonblocking=True)
    LessonExtension.objects.filter(status="pending",original_end__lte=now).update(status="expired")
    return JsonResponse({"remove": [[str(r), str(p)] for r, p in remove]})
