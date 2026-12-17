"""Opt-in reconciliation evidence. Only the pytest-owned loopback PostgreSQL database."""
import json
import os
from pathlib import Path
import secrets
import subprocess

import pytest
from django.contrib.auth.models import Group, Permission
from django.db import connection
from rest_framework.test import APIClient

from apps.courses.models import AcademicReviewerProfile
from apps.geo.models import Language
from apps.organizations.models import Organization, OrganizationMembership, OrganizationRecruiterEntitlement
from apps.users.models import User
from apps.users.staff_models import StaffAppointment, StaffDepartment, StaffIdentityDecision
from common.permission_service import PermissionService
from apps.profiles.test_teaching_calendar import calendar_offer_fixture
from apps.jobs.tests.test_revenue_pass2 import recruiting_org


@pytest.mark.django_db(transaction=True)
def test_browser_projections(live_server, recruiting_org, client, settings):
    """Use real browser requests against synthetic, test-owned records only."""
    from django.urls import reverse
    from django.utils import timezone
    from apps.ai_platform.tests.test_ai_governance_release import completed_run, AIEvaluationReview
    from apps.audit.models import AuditLog
    from apps.community.models import DiscussionThread
    from apps.courses.models import ReviewAssignment
    from apps.courses.tests.factories import EnrollmentFactory, LessonFactory, PublishedCourseFactory
    from apps.jobs.models import JobApplication, Interview
    from apps.organizations.models import BulkImportJob
    from apps.users.models import UserPrivacySettings
    from apps.users.services import AuthService
    from apps.users.tests.factories import UserFactory

    assert connection.settings_dict["NAME"] == "test_tcareer_role_integrity_phase2_qa"
    assert connection.settings_dict["HOST"] == "127.0.0.1"
    recruiter, org, job = recruiting_org
    job.salary_visible, job.salary_min, job.salary_max = False, 20, 45
    job.save()
    learner, foreign, manager, viewer, instructor, peer, reviewer = [
        UserFactory(role=r) for r in ("student","recruiter","company_admin","student","instructor","instructor","internal")]
    other = Organization.objects.create(name="Other", organization_type="company")
    for tenant, actor, role in [(org, manager, "company_admin"), (org, viewer, "report_viewer"),
                                (org, reviewer, "mentor"), (other, foreign, "recruiter")]:
        OrganizationMembership.objects.create(organization=tenant, user=actor, role=role)
    UserPrivacySettings.objects.update_or_create(user=learner, defaults={"allow_recruiter_contact": False})
    application = JobApplication.objects.create(job=job, organization=org, candidate=learner)
    imported = BulkImportJob.objects.create(organization=org, import_type="students", created_by=manager)
    AuditLog.objects.create(organization_id=org.id, action="example", metadata={"severity":"warning","note":"private"})
    course = PublishedCourseFactory()
    lesson = LessonFactory(course=course, is_free_preview=False)
    EnrollmentFactory(user=learner, course=course)
    DiscussionThread.objects.create(lesson=lesson, author=course.instructor, title="Study", body="Example")
    AcademicReviewerProfile.objects.create(user=reviewer, organization=org,
        reviewer_role="organization_academic_reviewer", subject_tags=["English"])
    for subject in ("English", "History"):
        ReviewAssignment.objects.create(target_type="course", course=course, target_id=course.pk,
                                        assigned_reviewer=reviewer, organization=org, subject=subject)
    run = completed_run()
    AIEvaluationReview.objects.create(result=run.results.first(), assigned_to=instructor)
    AIEvaluationReview.objects.create(result=run.results.create(), assigned_to=peer)
    delegated = UserFactory(is_staff=True)
    delegated.user_permissions.add(Permission.objects.get(content_type__app_label="users", codename="delete_user"))
    privileged = UserFactory(role="platform_admin")
    client.force_login(delegated)
    info = dict(tokens={name: AuthService.issue_tokens(u)["access"] for name,u in dict(
        recruiter=recruiter, foreign=foreign, learner=learner, manager=manager,
        viewer=viewer, instructor=instructor, reviewer=reviewer).items()},
        session=client.cookies[settings.SESSION_COOKIE_NAME].value, cookie=settings.SESSION_COOKIE_NAME,
        ordinary=reverse("admin:users_user_delete", args=[learner.pk]),
        protected=reverse("admin:users_user_delete", args=[privileged.pk]),
        salary=reverse("jobs:job-list"), employer=reverse("jobs:organization-jobs", args=[org.pk]),
        application=str(application.pk), foreign=str(foreign.pk), start=(timezone.now()+timezone.timedelta(days=1)).isoformat(),
        assign=reverse("jobs:application-assign", args=[org.pk,application.pk]),
        interviews=reverse("jobs:interviews", args=[org.pk]), archive=reverse("jobs:bulk-archive", args=[org.pk]),
        dashboard=reverse("organizations:enterprise-dashboard", args=[org.pk]), imported=str(imported.pk),
        settings=reverse("organizations:organization-recruiter-settings", args=[org.pk]),
        discussion=reverse("community:lesson-discussions", args=[lesson.pk]),
        workload=reverse("ai_platform:reviewer-queue"), email=instructor.email)
    subprocess.run(["node", "tests/role-projections.mjs"], cwd=Path(__file__).resolve().parents[2]/"frontend",
                   env={**os.environ, "TCAREER_TEST_API":live_server.url}, input=json.dumps(info), text=True,
                   check=True, timeout=100)
    assert not Interview.objects.filter(application=application).exists()
    assert User.objects.filter(pk=privileged.pk).exists()


