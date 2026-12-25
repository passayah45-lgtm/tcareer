from datetime import timedelta
from uuid import uuid4

import jwt
import pytest
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from django.utils import timezone
from rest_framework.test import APIClient
from apps.profiles.classroom_models import Classroom, ClassroomEvent
from apps.profiles.test_teaching_calendar import calendar_offer_fixture  # noqa: F401
from apps.profiles.test_lesson_management import booked_lesson_fixture, payload, post, proposal, url  # noqa: F401
from apps.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def ready(setup, settings, monkeypatch):
    b, learner, teacher, _ = setup
    now = timezone.now()
    settings.CLASSROOM_LOCAL = True
    settings.CLASSROOM_SIGNAL_URL = "ws://localhost:7890"
    settings.CLASSROOM_SECRET = "s" * 64
    settings.CLASSROOM_CONTROL = "c" * 64
    # Move only the authoritative clock, not immutable booking terms.
    monkeypatch.setattr(timezone, "now", lambda: b.start - timedelta(minutes=4))
    return b, learner, teacher, now


def logged(user, family=None):
    c = APIClient()
    c.force_authenticate(user, token={"sid":family or uuid4().hex,"exp":int((timezone.now()+timedelta(hours=1)).timestamp())})
    return c


def join(b, user):
    return logged(user).post(url(b)+"classroom/", {}, format="json")


def gate(msg):
    return APIClient().post("/api/v1/english/classroom/media-gate/", msg, format="json", HTTP_X_CLASSROOM_CONTROL="c"*64)


def test_participants_and_isolation(ready):
    b, learner, teacher, _ = ready
    assert APIClient().post(url(b)+"classroom/").status_code == 401
    assert join(b,UserFactory(role="student")).status_code == 404
    for actor in [learner,teacher]:
        result=join(b,actor)
        assert result.status_code==200
        grant=jwt.decode(result.data["token"],"s"*64,algorithms=["HS256"],options={"verify_exp":False,"verify_nbf":False})
        assert grant["video"]["canPublishSources"]==["camera","microphone"]
        assert not grant["video"]["canPublishData"] and grant["exp"]-grant["nbf"]<=90
        assert "@" not in str(grant) and result.cookies["tc_classroom"]["httponly"]
    assert Classroom.objects.count()==1


def test_free_pilot_admission_needs_both_members_and_distinct_issuer(ready, settings):
    b, learner, teacher, _ = ready
    settings.CLASSROOM_LOCAL = False
    settings.FREE_PILOT = True
    settings.PILOT_LIVE = False
    settings.PILOT_ACCOUNTS = {str(learner.pk)}
    assert join(b, learner).status_code == 404
    settings.PILOT_LIVE = True
    settings.PILOT_TURN_URL = "turns:relay.example.test:5349?transport=tcp"
    settings.PILOT_TURN_SECRET = "a"*64
    settings.CLASSROOM_ISSUER = "tcareer-pilot"
    settings.CLASSROOM_SIGNAL_URL = "wss://pilot.example.test"
    assert join(b, learner).status_code == 403
    settings.PILOT_ACCOUNTS.add(str(teacher.pk))
    for actor in (learner, teacher):
        response = join(b, actor)
        assert response.status_code == 200
        grant = response.data
        relay, = grant["ice_servers"]
        assert relay["urls"] == [settings.PILOT_TURN_URL]
        assert relay["username"].endswith(":" + str(grant["lease"]))
        assert settings.PILOT_TURN_SECRET not in str(grant)
        jwt.decode(grant["token"], settings.CLASSROOM_SECRET, algorithms=["HS256"],
                   issuer="tcareer-pilot", options={"verify_exp":False, "verify_nbf":False})
    settings.PILOT_ACCOUNTS.remove(str(learner.pk))
    assert join(b, teacher).status_code == 403


