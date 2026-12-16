from datetime import timedelta
from unittest.mock import patch

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.profiles.test_academic_library import CONTENT, create
from apps.users import governance as g
from apps.users.staff_catalog import TITLES
from apps.users.tests.factories import AdminFactory, UserFactory
from apps.users.tests.test_g3_lifecycle import REASON, assignment, change, decide, propose
from apps.users.tests.test_governance_reconciliation import session
from apps.users.tests.test_staff_governance import BASE, activate, attest, invite, post, setup

pytestmark = pytest.mark.django_db
URL = BASE+"management/workspace/"


def person(root):
    actor=UserFactory(role="internal",is_email_verified=True)
    attest(root,actor)
    return actor


def nav(c):
    return c.get(BASE+"workspaces/").json()["data"]["navigation"]["departments"]


def read(c,key,view="summary",status=200,**params):
    r=c.get(URL,dict(scope=str(key),view=view,**params))
    assert r.status_code==status,r.status_code
    assert "no-store" in r["Cache-Control"]
    if status==200:
        return r.json()["data"]


@pytest.mark.parametrize("role",["internal","instructor","student","recruiter"])
def test_neither_classification_nor_staff_is_authority(setup,role):
    root,_=setup
    c=session(UserFactory(role=role,is_staff=True))
    assert not nav(c)
    read(c,"oversight-academic",status=403)
    assert c.post(URL,{},format="json").status_code==403


@pytest.mark.parametrize("dept,role",[("operations","operations_director"),("trust","security_officer"),
                                        ("finance","accountant")])
def test_reserved_holder_not_an_operator(setup,dept,role):
    root,_=setup
    g.StaffDepartment.objects.get_or_create(code=dept,defaults={"name":dept.title()})
    actor=person(root)
    item=invite(root,actor,role,dept)
    activate(actor,item)
    c=session(actor)
    assert not TITLES[role].capabilities and not nav(c)
    read(c,item["id"],status=403)
    read(c,"oversight-"+dept,status=403)


def test_executive_no_implicit_finance_or_exports(setup):
    root,_=setup
    for code in ("operations","trust"):
        g.StaffDepartment.objects.get_or_create(code=code,defaults={"name":code.title()})
    c=session(root)
    assert {x["department"] for x in nav(c)}=={"academic","operations","trust"}
    assert read(c,"oversight-trust")["staff"]["assignments"]==0
    assert "curriculum" not in read(c,"oversight-operations")
    read(c,"oversight-finance",status=403)
    read(c,"oversight-academic","export",403)
    read(c,"oversight-academic",status=400,export="csv")
    read(session(UserFactory(role="admin",is_staff=True)),"oversight-trust",status=403)


def test_two_scopes_no_cross_path_search_or_draft_disclosure(setup):
    root,_=setup
    actor=person(root)
    director=assignment(root,actor,"academic_director",pathway="general")
    author=assignment(root,actor,pathway="business")
    other=person(root)
    staff=assignment(root,other,pathway="general")
    item=create(other)
    mine=create(actor,content={**CONTENT,"pathway":"business","title":"Meeting minutes"})
    propose(root,person(root),pathway="business")
    c=session(actor)
    assert {x["key"] for x in nav(c)}=={str(director.pk),str(author.pk)}
    with CaptureQueriesContext(connection) as queries:
        report=read(c,director.pk)
    assert len(queries)<=32
    assert report["staff"]["assignments"]==2 and report["staff"]["pending"]==0
    assert report["curriculum"]["states"]=={"draft":1} and "greetings" not in str(report)
    assert len(read(c,director.pk,"team"))==2
    assert not read(c,director.pk,"team",q="foreign-actor")
    assert read(c,director.pk,"history")
    read(c,director.pk,"materials",403)
    read(c,staff.pk,"summary",403)
    read(c,author.pk,"team",403)
    read(c,author.pk,"export",403)
    assert not read(c,author.pk,"materials",q="greetings")
    assert read(c,author.pk)["content"]["pending"]==1
    rows=read(c,author.pk,"pending")
    assert [x["id"] for x in rows]==[str(mine["id"])]
    assert str(item["id"]) not in str(rows) and "guidance" not in str(rows)
    assert read(c,author.pk,"history")[0]["action"]=="create"
    assert c.get("/api/v1/platform/management/dashboard/").status_code==403
    change(root,author,"offboard")
    read(c,author.pk,status=403)
    read(c,director.pk,status=403)
    assert not nav(c)


def test_scoped_reviewer_and_publisher_no_private_answer_keys(setup):
    root,_=setup
    owner=person(root)
    assignment(root,owner,pathway="general")
    item=create(owner)
    reviewer=person(root)
    review=assignment(root,reviewer,"academic_reviewer",pathway="general")
    publisher=person(root)
    release=assignment(root,publisher,"academic_publisher",pathway="general")
    c=session(reviewer)
    assert c.get(BASE+"management/directory/").status_code==403
    assert c.post(URL,{},format="json").status_code==403
    read(c,review.pk,"team",403)
    assert not read(c,review.pk,"materials")
    from apps.profiles.test_academic_library import DESK
    from apps.users.tests.test_staff_governance import client
    def act(user,action,old):
        r=client(user).post(DESK+str(item["id"])+"/",dict(action=action,token=old["token"]),format="json")
        assert r.status_code==200
        return r.data
    submitted=act(owner,"submit",item)
    content=read(c,review.pk)["content"]
    assert content["pending"]==1 and content["next"][0]["id"]==str(item["id"])
    assert "expected" not in str(content) and "guidance" not in str(content)
    assert "expected" not in str(read(c,review.pk,"pending"))
    approved=act(reviewer,"approve",submitted)
    assert not read(c,review.pk,"pending")
    assert read(c,review.pk,"history")[0]["action"]=="approve"
    assert len(read(session(publisher),release.pk,"pending"))==1
    act(publisher,"publish",approved)
    assert read(session(publisher),release.pk)["content"]["published"]==1