@pytest.fixture
def audit_personas(offer):
    assert connection.vendor == "postgresql" and connection.settings_dict["HOST"] == "127.0.0.1"
    assert connection.settings_dict["NAME"] == "test_tcareer_role_integrity_phase2_qa"
    base = Path(os.environ["TCAREER_EVIDENCE_DIR"])
    assert base.is_relative_to(Path("D:/T-Career-Development/evidence"))
    Language.objects.update_or_create(code="en", defaults={"is_active": True, "is_content_language": True})
    orgs = [Organization.objects.create(name=f"Audit company {i}", organization_type="company") for i in (1, 2)]
    OrganizationRecruiterEntitlement.objects.create(organization=orgs[0], can_post_jobs=True, can_search_candidates=True)
    department = StaffDepartment.objects.get_or_create(code="academic", defaults={"name": "Academic"})[0]
    # Mentor is a real registration value, not a neutral internal identity. Keep its control row.
    roles = dict(learner="student", instructor="instructor", mentor="mentor", reviewer="internal",
                 lead="internal", author="mentor", editor="mentor", publisher="mentor", director="mentor",
                 recruiter="recruiter", organization="company_admin", university="university_admin",
                 identity="mentor", finance="finance_admin", support_control="mentor", admin="admin",
                 platform="platform_admin", titled_super="super_admin", moderator="content_moderator",
                 root="admin", teacher="instructor", staff_admin="mentor", member_admin="mentor",
                 member_recruiter="mentor", dual_review="instructor", dual_learner="instructor")
    users, credentials = {}, {}
    for label, role in roles.items():
        password = secrets.token_urlsafe(30)
        if label=="teacher":
            u=offer.instructor.user
            u.email="teacher@role-audit.example.test"
            u.set_password(password)
            u.save(update_fields=["email","password"])
        else:
            u = User.objects.create_user(email=f"{label}@role-audit.example.test", password=password, role=role,
                                     full_name="Audit "+label, is_email_verified=True, is_verified=label=="root",
                                     is_staff=label=="root", is_superuser=label=="root")
        users[label] = u
        credentials[label] = [u.email, password]
    for label, u in users.items():
        if label in ("reviewer", "dual_review", "lead"):
            AcademicReviewerProfile.objects.create(user=u, reviewer_role="lead_reviewer" if label=="lead" else "course_reviewer")
        if label in ("author", "editor", "publisher", "director","staff_admin"):
            StaffIdentityDecision.objects.create(holder=u, verifier=users["root"], method="in_person", status="verified")
            suffix = "reviewer" if label=="editor" else label
            dept=StaffDepartment.objects.get_or_create(code="executive",defaults={"name":"Executive"})[0] if label=="staff_admin" else department
            StaffAppointment.objects.create(holder=u, issuer=users["root"], department=dept,
                                            role="platform_administrator" if label=="staff_admin" else "academic_"+suffix,
                                            state="active", source="appointment")
        if label in ("recruiter", "organization", "university","member_recruiter","member_admin"):
            OrganizationMembership.objects.create(organization=orgs[0], user=u,
                role={"member_recruiter":"recruiter","member_admin":"company_admin"}.get(label,u.role))
        if label=="identity":
            u.groups.add(Group.objects.get_or_create(name="verification_staff")[0])
        if label in ("finance","dual_learner"):
            app, perm = ("geo","change_exchangerate") if label=="finance" else ("courses","participate_as_learner")
            u.user_permissions.add(Permission.objects.get(content_type__app_label=app,codename=perm))
    return users, credentials, orgs, base


