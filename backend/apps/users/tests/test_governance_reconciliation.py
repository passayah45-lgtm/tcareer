from types import SimpleNamespace
from uuid import UUID

import pytest
from django.contrib.auth.models import Group, Permission
from django.urls import reverse
from rest_framework.test import APIClient

from apps.audit.models import AuditLog
from apps.organizations.models import Cohort, Department, Organization, OrganizationMembership, OrganizationTeam
from apps.users.session_security import SessionRefreshToken
from apps.users.staff_catalog import DEPARTMENTS, TITLES
from apps.users.tests.factories import UserFactory
from apps.users.tests.test_staff_governance import BASE, DESK, attest, invite, post, setup
from common.permission_service import PermissionService as Policy

pytestmark = pytest.mark.django_db
EXPLAIN = BASE + "management/explain/"


def session(user):
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION="Bearer " + str(SessionRefreshToken.for_user(user).access_token))
    return c


def accept(c, row):
    path = BASE + f"invitations/{row['id']}/"
    assert c.post(path + "review/", {}, format="json").status_code == 200
    response = c.post(path + "accept/", {}, format="json")
    assert response.status_code == 200
    return response.data


def revoke(root, row):
    post(root, f"appointments/{row['id']}/", dict(state="revoked", reason="Review", token=row["token"]), 200)


def test_internal_staff_and_independent_revocation(setup):
    root, teacher = setup
    u = UserFactory(role="internal", is_email_verified=True)
    c = session(u)
    desk = BASE + "management/overview/"
    assert c.get(desk).status_code == c.get(DESK).status_code == 403
    attest(root, u)
    first = invite(root, u, "academic_director", path="general", delegation=["academic_author"])
    assert c.get(desk).status_code == 403
    assert session(teacher).post(BASE + f"invitations/{first['id']}/review/", {}, format="json").status_code == 404
    director = accept(c, first)
    assert c.get(desk).status_code == 200
    assert c.get(DESK).status_code == 403
    assert c.get(EXPLAIN, {"account": teacher.pk}).status_code == 403
    assert c.get(BASE + "management/identities/").status_code == 403
    attest(root, teacher)
    invite(u, teacher, path="business", expected=403)
    invite(u, teacher, "accountant", "finance", expected=403)
    invite(u, u, path="general", expected=403)
    author = accept(c, invite(root, u, path="general"))
    assert c.get(DESK).status_code == 200
    summary = session(root).get(EXPLAIN, {"account": u.pk}).json()["data"]
    assert summary["current_checks"]["editorial"]["author"] == ["general"]
    assert any(a["delegated_editor_roles"] == ["academic_author"] for a in summary["appointments"])
    revoke(root, director)
    assert c.get(desk).status_code == 403 and c.get(DESK).status_code == 200
    nav = c.get(BASE + "workspaces/").json()["data"]["navigation"]
    assert set(nav["links"]) == {"Academic publishing"}
    assert not nav["personal"] and not nav["language_learner"] and not nav["certification_desk"]
    assert c.get(reverse("payments:subscription-status")).status_code == 403
    revoke(root, author)
    assert c.get(DESK).status_code == 403
    assert not c.get(BASE + "workspaces/").json()["data"]["navigation"]["links"]


def test_reserved_and_protected_titles(setup):
    root, _ = setup
    assert (len(DEPARTMENTS), len(TITLES)) == (11, 35)
    reserved = [t for t in TITLES.values() if t.status == "reserved"]
    assert len(reserved) == 29 and all(not t.capabilities for t in reserved)
    u = UserFactory(role="internal", is_email_verified=True)
    attest(root, u)
    invite(root, u, "platform_super_admin", "executive", expected=403)
    c = session(u)
    accept(c, invite(root, u, "financial_auditor", "finance"))
    assert c.get(BASE + "management/overview/").status_code == 403
    assert not c.get(BASE + "workspaces/").json()["data"]["navigation"]["links"]
    result = session(root).get(EXPLAIN, {"account": u.pk}).json()["data"]
    assert result["appointments"][0]["restrictions"] == ["reserved"]
    assert not result["appointments"][0]["effective"]
    assert result["django_admin_protected_target"] and not result["platform_root_target"]