def test_verification_window_rechecks_effective_lesson_before_admission(ready):
    b, learner, teacher, _ = ready
    # A change after confirmation leaves the instructor verified at join time,
    # but the scheduled lesson would run 15 minutes past expiry.
    with timezone.override(timezone.get_fixed_timezone(-555)):
        b.instructor.verified_until = timezone.localdate()
        b.instructor.save(update_fields=["verified_until"])
        for actor in (learner, teacher):
            assert join(b, actor).status_code == 403
        assert not Classroom.objects.exists()
        b.instructor.verified_until += timedelta(days=1)
        b.instructor.save(update_fields=["verified_until"])
        assert join(b, learner).status_code == 200


def test_clock_and_expiration(ready,monkeypatch):
    b, learner, _, _ = ready
    for instant in [b.start-timedelta(minutes=11),b.end,b.end+timedelta(seconds=1)]:
        monkeypatch.setattr(timezone,"now",lambda:instant)
        assert join(b,learner).status_code==403
    monkeypatch.setattr(timezone,"now",lambda:b.end-timedelta(seconds=10))
    assert join(b,learner).status_code==200


def test_presentation_is_bound_to_participant_room_and_current_session(ready,monkeypatch):
    from unittest.mock import MagicMock
    import json
    b, learner, teacher, _ = ready
    guard = MagicMock()
    guard.return_value.__enter__.return_value.status=204
    monkeypatch.setattr("apps.profiles.classroom.urlopen",guard)
    root=url(b)+"classroom/"
    for actor, partner in [(teacher,learner),(learner,teacher)]:
        client=logged(actor)
        lease=client.post(root).data["lease"]
        target=root+lease+"/presentation/"
        def perform(c, **extra):
            return c.post(target,{"action":"start",**extra},format="json").status_code
        assert perform(APIClient())==401 and perform(logged(partner))==404
        assert perform(logged(actor))==403
        assert perform(client, room="different")==400
        assert perform(client)==204
        assert json.loads(guard.call_args.args[0].data)=={"room":str(Classroom.objects.get().pk),"identity":lease,"action":"start"}
        assert client.post(root).status_code==200
        assert perform(client)==403
    assert guard.call_count==2


def test_cancel_active_members(ready):
    b,learner,teacher,_=ready
    pair=[[str(joined.data["lease"])] for joined in [join(b,teacher),join(b,learner)]]
    members=[[str(Classroom.objects.get().pk),p] for [p] in pair]
    assert gate({"op":"observe","members":members,"active":members}).json()=={"remove":[]}
    assert ClassroomEvent.objects.filter(kind="joined").count()==2
    assert post(b,teacher,payload(b,teacher,"cancel",reason="Local fixture",urgent=True)).status_code==200
    assert Classroom.objects.get().closed and join(b,learner).status_code==403
    assert sorted(gate({"op":"observe","members":members}).json()["remove"])==sorted(members)


@pytest.mark.django_db(transaction=True)
def test_expiry_skips_busy_booking_without_pinning_room(ready, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from django.db import connections, transaction
    from apps.profiles.booking_models import TrialBooking

    b, _, teacher, _ = ready
    client = logged(teacher)
    root = url(b) + "classroom/"
    lease = client.post(root).data["lease"]
    room = Classroom.objects.get(booking=b)
    members = [[str(room.pk), lease]]
    assert gate({"op":"observe", "members":members, "active":members}).json() == {"remove":[]}
    monkeypatch.setattr(timezone, "now", lambda: b.end + timedelta(minutes=6))
    skipped, release = Event(), Event()

    def sweep():
        try:
            with transaction.atomic():
                result = gate({"op":"observe", "members":[], "active":[]})
                assert result.status_code == 200
                skipped.set()
                assert release.wait(15)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=1) as pool, transaction.atomic():
        # A presentation request already owns the booking. The observer must not
        # retain its room lock while it moves on to the participant lease scan.
        TrialBooking.objects.select_for_update().get(pk=b.pk)
        pending = pool.submit(sweep)
        try:
            assert skipped.wait(15)
            with transaction.atomic():
                assert not Classroom.objects.select_for_update(nowait=True).get(pk=room.pk).closed
                # Release the probe before the observer checks its deferred event FK.
                transaction.set_rollback(True)
        finally:
            release.set()
        pending.result(timeout=15)
        assert client.post(root+lease+"/presentation/", {"action":"stop"}, format="json").status_code == 403

    for _ in range(2):
        assert gate({"op":"observe", "members":members}).json() == {"remove":members}
    room.refresh_from_db()
    assert room.closed and ClassroomEvent.objects.filter(room=room, kind="terminated").count() == 1
    assert client.post(root+lease+"/renew/").status_code == 403