@pytest.mark.django_db(transaction=True)
def test_disposable_role_journeys(live_server, audit_personas):
    users, credentials, orgs, base = audit_personas
    results = {}
    paths = dict(mine="courses/mine/", review="courses/reviewer/queue/", desk="english/study/academic/desk/",
                 offer="english/teaching-offer/", identity="verification/staff/queue/",
                 staff="staff/management/overview/", own_jobs=f"jobs/organizations/{orgs[0].pk}/",
                 other_jobs=f"jobs/organizations/{orgs[1].pk}/", categories="english/study/professions/manage/",
                 platform="platform/management/dashboard/", organization=f"organizations/{orgs[0].pk}/enterprise/dashboard/",
                 recruiting=f"jobs/organizations/{orgs[0].pk}/dashboard/")
    for label, u in users.items():
        c = APIClient()
        c.force_authenticate(u)
        workspaces = c.get("/api/v1/staff/workspaces/").data["workspaces"]
        row = {k:c.get("/api/v1/"+p).status_code for k,p in paths.items()}
        row.update(workspaces=workspaces, learner=PermissionService.can_participate_as_learner(u),
                   rate=PermissionService.explicitly_granted(u,"geo.change_exchangerate"))
        results[label] = row
    (base/"role-api.json").write_text(json.dumps(results,indent=2))
    assert results["reviewer"]["review"]==200 and results["reviewer"]["mine"]==403
    assert results["instructor"]["review"]==403 and results["instructor"]["mine"]==200
    assert results["dual_review"]["review"]==results["dual_review"]["mine"]==200
    assert not results["reviewer"]["learner"] and results["dual_learner"]["learner"]
    assert all(row["other_jobs"] in {403,404} for row in results.values())
    # The browser receives credentials for just-created test users through a private process environment.
    env = {**os.environ, "ROLE_AUDIT_USERS":json.dumps(credentials), "TCAREER_TEST_API":live_server.url}
    subprocess.run(["node","tests/role-journey-reconciliation.mjs"], cwd=Path(__file__).resolve().parents[2]/"frontend",
                   env=env, timeout=1200, check=True)
    c=APIClient()
    email,password=credentials["dual_review"]
    signed=c.post("/api/v1/auth/login/",{"email":email,"password":password},format="json")
    assert signed.status_code==200
    token=signed.data["access"] if "access" in signed.data else signed.data["data"]["access"]
    c.credentials(HTTP_AUTHORIZATION="Bearer "+token)
    assert c.get("/api/v1/courses/reviewer/queue/").status_code==200
    profile = users["dual_review"].academic_reviewer_profile
    profile.is_active=False
    profile.save(update_fields=["is_active"])
    assert c.get("/api/v1/courses/reviewer/queue/").status_code==403
    assert c.get("/api/v1/courses/mine/").status_code==200


@pytest.mark.django_db(transaction=True)
def test_reviewer_instructor_switch_and_session_isolation(live_server):
    assert connection.settings_dict["NAME"] == "test_tcareer_role_integrity_phase2_qa"
    assert connection.settings_dict["HOST"] == "127.0.0.1"
    env=os.environ.copy()
    for prefix,role in (("FIRST","instructor"),("SECOND","internal")):
        password=secrets.token_urlsafe(30)
        user=User.objects.create_user(email=f"switch-{prefix.lower()}@sprint2.example.test",password=password,
                                      role=role,full_name=prefix+" Role Audit")
        if prefix=="SECOND":
            AcademicReviewerProfile.objects.create(user=user,reviewer_role="course_reviewer")
        env.update({prefix+"_EMAIL":user.email,prefix+"_PASSWORD":password})
    env["TCAREER_TEST_API"]=live_server.url
    script="""
      import {localOrigin,previewOrigin} from './tests/local-origin.mjs';
      const p=await localOrigin(previewOrigin(process.env.TCAREER_CATALOGUE_QA==='1'?'http://127.0.0.1:3529':'http://127.0.0.1:3525'),process.env.TCAREER_TEST_API);
      process.env.TEST_LOCAL_ORIGIN=p.origin;
      try{await import('./tests/account-session.mjs');}finally{await p.close();}
    """
    subprocess.run(["node","--input-type=module","-e",script],env=env,check=True,timeout=180,
                   cwd=Path(__file__).resolve().parents[2]/"frontend")


