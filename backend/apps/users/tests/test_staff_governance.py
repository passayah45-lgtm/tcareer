from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch
import pytest
from django.contrib.auth.models import Permission
from django.db import close_old_connections
from django.test import override_settings
from django.utils import timezone
from apps.audit.models import AuditLog
from apps.profiles.test_academic_library import CONTENT,DESK
from apps.profiles.test_trial_booking import client
from apps.geo.models import Language
from apps.users.staff_models import StaffAppointment,StaffDepartment,StaffIdentityDecision
from apps.users.staff_catalog import TITLES
from apps.users.tests.factories import UserFactory,AdminFactory

pytestmark=pytest.mark.django_db
BASE="/api/v1/staff/"


@pytest.fixture
def setup():
    Language.objects.get_or_create(code="en",defaults={"is_active":True,"is_content_language":True})
    for code in ["academic","finance","executive"]:
        StaffDepartment.objects.get_or_create(code=code,defaults={"name":code.title()})
    root=AdminFactory()
    teacher=UserFactory(role="instructor",is_email_verified=True,is_verified=True)
    return root,teacher


def post(u,path,data,expected):
    response=client(u).post(BASE+path,data,format="json")
    assert response.status_code==expected,response.data
    if expected == 204:
        assert response.content == b""
    return response.data


def attest(u,v,status="verified",expected=204):
    return post(u,"management/identities/",dict(account=str(v.pk),status=status,method="in_person"),expected)


def invite(u,v,role="academic_author",dept="academic",path="",delegation=None,expected=201):
    term = dict(ends_at=(timezone.now()+timedelta(days=7)).isoformat(),reason="Acting editorial manager") if delegation else {}
    result = post(u,"management/appointments/",dict(account=str(v.pk),role=role,department=dept,pathway=path,delegation=delegation or [],**term),expected)
    if expected==201 and result.get("approval"):
        post(AdminFactory(),"management/requests/",dict(pk=result["approval"],action="approve",reason="Independent appointment review"),204)
    return result


def activate(v,row):
    c=client(v);url=f"{BASE}invitations/{row['id']}/"
    r=c.post(url+"review/",{},format="json");assert r.status_code==200,r.data
    assert r.cookies["tc_staff_invite"]["httponly"] and "digest" not in str(r.data)
    r=c.post(url+"accept/",{},format="json");assert r.status_code==200,r.data
    return c,r.data


def test_three_facts_and_revocation_preserve_teacher(setup):
    root,t=setup
    invite(root,t,expected=400)
    t.is_email_verified=False;t.save()
    attest(root,t,expected=400)
    t.is_email_verified=True;t.save();attest(root,t)
    row=invite(root,t);assert client(t).get(DESK).status_code==403
    c,active=activate(t,row);assert c.get(DESK).status_code==200
    work=c.get(BASE+"workspaces/").data["workspaces"];assert "Teaching" in work and "Academic publishing" in work
    post(root,f"appointments/{row['id']}/",dict(state="revoked",reason="End appointment",token=active["token"]),200)
    assert c.get(DESK).status_code==403
    assert c.get(BASE+"workspaces/").data["workspaces"]=={"Teaching":"/instructor/dashboard"}
    assert AuditLog.objects.filter(action="staff.revoke").count()==1


def test_identity_controls_and_isolation(setup):
    root,t=setup
    attest(root,root,expected=403);attest(t,root,expected=403)
    assert client(t).get(BASE+"management/identities/").status_code==403
    attest(root,t);row=invite(root,t);c,_=activate(t,row)
    attest(root,t,"revoked");assert c.get(DESK).status_code==403
    assert StaffAppointment.objects.get(pk=row["id"]).state=="suspended"
    assert StaffIdentityDecision.objects.filter(holder=t).count()==2
    assert c.get(BASE+"management/audit/").status_code==403
    assert AuditLog.objects.filter(action="staff.identity_revoked").exists()


def test_qa_proof_cannot_activate_in_production(setup):
    from apps.users.staff_access import verified
    root,t=setup
    with override_settings(CLASSROOM_LOCAL=True):
        post(root,"management/identities/",dict(account=str(t.pk),status="verified",
            method="qa_fixture",remarks="Disposable local demonstration."),204)
        assert verified(t)
        assert StaffIdentityDecision.objects.get(holder=t).local_qa
    with override_settings(CLASSROOM_LOCAL=False):
        assert not verified(t)
        post(root,"management/identities/",dict(account=str(t.pk),status="verified",method="qa_fixture"),403)
        invite(root,t,expected=400)