@pytest.mark.django_db(transaction=True)
def test_active_media_observation_commits_while_cancellation_waits_on_lease(ready, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from time import monotonic, sleep
    from django.db import connection, connections
    from apps.notifications.models import Notification
    from apps.profiles import classroom

    b, learner, teacher, _ = ready
    root = url(b) + "classroom/"
    client = logged(learner)
    grant = client.post(root)
    lease = grant.data["lease"]
    room = Classroom.objects.get()
    members = [[str(room.pk), lease], [str(room.pk), join(b, teacher).data["lease"]]]
    command = payload(b, teacher, "cancel", reason="QA cancellation", urgent=True)
    observing = Event()
    record = classroom.record

    def record_then_wait(room, kind, *args, **kwargs):
        record(room, kind, *args, **kwargs)
        if kind != "joined" or observing.is_set():
            return
        observing.set()
        # Release the observer only once PostgreSQL confirms another backend is
        # actually waiting for this transaction. The FK check runs at commit.
        deadline = monotonic() + 15
        with connection.cursor() as cur:
            while monotonic() < deadline:
                cur.execute("SELECT EXISTS (SELECT FROM pg_stat_activity WHERE "
                            "datname=current_database() AND pg_backend_pid()=ANY(pg_blocking_pids(pid)))")
                if cur.fetchone()[0]:
                    return
                sleep(.01)
        pytest.fail("Cancellation did not wait for the active observation")

    monkeypatch.setattr(classroom, "record", record_then_wait)

    def observe():
        try:
            return gate({"op":"observe","members":members,"active":members}).json()
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=1) as pool:
        result = pool.submit(observe)
        assert observing.wait(15)
        assert post(b, teacher, command).status_code == 200
        assert result.result(timeout=15) == {"remove":[]}
    assert post(b, teacher, command).status_code == 200
    room.refresh_from_db()
    b.refresh_from_db()
    assert b.status == "cancelled" and room.closed
    assert b.activity.filter(kind="cancelled").count() == 1
    assert ClassroomEvent.objects.filter(room=room, kind="access_revoked").count() == 1
    assert Notification.objects.filter(recipient=learner, notification_type="trial_lesson_activity",
                                       action_url=f"/language-learning/lessons/{b.pk}").count() == 1
    assert sorted(gate({"op":"observe","members":members}).json()["remove"]) == sorted(members)
    assert client.post(root+lease+"/renew/").status_code == 403
    assert client.post(root).status_code == 403


def test_failed_cancellation_rolls_back_classroom_revocation(ready, monkeypatch):
    from apps.notifications.models import Notification
    from apps.profiles import lesson_management
    from apps.profiles.classroom_models import ClassroomLease

    b, learner, teacher, _ = ready
    grant = join(b, learner)
    command = payload(b, teacher, "cancel", reason="QA rollback", urgent=True)
    notice_count = Notification.objects.count()
    original_version = b.version
    def fail(*args, **kwargs):
        raise RuntimeError("Controlled failure after classroom revocation")
    with monkeypatch.context() as patch:
        patch.setattr(lesson_management, "notify_other", fail)
        failed = post(b, teacher, command)
        assert failed.status_code == 500 and b"Controlled failure" not in failed.content
    b.refresh_from_db()
    assert (b.status, b.version) == ("confirmed", original_version)
    assert not Classroom.objects.get().closed
    assert not ClassroomLease.objects.get(pk=grant.data["lease"]).revoked
    assert not ClassroomEvent.objects.filter(kind__in=["terminated","access_revoked"]).exists()
    assert not b.activity.filter(kind="cancelled").exists()
    assert Notification.objects.count() == notice_count
    assert post(b, teacher, command).status_code == 200