@pytest.mark.django_db(transaction=True)
def test_independent_review_assignment_workflow(live_server):
    from apps.assessments.models import QuizQuestion
    from apps.courses.models import ReviewAssignment
    from apps.courses.tests.factories import FreeCourseFactory, LessonFactory
    assert connection.settings_dict["NAME"] == "test_tcareer_role_integrity_phase2_qa"
    assert connection.settings_dict["HOST"] == "127.0.0.1"
    course=FreeCourseFactory(title="Demo workplace English")
    lesson=LessonFactory(course=course,title="Giving directions",content="<p>Use the <strong>station</strong> as your starting point.</p>")
    question=QuizQuestion.objects.create(course=course,question_text="Choose the greeting.",options=["Hello","Later"],correct_index=0)
    credentials={}
    people={}
    for alias,role in (("lead","lead_reviewer"),("reviewer","course_reviewer")):
        password=secrets.token_urlsafe(28)
        u=User.objects.create_user(f"{alias}@role-audit.example.test",password,role="internal",full_name="Demo "+alias.title())
        AcademicReviewerProfile.objects.create(user=u,reviewer_role=role)
        credentials[alias]=[u.email,password]
        people[alias]=u
    row=ReviewAssignment.objects.create(target_type="assessment",target_id=question.pk,course=course,
        assigned_by=people["lead"],assigned_reviewer=people["reviewer"])
    subprocess.run(["node","tests/independent-review.mjs"],cwd=Path(__file__).resolve().parents[2]/"frontend",
        env={**os.environ,"ROLE_AUDIT_USERS":json.dumps(credentials),"TCAREER_TEST_API":live_server.url},
        timeout=150,check=True)
    assert ReviewAssignment.objects.filter(target_type="lesson",target_id=lesson.pk,assigned_by=people["lead"],
        assigned_reviewer=people["reviewer"]).count()==1
    lesson.refresh_from_db()
    assert lesson.review_status == "approved"
    row.refresh_from_db()
    assert row.review_status=="changes_requested"


@pytest.mark.django_db
def test_current_authority_after_fixture_revocation(audit_personas):
    """Remove only the relevant synthetic grant. Use the same login-issued token before and after."""
    from apps.courses.tests.factories import FreeCourseFactory
    from django.urls import reverse

    users,credentials,orgs,base=audit_personas
    course=FreeCourseFactory()
    checks={}
    for label,u in users.items():
        c=APIClient()
        email,password=credentials[label]
        signed=c.post("/api/v1/auth/login/",{"email":email,"password":password},format="json")
        assert signed.status_code==200,label
        c.credentials(HTTP_AUTHORIZATION="Bearer "+signed.data["access"])
        if label in ("mentor","support_control","moderator"):
            assert c.get("/api/v1/courses/reviewer/queue/").status_code==403
            checks[label]="no LMS grant to revoke"
            continue
        if label in ("learner","dual_learner"):
            path=f"/api/v1/courses/{course.pk}/participation/"
            assert c.get(path).data["can_enroll"] is True
            if label=="learner":
                User.objects.filter(pk=u.pk).update(role="mentor")
            else:
                u.user_permissions.clear()
            assert c.get(path).data["can_enroll"] is False
        elif label=="finance":
            path=reverse("geo:update_exchange_rate")
            # An empty payload tests admission without creating or changing even a synthetic rate.
            assert c.post(path,{},format="json").status_code==400
            u.user_permissions.clear()
            assert c.post(path,{},format="json").status_code==403
        else:
            if label in ("instructor","teacher"):
                path="/api/v1/courses/mine/"
                revoke=lambda:User.objects.filter(pk=u.pk).update(role="mentor")
            elif label in ("reviewer","lead","dual_review"):
                path="/api/v1/courses/reviewer/queue/"
                revoke=lambda:AcademicReviewerProfile.objects.filter(user=u).update(is_active=False)
            elif label in ("author","editor","publisher","director","staff_admin"):
                path="/api/v1/"+("staff/management/overview/" if label in ("director","staff_admin") else "english/study/academic/desk/")
                revoke=lambda:StaffAppointment.objects.filter(holder=u).update(state="revoked")
            elif label in ("recruiter","organization","university","member_admin","member_recruiter"):
                path=f"/api/v1/jobs/organizations/{orgs[0].pk}/"
                revoke=lambda:OrganizationMembership.objects.filter(user=u).update(status="removed")
            elif label=="identity":
                path="/api/v1/verification/staff/queue/"
                revoke=u.groups.clear
            else:
                path="/api/v1/platform/management/dashboard/"
                revoke=lambda:User.objects.filter(pk=u.pk).update(role="mentor",is_superuser=False,is_staff=False)
            assert c.get(path).status_code==200,label
            revoke()
            assert c.get(path).status_code==403,label
        if label in ("dual_learner","dual_review"):
            assert c.get("/api/v1/courses/mine/").status_code==200
        checks[label]="authority removed; original token rechecked"
    (base/"role-revocation.json").write_text(json.dumps(checks,indent=2))


