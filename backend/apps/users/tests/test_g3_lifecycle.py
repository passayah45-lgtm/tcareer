from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch

import pytest
from django.db import connections
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from apps.audit.models import AuditLog
from apps.users import governance as g, lifecycle as life
from apps.users.staff_access import editorial_scopes
from apps.users.staff_models import StaffAppointment as Post, StaffRequest as Request
from apps.users.tests.factories import AdminFactory, UserFactory
from apps.users.tests.test_staff_governance import BASE, DESK, client, activate, attest, setup, post
from apps.users.tests.test_governance_reconciliation import session

pytestmark = pytest.mark.django_db
REASON = "Independent responsibility check"


def propose(root, person, role="academic_author", **fields):
    return post(root, "management/appointments/", dict(account=str(person.pk),department="academic",
                role=role,reason=REASON,**fields),201)


def decide(who, case, decision="approve", expected=204):
    post(who,"management/requests/",dict(pk=str(case),action=decision,reason=REASON),expected)


def assignment(root, person, role="academic_author", **fields):
    row = propose(root,person,role,**fields)
    decide(AdminFactory(),row["approval"])
    activate(person,row)
    return Post.objects.get(pk=row["id"])


def change(root,row,kind,**fields):
    post(root,"management/lifecycle/",dict(post=str(row.pk),token=str(row.version),
         kind=kind,reason=REASON,**fields),204)
    return row.requests.filter(kind=kind,state="pending").first()


def test_founder_cannot_use_personal_admin_as_an_independent_signer(setup, settings):
    import json
    root, member = setup
    root.role = "super_admin"
    root.save(update_fields=["role"])
    second = AdminFactory(role="platform_admin")
    teacher = UserFactory(role="instructor")
    accounts = dict(super_admin=str(root.pk), platform_admin=str(second.pk), instructor=str(teacher.pk))
    settings.FOUNDER_CONTROLLED_ACCOUNTS = json.dumps(accounts)
    with pytest.raises(PermissionDenied):
        g.attest(root, second.pk, "verified", "approved_procedure", "")
    attest(root, member)
    proposal = propose(root, member)
    case = Request.objects.get(pk=proposal["approval"])
    assert not life.for_decision(Request.objects.filter(pk=case.pk), second).exists()
    assert not life.describe(case, second)["can_decide"]
    decide(second, case.pk, expected=403)
    independent = AdminFactory()
    settings.FOUNDER_CONTROLLED_ACCOUNTS = "{"
    decide(independent, case.pk, expected=403)
    settings.FOUNDER_CONTROLLED_ACCOUNTS = json.dumps(accounts)
    decide(independent, case.pk)
    activate(member, proposal)
    row = Post.objects.get(pk=proposal["id"])
    settings.FOUNDER_CONTROLLED_ACCOUNTS = "{"
    g.withdraw(root, row.pk, row.version, "revoked", REASON)
    row.refresh_from_db()
    assert row.state == "revoked"


def test_awaits_independent_approval_and_recipient(setup):
    root, t = setup
    attest(root,t)
    row = propose(root,t)
    decide(root,row["approval"],expected=403)
    decide(t,row["approval"],expected=403)
    assert not client(t).get(BASE+"invitations/").data["count"]
    assert client(t).post(BASE+f"invitations/{row['id']}/review/",{}).status_code==403
    approver=AdminFactory()
    decide(approver,row["approval"])
    assert not g.appointments(t).exists()
    approver.is_active=False
    approver.save()
    assert client(t).post(BASE+f"invitations/{row['id']}/review/",{}).status_code==403
    assert not g.appointments(t).exists()


@pytest.mark.parametrize("value",["withdraw","reject"])
def test_closed_proposal_retains_history(setup,value):
    root,t=setup
    attest(root,t)
    row=propose(root,t)
    decide(root if value=="withdraw" else AdminFactory(),row["approval"],value)
    assert Post.objects.get(pk=row["id"]).state=="revoked"
    assert Request.objects.get(pk=row["approval"]).decision==REASON
    assert not g.appointments(t).exists()


def test_stale_request_expires(setup):
    root,t=setup
    attest(root,t)
    row=propose(root,t)
    Request.objects.filter(pk=row["approval"]).update(deadline=timezone.now())
    decide(AdminFactory(),row["approval"])
    assert Request.objects.get(pk=row["approval"]).state=="expired"
    assert not g.appointments(t).exists()


def test_withdrawal_does_not_replace_approval_or_leave_a_usable_challenge(setup):
    root,t=setup
    attest(root,t)
    row=propose(root,t)
    approver=AdminFactory()
    decide(approver,row["approval"])
    case=Request.objects.get(pk=row["approval"])
    _, challenge=g.invitation(t,row["id"])
    life.decide(root,case.pk,"withdraw","Assignment no longer needed")
    old_time=case.decided_at
    case.refresh_from_db()
    assert case.state=="withdrawn" and case.decision==REASON
    assert case.approver_id==approver.pk and case.decided_at==old_time
    assert not Post.objects.get(pk=row["id"]).invite_digest
    assert challenge and client(t).post(BASE+f"invitations/{row['id']}/review/",{}).status_code==404