def test_accepted_change_closes_only_old_generation(ready,settings,monkeypatch):
    from datetime import datetime
    b,learner,teacher,original_now=ready
    # Enter early only in this fixture so both actions obey the real booking cutoff.
    monkeypatch.setattr(timezone,"now",lambda:original_now)
    class JwtFixtureClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return original_now.astimezone(tz)
    settings.CLASSROOM_EARLY_LEARNER=60*96
    admission=join(b,learner)
    monkeypatch.setattr(jwt.api_jwt,"datetime",JwtFixtureClock)
    assert admission.status_code==200
    member=[str(Classroom.objects.get().pk),admission.data["lease"]]
    assert gate({"op":"observe","members":[member],"active":[member]}).json()=={"remove":[]}
    entry={"op":"admit","grant":admission.data["token"],"proof":admission.cookies["tc_classroom"].value}
    assert gate(entry).status_code==200
    p=proposal(b,teacher)
    assert not Classroom.objects.get().closed
    assert post(b,learner,payload(b,learner,"accept",proposal=p)).status_code==200
    assert Classroom.objects.get().closed
    assert gate(entry).status_code==403
    assert gate({"op":"observe","members":[member]}).json()=={"remove":[member]}


def test_gate_is_private_and_leave_is_owner_bound(ready):
    b,learner,teacher,_=ready
    c=logged(learner)
    adm=c.post(url(b)+"classroom/",{},format="json")
    target=url(b)+"classroom/"+adm.data["lease"]+"/leave/"
    assert logged(teacher).post(target).status_code==404
    assert logged(learner).post(target).status_code==403
    left=c.post(target)
    assert left.status_code==204 and left.content==b""
    assert c.post(target).status_code==204 and ClassroomEvent.objects.filter(kind="left").count()==1
    assert APIClient().post("/api/v1/english/classroom/media-gate/").status_code==404
    assert gate({"op":"admit","grant":"invalid","proof":"invalid"}).status_code==403


def test_page_wakeup_fetch_is_private_metadata_only(ready):
    b, learner, teacher, _=ready
    client=logged(learner)
    root=url(b)+"classroom/"
    path=root+client.post(root).data["lease"]+"/pages/"
    result=client.get(path)
    assert result.status_code==200 and "no-store" in result["Cache-Control"]
    assert set(result.data)=={"active","generation","version","pending","drained","pages","permissions"}
    assert set(result.data["pages"][0])=={"number","title","revision","modified_at","background"}
    assert result.data["pages"][0]["background"]=="white"
    assert logged(teacher).get(path).status_code==404
    assert logged(learner).get(path).status_code==403
    assert APIClient().get(path).status_code==401
    assert client.post(root).status_code==200
    assert client.get(path).status_code==403


def test_replacement_status_is_private_and_participant_specific(ready):
    b,l,t,_=ready
    root=url(b)+"classroom/"
    first,second,teacher=logged(l),logged(l),logged(t)
    old=first.post(root).data["lease"]
    path=root+old+"/status/"
    teacher_lease=teacher.post(root).data["lease"]
    assert first.get(path).data=={"replaced":False}
    assert second.get(path).status_code==403
    assert teacher.get(path).status_code==404
    assert APIClient().get(path).status_code==401
    assert second.post(root).status_code==200
    response=first.get(path)
    assert response.data=={"replaced":True} and "no-store" in response["Cache-Control"]
    assert teacher.get(root+teacher_lease+"/status/").data=={"replaced":False}
    assert teacher.post(root+teacher_lease+"/renew/").status_code==200
    assert Classroom.objects.filter(booking=b).count()==1


