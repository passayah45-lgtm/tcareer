from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.organizations.models import Organization
from apps.users.models import User
from apps.users.staff_models import StaffAppointment
from apps.users.tests.factories import AdminFactory, UserFactory
from apps.users.tests.test_g3_lifecycle import assignment, propose
from apps.users.tests.test_governance_reconciliation import session
from apps.users.tests.test_staff_governance import BASE, attest, client, setup

pytestmark=pytest.mark.django_db
DASH=reverse("platform-management-dashboard")
AUDIT=reverse("platform-audit-search")
DESK=BASE+"management/"


@pytest.mark.parametrize("role",["student","internal","instructor","recruiter"])
def test_direct_admin_reads_deny_unrelated_roles(role):
    c=session(UserFactory(role=role,is_staff=True))
    for view in ("overview","records","health"):
        response=c.get(DASH,{"view":view,"q":"example"})
        assert response.status_code==403 and b"registered" not in response.content
    assert c.get(AUDIT).status_code==403
    assert c.get(DESK+"overview/").status_code==403
    assert not c.get(BASE+"workspaces/").json()["data"]["navigation"]["administration"]


def test_overview_date_windows_and_query_budget(setup):
    root,t=setup
    c=client(root)
    before=User.objects.count()
    now=timezone.now()
    User.objects.filter(pk__in=[root.pk,t.pk]).update(created_at=now-timedelta(days=7))
    old=UserFactory(role="student")
    User.objects.filter(pk=old.pk).update(created_at=now-timedelta(days=10))
    recent=UserFactory(role="student",is_active=False)
    User.objects.filter(pk=recent.pk).update(created_at=now)
    with CaptureQueriesContext(connection) as queries, patch("django.utils.timezone.now",return_value=now):
        response=c.get(DASH,{"view":"overview","days":7})
    assert response.status_code==200 and "no-store" in response["Cache-Control"]
    assert len(queries)<=14, len(queries)
    assert response.data["registered"]==before+2 and response.data["learners"]==1
    assert response.data["previous"]==1 and response.data["joined"]==before+1
    assert response.data["submissions"]==0 and response.data["as_of"]
    assert c.get(DASH,{"view":"overview","days":"bad"}).status_code==400
    assert c.get(DASH,{"view":"overview","days":30}).data["joined"]==before+2
    assert c.get(DASH,{"view":"records","group":"learners"}).data["total"]==1
    assert c.post(DASH,{"view":"configuration"}).status_code==405


def test_restricted_and_unavailable_are_not_zero():
    account=UserFactory(role="admin")
    c=client(account)
    assert c.get(DASH,{"view":"overview"}).data["protected"] is None
    assert c.get(DASH,{"view":"records","group":"protected"}).status_code==403
    assert c.get(DASH,{"view":"health"}).status_code==403
    root=client(AdminFactory())
    with patch("common.health._check_storage",side_effect=OSError("secret-config-marker")):
        result=root.get(DASH,{"view":"health"})
    assert result.data["storage"] is None and result.data["scheduled"] is None
    assert result.data["database"] and b"secret-config-marker" not in result.content
    assert not root.get(BASE+"workspaces/").data["navigation"]["administration"]["verification"]
    ops=c.get(reverse("platform-operations"))
    assert not any(r["can_change_access"] for r in ops.data["queues"]["users"]["items"])
    assert "no-store" in ops["Cache-Control"]