@pytest.mark.django_db(transaction=True)
def test_scoped_membership_and_reviewer_variants(live_server,audit_personas):
    from apps.courses.models import ReviewerRole
    from apps.organizations.models import OrganizationRole
    from apps.users.staff_catalog import TITLES

    _,_,orgs,base=audit_personas
    assert all(not t.capabilities for t in TITLES.values() if t.status=="reserved")
    credentials={}
    records={}
    revocations=[]
    for category,roles in (("tenant",OrganizationRole.values),("lms",ReviewerRole.values)):
        for role in roles:
            label=category+"_"+role
            password=secrets.token_urlsafe(30)
            u=User.objects.create_user(email=label+"@role-audit.example.test",password=password,
                                       role="mentor",full_name="Audit "+label)
            credentials[label]=[u.email,password]
            if category=="tenant":
                grant=OrganizationMembership.objects.create(user=u,organization=orgs[0],role=role)
            else:
                grant=AcademicReviewerProfile.objects.create(user=u,reviewer_role=role,
                      organization=orgs[0] if role=="organization_academic_reviewer" else None,
                      subject_tags=["english"] if role=="subject_reviewer" else [])
            c=APIClient()
            signed=c.post("/api/v1/auth/login/",{"email":u.email,"password":password},format="json")
            assert signed.status_code==200,label
            c.credentials(HTTP_AUTHORIZATION="Bearer "+signed.data["access"])
            if category=="lms" and grant.organization_id:
                assert c.get("/api/v1/courses/reviewer/queue/").status_code==403
                OrganizationMembership.objects.create(user=u,organization=orgs[0],role="mentor")
            routes={"I":"courses/mine/","T":"english/teaching-offer/","R":"courses/reviewer/queue/",
                    "E":"english/study/academic/desk/","C":"english/study/professions/manage/",
                    "J":f"jobs/organizations/{orgs[0].pk}/dashboard/","O":f"organizations/{orgs[0].pk}/enterprise/dashboard/",
                    "V":"verification/staff/queue/","AP":"platform/management/dashboard/","AS":"staff/management/overview/",
                    "foreign_jobs":f"jobs/organizations/{orgs[1].pk}/","reports":f"organizations/{orgs[0].pk}/enterprise/reports/"}
            row={k:c.get("/api/v1/"+path).status_code for k,path in routes.items()}
            assert row["I"]==row["T"]==row["AP"]==403 and row["foreign_jobs"] in (403,404),label
            assert row["R"]==(200 if category=="lms" else 403),label
            row["L"]=PermissionService.can_participate_as_learner(u)
            row["F"]=PermissionService.explicitly_granted(u,"geo.change_exchangerate")
            records[label]=row
            revocations.append((c,grant,category,label,routes))
    env={**os.environ,"ROLE_AUDIT_USERS":json.dumps(credentials),"TCAREER_TEST_API":live_server.url}
    (base/"role-variants.json").write_text(json.dumps(records,indent=2))
    subprocess.run(["node","tests/role-journey-reconciliation.mjs"],cwd=Path(__file__).resolve().parents[2]/"frontend",
                   env=env,timeout=1100,check=True)
    for c,grant,category,label,routes in revocations:
        if category=="lms":
            grant.is_active=False
            grant.save(update_fields=["is_active"])
            assert c.get("/api/v1/"+routes["R"]).status_code==403
        else:
            grant.status="removed"
            grant.save(update_fields=["status"])
            for op in ("J","O","reports"):
                assert c.get("/api/v1/"+routes[op]).status_code in (403,404), (label,op)