@pytest.mark.parametrize("teacher_first",[True,False])
def test_current_peer_presence_and_explicit_departure(ready,teacher_first):
    b,l,t,_=ready
    a,c=(logged(u) for u in ((t,l) if teacher_first else (l,t)))
    root=url(b)+"classroom/"
    first=a.post(root)
    assert first.data["peer_presence"]=={"state":"waiting","media_tag":None}
    def act(client,g,op):
        return client.post(root+g.data["lease"]+"/"+op+"/")
    def snapshot():
        result=act(a,first,"renew").data["peer_presence"]
        assert set(result)=={"state","media_tag"}
        return result
    second=c.post(root)
    assert snapshot()["state"]=="connecting"
    room=str(Classroom.objects.get().pk)
    x,y=([room,g.data["lease"]] for g in (first,second))
    def observe(*peers):
        return gate({"op":"observe","members":peers,"active":peers}).json()
    observe(x,y)
    current=snapshot()
    assert current["state"]=="connected" and current["media_tag"]!=second.data["lease"]
    observe(x)
    assert snapshot()["state"]=="interrupted"
    observe(x,y)
    assert snapshot()["state"]=="rejoined"
    assert act(a,second,"depart").status_code==404
    assert act(c,second,"depart").status_code==204
    assert act(c,second,"depart").status_code==204
    observe(x,y)
    assert snapshot()["state"]=="left"
    third=c.post(root)
    assert third.data["returning"] is True
    assert snapshot()["state"]=="reconnecting"
    z=[room,third.data["lease"]]
    observe(x,y,z)
    assert snapshot()["state"]=="rejoined" and snapshot()["media_tag"]!=current["media_tag"]
    assert act(c,second,"release").status_code==204 and snapshot()["state"]=="rejoined"
    assert act(c,third,"release").status_code==204
    assert snapshot()["state"]=="interrupted"
    assert act(c,third,"depart").status_code==403
    assert ClassroomEvent.objects.filter(kind="explicit_leave").count()==1

@pytest.mark.parametrize("case", ["expired_grant","wrong_proof","ended_login","suspended_teacher","disabled_account","superseded_lease"])
def test_gate_denials(ready,case):
    from datetime import UTC, datetime
    b,learner,_,_=ready
    sid=uuid4().hex
    c=logged(learner,sid)
    result=c.post(url(b)+"classroom/",{},format="json")
    # The room policy clock is frozen in this fixture. JWT validation uses real UTC.
    claims=jwt.decode(result.data["token"],"s"*64,algorithms=["HS256"],options={"verify_nbf":False,"verify_exp":False})
    real=datetime.now(UTC)
    claims.update(nbf=int(real.timestamp())-1, exp=int(real.timestamp())+60)
    def message():
        return {"op":"admit","grant":jwt.encode(claims,"s"*64,algorithm="HS256"),
                "proof":result.cookies["tc_classroom"].value}
    assert gate(message()).status_code==200
    if case=="wrong_proof":
        assert gate({**message(),"proof":"other-browser"}).status_code==403
        return
    if case=="expired_grant":
        claims["exp"]=int(real.timestamp())-1
    elif case=="ended_login":
        marker=OutstandingToken.objects.create(user=learner,jti="session:"+sid,token="",expires_at=real+timedelta(hours=1))
        BlacklistedToken.objects.create(token=marker)
    elif case=="suspended_teacher":
        b.instructor.verification_status="suspended"
        b.instructor.save(update_fields=["verification_status"])
    elif case=="disabled_account":
        learner.is_active=False
        learner.save(update_fields=["is_active"])
    else:
        assert join(b,learner).status_code==200
    assert gate(message()).status_code==403


def test_ended_room_is_not_a_booking_outcome(ready,monkeypatch):
    b,learner,_,_=ready
    assert join(b,learner).status_code==200
    monkeypatch.setattr(timezone,"now",lambda:b.end+timedelta(minutes=6))
    assert gate({"op":"observe","members":[]}).status_code==200
    assert Classroom.objects.get().closed and ClassroomEvent.objects.filter(kind="terminated").count()==1
    b.refresh_from_db()
    assert b.status=="confirmed"