def test_inspection_is_audited_and_not_a_grant(setup):
    root, u = setup
    p = Permission.objects.get(content_type__app_label="courses", codename="participate_as_learner")
    group = Group.objects.create(name="Independent learners")
    group.permissions.add(p)
    u.user_permissions.add(p)
    group.user_set.add(u)
    key = "courses.participate_as_learner"
    for actor in (u, UserFactory(is_staff=True, role="platform_admin"), UserFactory(is_superuser=True)):
        assert session(actor).get(EXPLAIN, {"account": u.pk}).status_code == 403
    c = session(root)
    assert c.get(EXPLAIN, {"account": u.pk, "role": "admin"}).status_code == 400
    response = c.get(EXPLAIN, {"account": u.pk})
    assert "no-store" in response["Cache-Control"]
    assert u.email not in response.content.decode() and "remarks" not in response.content.decode()
    assert set(response.json()["data"]["framework_sources_not_entitlements"][key]) == {"direct", f"group:{group.pk}"}
    u.user_permissions.remove(p)
    result = c.get(EXPLAIN, {"account": u.pk}).json()["data"]
    assert result["framework_sources_not_entitlements"][key] == [f"group:{group.pk}"]
    assert result["current_checks"]["learner_participation"]
    group.user_set.remove(u)
    assert not c.get(EXPLAIN, {"account": u.pk}).json()["data"]["current_checks"]["learner_participation"]
    assert AuditLog.objects.filter(actor=root, action="staff.access_inspected", target_id=str(u.pk)).count() == 3


def test_no_inspection_without_audit(setup, monkeypatch):
    from apps.users.access_inspection import explain
    from common.audit import AuditService

    root, subject = setup
    monkeypatch.setattr(AuditService, "record", lambda **kwargs: None)
    with pytest.raises(RuntimeError, match="audit write failed"):
        explain(root, subject.pk)


def test_same_session_proof_revocation_blocks_internal_appointment(setup):
    root, _ = setup
    u = UserFactory(role="internal", is_email_verified=True)
    attest(root, u)
    c = session(u)
    accept(c, invite(root, u))
    assert c.get(DESK).status_code == 200
    attest(root, u, "revoked")
    assert c.get(DESK).status_code == 403
    attest(root, u)
    assert c.get(DESK).status_code == 403
    item = session(root).get(EXPLAIN, {"account": u.pk}).json()["data"]["appointments"][0]
    assert "suspended" in item["restrictions"] and not item["effective"]


@pytest.mark.parametrize("manager_first", [False, True])
@pytest.mark.parametrize("model,role,allowed", [
    (Department, "department_manager", Policy.can_manage_department),
    (OrganizationTeam, "team_manager", Policy.can_manage_team),
    (Cohort, "cohort_manager", Policy.can_manage_cohort),
])
def test_membership_and_assignment_must_coincide(setup, model, role, allowed, manager_first):
    root, u = setup
    org, other = [Organization.objects.create(name=n, organization_type="company", status="active")
                  for n in ("Alpha", "Beta")]
    target, foreign = [model.objects.create(organization=o, name="Local") for o in (org, other)]
    unrelated = OrganizationMembership.objects.create(pk=UUID(int=2 if manager_first else 1),
                                                      organization=org, user=u, role="student")
    manager = OrganizationMembership.objects.create(pk=UUID(int=1 if manager_first else 2),
                                                    organization=org, user=u, role=role)
    target.members.create(membership=unrelated, role="manager")
    assert not allowed(u, target)
    target.members.create(membership=manager, role="admin")
    assert allowed(u, target) and not allowed(u, foreign)
    inspection = session(root).get(EXPLAIN, {"account": u.pk, "organization": org.pk}).json()["data"]
    assert str(other.pk) not in str(inspection)
    assert len(inspection["organization"]["memberships"]) == 2
    manager.status = "suspended"
    manager.save()
    assert not allowed(u, target)


def test_recruiter_membership_not_first_or_in_another_organization():
    u = UserFactory(role="recruiter")
    org, other = [Organization.objects.create(name=n, organization_type="company", status="active")
                  for n in ("Alpha", "Beta")]
    OrganizationMembership.objects.create(pk=UUID(int=1), user=u, organization=org, role="student")
    recruiter = OrganizationMembership.objects.create(pk=UUID(int=2), user=u, organization=org, role="recruiter")
    a = SimpleNamespace(organization=org, job_id=None, assigned_recruiter_id=None, hiring_manager_id=None)
    assert Policy.can_manage_application(u, a)
    recruiter.status = "removed"
    recruiter.save()
    OrganizationMembership.objects.create(user=u, organization=other, role="recruiter")
    assert not Policy.can_manage_application(u, a)
    a.assigned_recruiter_id = u.pk
    assert Policy.can_manage_application(u, a)