def test_mandatory_decision_rollback(setup):
    root,t=setup
    attest(root,t)
    row=propose(root,t)
    with patch.object(g.AuditService,"record",return_value=None):
        decide(AdminFactory(),row["approval"],expected=500)
    assert Request.objects.get(pk=row["approval"]).state=="pending"
    assert not client(t).get(BASE+"invitations/").data["count"]


def test_transfer_preserves_old_until_acceptance(setup):
    root,t=setup
    g.StaffDepartment.objects.get_or_create(code="technology",defaults={"name":"Technology"})
    attest(root,t)
    old=assignment(root,t,"platform_administrator")
    move=post(root,"management/appointments/",dict(account=t.pk,department="technology",
        role="platform_administrator",kind="transfer",predecessor=old.pk,reason=REASON),201)
    decide(AdminFactory(),move["approval"])
    assert g.managers(t).get().pk==old.pk
    activate(t,move)
    assert g.managers(t).get().department_id=="technology"
    old.refresh_from_db()
    assert old.state=="revoked" and old.department_id=="academic"


def test_scoped_delegation_and_no_onward_grant(setup):
    root,t=setup
    attest(root,t)
    leader=assignment(root,t,"academic_director",pathway="general")
    editor=UserFactory(is_email_verified=True)
    attest(root,editor)
    grant=change(root,leader,"delegate",roles=["academic_author"],
                 ends_at=(timezone.now()+timedelta(hours=1)).isoformat())
    assert not g.may_manage(t,editor,"academic","academic_author","general")
    decide(AdminFactory(),grant.pk)
    assert g.may_manage(t,editor,"academic","academic_author","general")
    assert not g.may_manage(t,editor,"academic","academic_author","business")
    assert not g.may_manage(t,editor,"academic","academic_publisher","general")
    assert not g.may_manage(t,editor,"technology","academic_author","general")
    with pytest.raises(PermissionDenied):
        life.change(t,dict(kind="delegate",post=leader.pk,token=leader.version,reason=REASON))
    pending=propose(t,editor,pathway="general")
    decide(root,grant.pk,"revoke")
    assert Post.objects.get(pk=pending["id"]).state=="revoked"
    assert not g.may_manage(t,editor,"academic","academic_author","general")
    assert g.managers(t).exists()


def test_scheduled_post_grant_and_term_expiry(setup):
    root,t=setup
    attest(root,t)
    start=timezone.now()+timedelta(days=1)
    end=start+timedelta(hours=4)
    row=assignment(root,t,"academic_director",kind="acting",starts_at=start.isoformat(),
                   ends_at=end.isoformat(),delegation=["academic_author"])
    assert not g.managers(t).exists()
    with patch("django.utils.timezone.now",return_value=start):
        assert g.managers(t).exists() and life.delegated_roles(row)==["academic_author"]
    with patch("django.utils.timezone.now",return_value=end):
        assert not g.managers(t).exists() and not life.delegated_roles(row)
        assert life.state_of(row)=="expired"


def test_access_review_reinstatement_and_renewal(setup):
    root,t=setup
    attest(root,t)
    initial=timezone.now()+timedelta(days=1)
    row=assignment(root,t,ends_at=initial.isoformat())
    audit=change(root,row,"review",review_due=(initial+timedelta(days=2)).isoformat())
    approver=AdminFactory()
    decide(approver,audit.pk)
    renewal=change(root,row,"renew",ends_at=(initial+timedelta(days=3)).isoformat())
    decide(root,renewal.pk,expected=403)
    decide(approver,renewal.pk)
    row.refresh_from_db()
    assert row.ends_at>initial
    row=g.withdraw(root,row.pk,row.version,"suspended",REASON)
    request=change(root,row,"reinstate")
    assert not g.appointments(t).exists()
    decide(approver,request.pk)
    assert g.appointments(t).exists()
    row.refresh_from_db()
    decide(approver,change(root,row,"review").pk,"remove")
    assert not g.appointments(t).exists() and row.requests.filter(kind="review",state="executed").count()==2