def test_audit_allowlist_and_scoped_filters(setup):
    root,_=setup
    correlation,org=uuid4(),uuid4()
    item=AuditLog.objects.create(actor=root,action="staff.accept",target_type="StaffAppointment",
        organization_id=org,target_id=str(uuid4()),metadata={"security_version":2,"department":"academic",
        "correlation":str(correlation),"outcome":"success","token":"confidential-marker",
        "previous":{"status":"invited","key":"confidential-marker"},"result":"active","reason":"confidential-marker"})
    with patch("django.utils.timezone.now",return_value=item.created_at+timedelta(seconds=1)):
        AuditLog.objects.create(actor=root,action="staff.accept",target_type="StaffAppointment",metadata={"reason":"confidential-marker"})
    c=client(root)
    query=dict(correlation=str(correlation),organization=str(org),department="academic",actor=str(root.pk),
               category="staff.",outcome="success",target_id=item.target_id,
               start=timezone.now().date().isoformat(),end=timezone.now().date().isoformat())
    result=c.get(AUDIT,query)
    assert result.data["total"]==1 and "no-store" in result["Cache-Control"]
    metadata=result.data["results"][0]["metadata"]
    assert metadata["previous"]=={"status":"invited"} and metadata["result"]=="active"
    assert b"confidential-marker" not in c.get(AUDIT).content
    assert c.get(AUDIT,{**query,"department":"finance"}).data["total"]==0
    assert c.get(AUDIT,{"actor":"bad"}).status_code==400
    assert c.get(AUDIT,{"limit":1,"page":2,"action":"staff.accept"}).data["results"][0]["id"]==str(item.pk)
    assert c.post(AUDIT,{}).status_code==405


def test_scoped_decisions_search_and_live_revocation(setup):
    root,t=setup
    lead=UserFactory(role="internal",is_email_verified=True)
    foreign=UserFactory(is_email_verified=True,full_name="Hidden colleague")
    for person in (lead,t,foreign):
        attest(root,person)
    post=assignment(root,lead,"academic_director",pathway="general",delegation=["academic_author"],
                    ends_at=(timezone.now()+timedelta(days=2)).isoformat())
    propose(root,t,pathway="general")
    propose(root,foreign,pathway="business")
    c=session(lead)
    assert c.get(DASH,{"view":"records"}).status_code==403 and c.get(AUDIT).status_code==403
    for queue in ("attention","pending"):
        assert c.get(DESK+"requests/",{"queue":queue,"kind":"appoint"}).data["count"]==1
        assert c.get(DESK+"requests/",{"queue":queue,"q":"Hidden colleague"}).data["count"]==0
        assert c.get(DESK+"requests/",{"queue":queue,"department":"finance"}).data["count"]==0
    assert c.get(DESK+"overview/").data["attention"]==1
    assert c.get(DESK+"leadership/").data["pending"]=={"academic":1}
    profiles=c.get(DESK+"directory/").json()["data"]
    assert profiles and all(p["name"]!="Hidden colleague" for p in profiles)
    assert c.get(DESK+"access/",{"profile":profiles[0]["profile"]}).data["count"]==1
    assert not c.get(DESK+"access/",{"profile":StaffAppointment.objects.get(holder=foreign).pk}).data["count"]
    assert c.get(DESK+"access/",{"profile":"bad-id"}).status_code==400
    assert client(root).get(DESK+"overview/").data["attention"]==0
    assert client(AdminFactory()).get(DESK+"overview/").data["attention"]==2
    StaffAppointment.objects.filter(pk=post.pk).update(state="suspended")
    assert c.get(DESK+"requests/").status_code==403
    assert c.get(DESK+"leadership/").status_code==403
    assert "Staff and access" not in c.get(BASE+"workspaces/").data["navigation"]["links"]


def test_enforcement_and_record_pagination(setup):
    root,_=setup
    for i in range(13):
        org=Organization.objects.create(name=f"Test {i}",organization_type="enterprise",created_by=root,
            status="suspended",suspension_origin="platform" if i==0 else "voluntary")
        Organization.objects.filter(pk=org.pk).update(created_at=timezone.now()-timedelta(days=14-i))
    c=client(root)
    result=c.get(DASH,{"view":"overview"})
    assert result.data["voluntary"]==12 and result.data["enforced"]==1
    assert c.get(DASH,{"view":"records","group":"organizations","page":2}).data["results"][0]["name"]=="Test 0"
    assert c.get(DASH,{"view":"records","group":"enforced"}).data["total"]==1