def test_reverification_does_not_restore_an_appointment(setup):
    root,t=setup
    attest(root,t)
    c,_=activate(t,invite(root,t))
    attest(root,t,"rejected");attest(root,t)
    assert c.get(DESK).status_code==403
    assert c.get(BASE+"workspaces/").data["workspaces"]=={"Teaching":"/instructor/dashboard"}
    assert list(StaffIdentityDecision.objects.filter(holder=t).order_by("created_at").values_list("status",flat=True))==["verified","rejected","verified"]
    t.refresh_from_db()
    assert t.is_email_verified and t.is_verified and not t.is_staff
    assert AuditLog.objects.filter(action="staff.identity_rejected").count()==1


def test_review_challenge_expires_on_server(setup):
    from time import time
    root,t=setup;attest(root,t);row=invite(root,t)
    c=client(t);url=f"{BASE}invitations/{row['id']}/"
    assert c.post(url+"review/",{},format="json").status_code==200
    with patch("django.core.signing.time.time",return_value=time()+305):
        assert c.post(url+"accept/",{},format="json").status_code==403
    assert StaffAppointment.objects.get(pk=row["id"]).state=="invited"
    activate(t,row)


def test_attestation_audit_failure_cannot_suspend_or_record(setup):
    root,t=setup;attest(root,t);c,row=activate(t,invite(root,t))
    with patch("apps.users.governance.AuditService.record",return_value=None):
        attest(root,t,"revoked",expected=500)
    assert StaffIdentityDecision.objects.filter(holder=t).count()==1
    assert StaffAppointment.objects.get(pk=row["id"]).state=="active"
    assert c.get(DESK).status_code==200


def test_director_delegation_is_not_editorial_power(setup):
    root,t=setup;director=UserFactory(is_email_verified=True);attest(root,director)
    c,_=activate(director,invite(root,director,"academic_director",path="general",delegation=["academic_author"]))
    assert c.get(DESK).status_code==403 and c.get(BASE+"management/academic/").status_code==200
    attest(root,t);invite(director,t,path="business",expected=403);invite(director,t,"academic_director",expected=403)
    invite(director,director,path="general",expected=403)
    invite(director,t,"academic_reviewer",path="general",expected=403)
    invite(director,t,"accountant","finance",expected=403)
    edit,_=activate(t,invite(director,t,path="general"))
    assert edit.post(DESK,{"kind":"resource","content":CONTENT},format="json").status_code==201
    assert edit.post(DESK,{"kind":"resource","content":{**CONTENT,"pathway":"business"}},format="json").status_code==403


def test_invitation_recipient_single_use_and_expiry(setup):
    root,t=setup;attest(root,t);r=invite(root,t)
    url=f"{BASE}invitations/{r['id']}/";c=client(t)
    assert c.post(url+"accept/",{},format="json").status_code==403
    assert client(root).post(url+"review/",{},format="json").status_code==404
    c,_=activate(t,r);assert c.post(url+"accept/",{},format="json").status_code==404
    r=invite(root,t,"academic_reviewer");StaffAppointment.objects.filter(pk=r["id"]).update(invite_until=timezone.now()-timedelta(seconds=1))
    assert c.post(f"{BASE}invitations/{r['id']}/review/",{},format="json").status_code==403


def test_legacy_exception_is_bounded(setup):
    root,t=setup;t.is_staff=True;t.is_email_verified=False;t.is_verified=False;t.save()
    p=Permission.objects.get(content_type__app_label="profiles",codename="add_academicitem")
    t.user_permissions.add(p)
    assert client(t).get(DESK).status_code==403
    row=StaffAppointment.objects.create(holder=t,department_id="academic",state="active",role="academic_author",source="legacy")
    assert client(t).get(DESK).status_code==200
    invite(root,t,"academic_publisher",expected=400)
    post(root,f"appointments/{row.pk}/",dict(state="suspended",reason="Review access",token=str(row.version)),200)
    assert client(t).get(DESK).status_code==403 and t.user_permissions.filter(pk=p.pk).exists()


def test_reserved_role_and_audit_rollback(setup):
    root,t=setup;attest(root,t)
    c,_=activate(t,invite(root,t,"financial_auditor","finance"))
    assert all(not v.capabilities for v in TITLES.values() if v.status=="reserved")
    assert c.get(BASE+"management/overview/").status_code==403 and c.get(DESK).status_code==403
    invite(root,t,"platform_super_admin","executive",expected=403)
    with patch("apps.users.governance.AuditService.record",return_value=None):
        response=invite(root,t,expected=500)
        assert response["code"]=="internal_error"
    assert not StaffAppointment.objects.filter(holder=t,role="academic_author").exists()