def test_succession_and_reporting(setup):
    root,t=setup
    attest(root,t)
    old=assignment(root,t,"academic_director")
    next_user=UserFactory(is_email_verified=True)
    worker=UserFactory(is_email_verified=True)
    for person in (worker,next_user):
        attest(root,person)
    sub=assignment(root,worker,reports_to=str(old.pk))
    new=assignment(root,next_user,"academic_director",kind="succession",predecessor=str(old.pk))
    sub.refresh_from_db()
    assert sub.state=="active" and sub.reports_to is None
    assert not g.managers(t).exists() and g.managers(next_user).exists()
    change(root,sub,"reporting",lead=new.pk,responsibility="Lesson preparation")
    change(root,sub,"reporting",lead=new.pk,responsibility="Lesson preparation")
    assert AuditLog.objects.filter(action="staff.reporting",target_id=str(sub.pk)).count()==1
    sub.refresh_from_db()
    assert sub.reports_to_id==new.pk


@pytest.mark.parametrize("action",life.EXITS)
def test_departure_existing_session_and_external_rights(setup,action):
    root,t=setup
    attest(root,t)
    staff=assignment(root,t)
    lead=assignment(root,t,"academic_director",delegation=["academic_author"],
                    ends_at=(timezone.now()+timedelta(days=4)).isoformat())
    c=session(t)
    assert c.get(DESK).status_code==200
    editor=UserFactory(is_email_verified=True)
    attest(root,editor)
    sub=assignment(t,editor)
    other=UserFactory(is_email_verified=True)
    attest(root,other)
    pending=propose(t,other)
    decide(AdminFactory(),pending["approval"])
    change(root,staff,action)
    assert c.get(DESK).status_code==403
    assert c.get(BASE+"workspaces/").json()["data"]["workspaces"]=={"Teaching":"/instructor/dashboard"}
    assert not g.appointments(t).exists() and g.appointments(editor).get()==sub
    assert Post.objects.get(pk=pending["id"]).state=="revoked"
    assert lead.requests.filter(kind="delegate",state="revoked").exists()
    assert AuditLog.objects.filter(action="staff.subordinate_review",target_id=str(sub.pk)).exists()
    fresh=assignment(root,t,kind="reappoint")
    assert fresh.pk!=staff.pk and Post.objects.filter(pk=staff.pk,state="revoked").exists()


def test_grant_and_reporting_scopes_end_at_exact_deadline(setup):
    root,t=setup
    attest(root,t)
    lead=assignment(root,t,"academic_director",pathway="general")
    worker=UserFactory(is_email_verified=True)
    attest(root,worker)
    sub=assignment(root,worker,pathway="business")
    with pytest.raises(PermissionDenied):
        life.change(root,dict(post=sub.pk,token=sub.version,kind="reporting",lead=lead.pk,reason=REASON))
    end=timezone.now()+timedelta(hours=1)
    grant=change(root,lead,"delegate",roles=["academic_author"],ends_at=end.isoformat())
    decide(AdminFactory(),grant.pk)
    assert life.delegated_roles(lead)==["academic_author"]
    with patch("django.utils.timezone.now",return_value=end):
        assert not life.delegated_roles(lead) and g.managers(t).exists()


def test_promotion_demotion_and_temporary_access(setup):
    root,t=setup
    attest(root,t)
    old=assignment(root,t)
    lead=assignment(root,t,"academic_director",kind="promote",predecessor=str(old.pk))
    assert g.managers(t).exists() and not editorial_scopes(t)["author"]
    end=timezone.now()+timedelta(hours=1)
    editor=assignment(root,t,"academic_author",kind="demote",predecessor=str(lead.pk),ends_at=end.isoformat())
    c=session(t)
    assert not g.managers(t).exists() and c.get(DESK).status_code==200
    with patch("django.utils.timezone.now",return_value=end):
        assert client(t).get(DESK).status_code==403
    assert editor.pk!=old.pk


def test_offboarding_rollback_and_foreign_control(setup):
    root,t=setup
    attest(root,t)
    row=assignment(root,t)
    unrelated=UserFactory(is_email_verified=True)
    attest(root,unrelated)
    assignment(root,unrelated,"platform_administrator",pathway="general")
    assert client(unrelated).get(BASE+"management/requests/").data["count"]==0
    payload=dict(post=row.pk,token=row.version,kind="offboard",reason=REASON)
    post(unrelated,"management/lifecycle/",payload,403)
    with patch.object(g.AuditService,"record",return_value=None):
        post(root,"management/lifecycle/",payload,500)
    assert g.appointments(t).get().pk==row.pk


@pytest.mark.django_db(transaction=True)
def test_concurrent_approval_one_winner(setup):
    root,t=setup
    attest(root,t)
    item=propose(root,t)
    barrier=Barrier(2)
    def approve(actor):
        try:
            barrier.wait(timeout=10)
            return client(actor).post(BASE+"management/requests/",dict(pk=item["approval"],action="approve",
                                      reason=REASON),format="json").status_code
        finally:
            connections.close_all()
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(approve,[AdminFactory(),AdminFactory()]))==[204,409]
    assert AuditLog.objects.filter(action="staff.request_approved",target_id=str(item["id"])).count()==1