def test_exact_delegation_expiry_then_appointment_expiry(setup):
    root,_=setup
    actor=person(root)
    end=timezone.now()+timedelta(hours=2)
    lead=assignment(root,actor,"academic_director",pathway="general",ends_at=(end+timedelta(hours=1)).isoformat())
    grant=change(root,lead,"delegate",roles=["academic_author"],ends_at=end.isoformat())
    decide(AdminFactory(),grant.pk)
    propose(root,person(root),pathway="general")
    c=session(actor)
    assert read(c,lead.pk)["delegated"]==["academic_author"]
    assert read(c,lead.pk,"pending")[0]["can_decide"]
    with patch("django.utils.timezone.now",return_value=end):
        assert not read(c,lead.pk)["delegated"]
        assert not read(c,lead.pk,"pending")[0]["can_decide"]
    with patch("django.utils.timezone.now",return_value=end+timedelta(hours=1)):
        read(c,lead.pk,status=403)
        assert not nav(c)


def test_transfer_and_departure_preserve_external_role(setup):
    root,teacher=setup
    attest(root,teacher)
    g.StaffDepartment.objects.get_or_create(code="operations",defaults={"name":"Operations"})
    prior=assignment(root,teacher,"platform_administrator")
    c=session(teacher)
    move=post(root,"management/appointments/",dict(account=teacher.pk,department="operations",
        role="platform_administrator",kind="transfer",predecessor=prior.pk,reason=REASON),201)
    decide(AdminFactory(),move["approval"])
    read(c,move["id"],status=403)
    assert "curriculum" not in read(c,prior.pk)
    activate(teacher,move)
    read(c,prior.pk,status=403)
    assert read(c,move["id"])["context"]["department"]=="operations"
    read(c,"oversight-operations",status=403)
    change(root,g.managers(teacher).get(),"offboard")
    assert not nav(c)
    assert "Course instructor" in c.get(BASE+"workspaces/").json()["data"]["navigation"]["links"]


def test_tenant_administration_is_not_departmental_authority(setup):
    from apps.organizations.models import Organization, OrganizationMembership
    root,teacher=setup
    org=Organization.objects.create(name="Academic",organization_type="company",status="active")
    OrganizationMembership.objects.create(organization=org,user=teacher,role="company_admin")
    c=session(teacher)
    assert not nav(c)
    read(c,"oversight-academic",status=403)
    read(c,org.pk,"team",403)
    attest(root,teacher)
    own=assignment(root,teacher,"academic_director",pathway="general")
    read(c,own.pk,"team",400,organization=org.pk)
    assert len(read(c,own.pk,"team"))==1


def test_material_paging_and_history_filter_before_projection(setup):
    root,_=setup
    u=person(root)
    other=person(root)
    own=assignment(root,u,pathway="general")
    assignment(root,other,pathway="general")
    create(other,content={**CONTENT,"title":"Other person's work"})
    for i in range(13):
        create(u,content={**CONTENT,"title":f"Local exercise {i}"})
    c=session(u)
    assert read(c,own.pk)["content"]["total"]==13
    first=read(c,own.pk,"materials")
    last=read(c,own.pk,"materials",page=2)
    assert len(first)==12 and len(last)==1
    assert len({r["id"] for r in first+last})==13
    assert not read(c,own.pk,"materials",q="Other person")
    assert not read(c,own.pk,"history",q="publish")
    assert len(read(c,own.pk,"history",q="create",page=2))==1


def test_revoked_proof_cuts_live_department_session_without_deleting_work(setup):
    from apps.profiles.education_models import AcademicItem
    root,_=setup
    u=person(root)
    post=assignment(root,u,pathway="general")
    material=create(u)
    c=session(u)
    assert read(c,post.pk,"materials")
    attest(root,u,"revoked")
    for view in ("summary","materials","history"):
        read(c,post.pk,view,403)
    assert not nav(c)
    assert AcademicItem.objects.filter(pk=material["id"],author=u).exists()
    post.refresh_from_db()
    assert post.state=="suspended"


def test_department_does_not_confer_notifications_or_enterprise_downloads(setup):
    from uuid import uuid4
    from django.urls import reverse
    from apps.notifications.models import Notification, NotificationType, NotificationCategory
    from apps.organizations.models import Organization
    root,_=setup
    director=person(root)
    employee=person(root)
    lead=assignment(root,director,"academic_director",pathway="general")
    assignment(root,employee,pathway="general")
    message=Notification.objects.create(recipient=employee,notification_type=NotificationType.WELCOME,
        title="G5 confidential recipient marker",body="Recipient only",category=NotificationCategory.SECURITY)
    c=session(director)
    assert len(read(c,lead.pk,"team"))==2
    notices=reverse("notifications:list")
    assert message.title.encode() in session(employee).get(notices).content
    assert message.title.encode() not in c.get(notices).content
    assert c.post(reverse("notifications:read",args=[message.pk]),{},format="json").status_code==404
    message.refresh_from_db()
    assert not message.is_read
    tenant=Organization.objects.create(name="Academic",organization_type="company",status="active")
    assert c.get(reverse("organizations:enterprise-exports",args=[tenant.pk])).status_code==403
    assert c.get(reverse("organizations:enterprise-export-download",args=[tenant.pk,uuid4()])).status_code==403