def test_last_superadmin_and_privileged_account_edits_are_protected(setup,rf):
    from django.contrib import admin
    from django.core.exceptions import PermissionDenied
    from apps.users.admin import UserAdmin
    from apps.users.models import User
    root,teacher=setup;model_admin=UserAdmin(User,admin.site)
    req=rf.get("/admin/");req.user=root
    root.is_active=False
    with pytest.raises(PermissionDenied):model_admin.save_model(req,root,None,True)
    root.refresh_from_db();assert root.is_active
    req.user=teacher
    assert not model_admin.has_change_permission(req,root)
    assert not model_admin.has_delete_permission(req,root)
    assert "user_permissions" in model_admin.get_readonly_fields(req)


def test_large_staff_directory_is_bounded_and_department_scoped(setup):
    from apps.users.models import User
    root,director=setup;attest(root,director)
    c,_=activate(director,invite(root,director,"academic_director",delegation=["academic_author"]))
    people=User.objects.bulk_create([
        User(email=f"directory-{n:04d}@example.test",full_name=f"Directory {n:04d}",password="!")
        for n in range(1001)
    ])
    StaffAppointment.objects.bulk_create([
        StaffAppointment(holder=p,department_id="academic" if n<1000 else "finance",
            role="academic_author" if n<1000 else "financial_auditor",state="revoked",issuer=root)
        for n,p in enumerate(people)
    ])
    listing=BASE+"management/directory/?q=Directory&sort=name"
    first=c.get(listing).data;last=c.get(listing+"&page=84").data
    assert first["count"]==last["count"]==1000
    assert len(first["results"])==12 and len(last["results"])==4
    assert last["results"][-1]["name"]=="Directory 0999"
    assert c.get(listing+"&department=finance").data["count"]==0
    assert client(root).get(listing).data["count"]==1001


def test_directory_groups_only_visible_posts_without_per_person_queries(setup):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    root, director = setup
    attest(root, director)
    c, _ = activate(director, invite(root, director, "academic_director", delegation=["academic_author"]))
    people = [UserFactory(full_name=f"Scoped test {n}") for n in range(13)]
    visible = StaffAppointment.objects.bulk_create([
        StaffAppointment(holder=p, department_id="academic", role="academic_author", state="revoked", issuer=root)
        for p in people
    ])
    later = StaffAppointment.objects.create(holder=people[0], department_id="academic",
        role="academic_reviewer", state="revoked", issuer=root)
    hidden = StaffAppointment.objects.create(holder=people[1], department_id="finance",
        role="financial_auditor", state="revoked", issuer=root)
    # Make ordering independent of the host clock's timestamp granularity.
    now = timezone.now()
    StaffAppointment.objects.filter(pk__in=[row.pk for row in visible]).update(created_at=now - timedelta(days=2))
    StaffAppointment.objects.filter(pk=later.pk).update(created_at=now - timedelta(days=1))
    StaffAppointment.objects.filter(pk=hidden.pk).update(created_at=now)
    url = BASE + "management/directory/?q=Scoped"
    with CaptureQueriesContext(connection) as calls:
        result = c.get(url).data
    assert result["count"] == 13
    head = result["results"][0]
    assert head["name"] == people[0].full_name
    assert str(head["profile"]) == str(min(visible[0].pk, later.pk))
    assert head["roles"] == ["academic_author", "academic_reviewer"]
    assert all(len(person["departments"]) == 1 for person in result["results"])
    assert "financial_auditor" not in str(result)
    with CaptureQueriesContext(connection) as single:
        assert c.get(url + "&page=2").data["count"] == 13
    assert len(calls) == len(single)
    grouped = [q["sql"] for q in calls if "ARRAY_AGG" in q["sql"]]
    assert len(grouped) == 1
    assert " IN (SELECT" not in grouped[0]
    assert c.get(url + "&department=finance").data["count"] == 0
    assert client(root).get(url).data["results"][0]["name"] == people[1].full_name


@pytest.mark.django_db(transaction=True)
def test_concurrent_decisions_serialize(setup):
    root,t=setup;attest(root,t);_,r=activate(t,invite(root,t))
    barrier=Barrier(2)
    def change(state):
        close_old_connections()
        try:
            barrier.wait(timeout=8)
            return client(root).post(f"{BASE}appointments/{r['id']}/",dict(reason="Test review",token=r["token"],state=state),format="json").status_code
        finally:close_old_connections()
    with ThreadPoolExecutor(max_workers=2) as pool:assert sorted(pool.map(change,["revoked","suspended"]))==[200,409]