def test_active_dashboard_classifies_without_changing_booking(ready,monkeypatch):
    from apps.profiles.test_lesson_management import ROOT
    b,learner,teacher,_=ready
    student,instructor=logged(learner),logged(teacher)
    def cards(c,view):
        return [row for row in c.get(ROOT,{"view":view}).data["results"] if row["id"]==str(b.pk)]
    for c in [student,instructor]:
        assert cards(c,"upcoming") and not cards(c,"in_progress")
    monkeypatch.setattr(timezone,"now",lambda:b.start)
    for c in [student,instructor]:
        card,=cards(c,"in_progress")
        assert card["classroom_open"] and not card["returning"] and card["classroom_until"]==b.end
        assert not cards(c,"upcoming")
    assert not cards(logged(UserFactory(role="student")),"in_progress")
    admission=student.post(url(b)+"classroom/").data
    members=[[str(Classroom.objects.get().pk),admission["lease"]]]
    assert gate({"op":"observe","members":members,"active":members}).status_code==200
    assert student.post(url(b)+"classroom/"+admission["lease"]+"/depart/").status_code==204
    assert cards(student,"in_progress")[0]["returning"]
    assert not cards(instructor,"in_progress")[0]["returning"]
    assert student.post(url(b)+"classroom/").status_code==200 and Classroom.objects.count()==1
    monkeypatch.setattr(timezone,"now",lambda:b.end+timedelta(hours=1))
    for c in [student,instructor]:
        assert not cards(c,"in_progress") and not cards(c,"completed")
        assert cards(c,"past")[0]["status"]=="confirmed"


def test_renewal_precedes_lease_expiry_and_requires_same_login(ready,monkeypatch):
    from apps.profiles.classroom_models import ClassroomLease
    b,learner,_,_=ready
    c=logged(learner,"stable")
    a=c.post(url(b)+"classroom/",{},format="json")
    assert a.data["end"]==b.end and a.data["access_end"]==b.end+timedelta(minutes=5)
    lease=ClassroomLease.objects.get(pk=a.data["lease"])
    before=lease.auth_until
    # Reproduce a five-minute access token while the scheduled lesson is in progress.
    short=timezone.now()+timedelta(minutes=5)
    c.force_authenticate(learner,token={"sid":"stable","exp":int(short.timestamp())})
    target=url(b)+"classroom/"+str(lease.pk)+"/renew/"
    response=c.post(target)
    assert response.status_code==200 and 238<=response.data["refresh_after"]<=240
    at=timezone.now()+timedelta(seconds=response.data["refresh_after"]+1)
    monkeypatch.setattr(timezone,"now",lambda:at)
    assert logged(learner).post(target).status_code==403
    assert logged(learner,"stable").post(target).status_code==200
    lease.refresh_from_db()
    assert lease.auth_until>short and lease.auth_until>before


def test_reconnect_grace_requires_prior_active_media_and_same_login(ready,monkeypatch):
    b,learner,teacher,_=ready
    c=logged(learner)
    a=c.post(url(b)+"classroom/",{},format="json")
    members=[[str(Classroom.objects.get().pk),a.data["lease"]]]
    assert gate({"op":"observe","members":members,"active":[]}).json()=={"remove":[]}
    assert not ClassroomEvent.objects.filter(kind="joined").exists()
    assert gate({"op":"observe","members":members,"active":members}).json()=={"remove":[]}
    monkeypatch.setattr(timezone,"now",lambda:b.end+timedelta(seconds=30))
    assert c.get(url(b)).data["entry_state"]=="wrap_up"
    from apps.profiles.test_lesson_management import ROOT
    card=c.get(ROOT,{"view":"in_progress"}).data["results"][0]
    assert card["classroom_open"] and card["returning"] and card["entry_state"]=="wrap_up"
    assert card["classroom_until"]==a.data["access_end"]
    assert not logged(teacher).get(ROOT,{"view":"in_progress"}).data["results"]
    assert logged(learner).get(url(b)).data["entry_state"]=="ended"
    assert join(b,teacher).status_code==join(b,learner).status_code==403
    assert c.post(url(b)+"classroom/",{},format="json").status_code==200
    monkeypatch.setattr(timezone,"now",lambda:b.end+timedelta(minutes=5))
    assert not c.get(url(b)).data["classroom_open"]
    assert not c.get(ROOT,{"view":"in_progress"}).data["results"]
    assert c.post(url(b)+"classroom/",{},format="json").status_code==403
