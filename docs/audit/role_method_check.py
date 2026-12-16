"""Opt-in local API checks for the historical missing-method cohort, not a route grant list."""
import re
from uuid import uuid4

import pytest
from django.db import connection
from django.urls import resolve
from rest_framework.test import APIClient

from apps.users.services import AuthService
from apps.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

METHODS = """
GET /api/v1/ai/
POST /api/v1/ai/career-advice/
GET /api/v1/ai/career/goals/
GET /api/v1/ai/career/recruiter-summary/<uuid:candidate_id>/
GET /api/v1/ai/conversations/
GET /api/v1/ai/costs/
POST /api/v1/ai/costs/
GET /api/v1/ai/evaluations/
POST /api/v1/ai/evaluations/
POST /api/v1/ai/evaluations/run/
GET /api/v1/ai/feature-flags/
POST /api/v1/ai/feature-flags/
GET /api/v1/ai/feedback/
GET /api/v1/ai/history/
GET /api/v1/ai/history/<uuid:lesson_id>/
DELETE /api/v1/ai/history/<uuid:lesson_id>/clear/
POST /api/v1/ai/interview/sessions/<uuid:session_id>/cancel/
POST /api/v1/ai/interview/sessions/<uuid:session_id>/evaluate-answer/
POST /api/v1/ai/interview/sessions/<uuid:session_id>/pause/
POST /api/v1/ai/interview/sessions/<uuid:session_id>/resume/
POST /api/v1/ai/job-matching/
GET /api/v1/ai/jobs/
POST /api/v1/ai/jobs/
GET /api/v1/ai/knowledge/retrieval-evaluations/
POST /api/v1/ai/knowledge/retrieval-evaluations/
POST /api/v1/ai/knowledge/retrieval-evaluations/run/
POST /api/v1/ai/knowledge/retrieval/
GET /api/v1/ai/knowledge/vector-health/
POST /api/v1/ai/learning-recommendations/
GET /api/v1/ai/learning/records/
POST /api/v1/ai/portfolio-review/
POST /api/v1/ai/red-team/suites/
GET /api/v1/ai/release-gates/
GET /api/v1/ai/release-gates/history/
POST /api/v1/ai/requests/<uuid:request_id>/cancel/
POST /api/v1/ai/resume-review/
GET /api/v1/ai/settings/
DELETE /api/v1/assessments/<uuid:course_id>/questions/<uuid:question_id>/
PATCH /api/v1/assessments/<uuid:course_id>/questions/<uuid:question_id>/
POST /api/v1/assessments/<uuid:course_id>/questions/<uuid:question_id>/approve/
POST /api/v1/assessments/<uuid:course_id>/questions/create/
POST /api/v1/assessments/<uuid:course_id>/rate/
GET /api/v1/auth/privacy/
POST /api/v1/auth/resend-verification/
GET /api/v1/careers/portfolio/me/projects/
GET /api/v1/careers/portfolio/me/projects/<uuid:project_id>/
DELETE /api/v1/careers/portfolio/me/projects/<uuid:project_id>/media/<uuid:media_id>/
PATCH /api/v1/careers/portfolio/me/projects/<uuid:project_id>/media/<uuid:media_id>/
GET /api/v1/careers/portfolio/me/skills/
POST /api/v1/careers/portfolio/me/skills/sync/
POST /api/v1/careers/resume/me/generate-pdf/
GET /api/v1/careers/resumes/<uuid:resume_id>/
POST /api/v1/careers/resumes/<uuid:resume_id>/archive/
POST /api/v1/careers/resumes/<uuid:resume_id>/default/
POST /api/v1/careers/resumes/<uuid:resume_id>/duplicate/
POST /api/v1/community/courses/<uuid:course_id>/reviews/create/
POST /api/v1/community/lessons/<uuid:lesson_id>/discussions/create/
DELETE /api/v1/community/threads/<uuid:thread_id>/delete/
DELETE /api/v1/courses/<uuid:course_id>/delete/
POST /api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/confirm-upload/
POST /api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/review/
PATCH /api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/update/
POST /api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/upload-url/
GET /api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/versions/
POST /api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/versions/
POST /api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/versions/<uuid:version_id>/rollback/
POST /api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/versions/compare/
POST /api/v1/courses/<uuid:course_id>/lessons/create/
GET /api/v1/courses/<uuid:course_id>/progress/
POST /api/v1/courses/<uuid:course_id>/project/
POST /api/v1/courses/<uuid:course_id>/project/structured-review/
GET /api/v1/courses/<uuid:course_id>/publish-blockers/
POST /api/v1/courses/<uuid:course_id>/publish/
GET /api/v1/courses/<uuid:course_id>/quality/
GET /api/v1/courses/<uuid:course_id>/reviews/
POST /api/v1/courses/<uuid:course_id>/reviews/decision/
POST /api/v1/courses/<uuid:course_id>/reviews/submit/
PATCH /api/v1/courses/<uuid:course_id>/update/
GET /api/v1/courses/academic-audit/
GET /api/v1/courses/author-analytics/
GET /api/v1/courses/resources/
POST /api/v1/courses/resources/
POST /api/v1/courses/resources/<uuid:resource_id>/review/
POST /api/v1/courses/resources/<uuid:resource_id>/scan/
POST /api/v1/courses/resources/upload-url/
POST /api/v1/courses/reviewer/assignments/<uuid:assignment_id>/reassign/
POST /api/v1/courses/reviewer/assignments/<uuid:assignment_id>/response/
POST /api/v1/english/^study/development/(?P<action>targets|replace|personal|import|begin-recall|follow)/$
GET /api/v1/english/^study/development/week/(?P<kind>days|activities|reviews)/$
DELETE /api/v1/english/lessons/<uuid:pk>/homework/<uuid:aid>/uploads/<uuid:key>/
GET /api/v1/english/reviews/offers/
GET /api/v1/english/study/academic/options/
GET /api/v1/english/study/academic/taxonomy/
GET /api/v1/english/study/attempts/
GET /api/v1/english/study/practice/<uuid:resource>/start/
GET /api/v1/english/study/professions/manage/
POST /api/v1/jobs/<uuid:job_id>/recommended-click/
POST /api/v1/jobs/organizations/<uuid:organization_id>/applications/<uuid:application_id>/assign/
GET /api/v1/jobs/organizations/<uuid:organization_id>/applications/<uuid:application_id>/notes/
GET /api/v1/jobs/organizations/<uuid:organization_id>/applications/<uuid:application_id>/timeline/
POST /api/v1/jobs/organizations/<uuid:organization_id>/applications/bulk-reject/
POST /api/v1/jobs/organizations/<uuid:organization_id>/applications/bulk-stage/
GET /api/v1/jobs/organizations/<uuid:organization_id>/interviews/
POST /api/v1/jobs/organizations/<uuid:organization_id>/interviews/<uuid:interview_id>/feedback/
POST /api/v1/jobs/organizations/<uuid:organization_id>/interviews/<uuid:interview_id>/scorecard/
GET /api/v1/jobs/organizations/<uuid:organization_id>/saved-candidates/
DELETE /api/v1/jobs/organizations/<uuid:organization_id>/saved-candidates/<uuid:candidate_id>/
GET /api/v1/jobs/organizations/<uuid:organization_id>/talent-pools/
POST /api/v1/jobs/organizations/<uuid:organization_id>/talent-pools/
GET /api/v1/jobs/student/alerts/
POST /api/v1/jobs/student/alerts/
GET /api/v1/jobs/student/collections/
GET /api/v1/jobs/student/recently-viewed/
POST /api/v1/notifications/read-all/
POST /api/v1/notifications/resubscribe/
GET /api/v1/organizations/<uuid:organization_id>/
GET /api/v1/organizations/<uuid:organization_id>/enterprise/analytics/
GET /api/v1/organizations/<uuid:organization_id>/enterprise/branding/
GET /api/v1/organizations/<uuid:organization_id>/enterprise/cohorts/
DELETE /api/v1/organizations/<uuid:organization_id>/enterprise/cohorts/<uuid:cohort_id>/
GET /api/v1/organizations/<uuid:organization_id>/enterprise/cohorts/<uuid:cohort_id>/
PATCH /api/v1/organizations/<uuid:organization_id>/enterprise/cohorts/<uuid:cohort_id>/
GET /api/v1/organizations/<uuid:organization_id>/enterprise/departments/
DELETE /api/v1/organizations/<uuid:organization_id>/enterprise/departments/<uuid:department_id>/
GET /api/v1/organizations/<uuid:organization_id>/enterprise/departments/<uuid:department_id>/
DELETE /api/v1/organizations/<uuid:organization_id>/enterprise/exports/<uuid:export_id>/
GET /api/v1/organizations/<uuid:organization_id>/enterprise/policies/
GET /api/v1/organizations/<uuid:organization_id>/enterprise/roles/
GET /api/v1/organizations/<uuid:organization_id>/enterprise/settings/
PATCH /api/v1/organizations/<uuid:organization_id>/enterprise/settings/
GET /api/v1/organizations/<uuid:organization_id>/enterprise/teams/
DELETE /api/v1/organizations/<uuid:organization_id>/enterprise/teams/<uuid:team_id>/
GET /api/v1/organizations/<uuid:organization_id>/enterprise/teams/<uuid:team_id>/
PATCH /api/v1/organizations/<uuid:organization_id>/enterprise/teams/<uuid:team_id>/
GET /api/v1/organizations/<uuid:organization_id>/members/
DELETE /api/v1/organizations/<uuid:organization_id>/members/<uuid:membership_id>/
GET /api/v1/staff/invitations/
POST /api/v1/staff/invitations/
GET /api/v1/staff/invitations/<uuid:pk>/<str:action>/
POST /api/v1/tracks/<slug:slug>/progress/
GET /api/v1/tracks/mine/
POST /api/v1/verification/staff/queue/<uuid:request_id>/assign/
POST /api/v1/verification/staff/queue/<uuid:request_id>/more-info/
POST /api/v1/verification/staff/subjects/<str:subject_type>/<uuid:subject_id>/reinstate/
POST /api/v1/verification/staff/subjects/<str:subject_type>/<uuid:subject_id>/suspend/
""".strip().splitlines()


def signed(user):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION="Bearer " + AuthService.issue_tokens(user)["access"])
    return client


def test_historical_admission_contracts():
    assert connection.settings_dict["NAME"] == "test_tcareer_role_integrity_phase2_qa"
    assert connection.settings_dict["HOST"] == "127.0.0.1"
    anonymous, internal = APIClient(), signed(UserFactory(role="internal"))
    personal = {"users:privacy-settings", "notifications:read-all", "notifications:resubscribe"}
    assert len(set(METHODS)) == len(METHODS) == 145
    for case in METHODS:
        method, template = case.split(" ")
        path = re.sub(r"<uuid:\w+>", lambda _: str(uuid4()), template)
        path = re.sub(r"<(slug|str):\w+>", "example", path)
        path = re.sub(r"\(\?P<\w+>(\w+)[^)]*\)", r"\1", path.replace("^", "").rstrip("$"))
        match = resolve(path)
        assert "/" + match.route == template.replace("/^", "/"), case
        assert anonymous.generic(method, path).status_code in (401, 403), case
        expected = 200 if match.view_name in personal else 403
        assert internal.generic(method, path).status_code == expected, case


def test_actual_owner_and_peer_records():
    from apps.ai_platform.models import AIRequest, AIRequestStatus
    from apps.careers.models import CareerResume
    from apps.notifications.models import Notification

    owner, peer = UserFactory(), UserFactory()
    mine, theirs = signed(owner), signed(peer)
    resume = CareerResume.objects.create(user=owner, title="First")
    path = f"/api/v1/careers/resumes/{resume.pk}/"
    assert theirs.get(path).status_code == 404
    for action in ("archive", "default", "duplicate"):
        assert theirs.post(path + action + "/").status_code == 404
    resume.refresh_from_db()
    assert not resume.is_archived and CareerResume.objects.filter(user=peer).count() == 0
    assert mine.get(path).status_code == 200
    record = AIRequest.objects.create(user=owner, feature="chat")
    url = f"/api/v1/ai/requests/{record.pk}/cancel/"
    assert theirs.post(url).status_code == 404
    record.refresh_from_db()
    assert record.status == AIRequestStatus.PENDING
    assert mine.post(url).status_code == 200
    record.refresh_from_db()
    assert record.status == AIRequestStatus.CANCELLED
    for actor in (owner, peer):
        Notification.objects.create(recipient=actor, title="Example", notification_type="example")
        Notification.objects.create(recipient=actor, title="Welcome", notification_type="welcome")
    assert mine.post("/api/v1/notifications/read-all/").status_code == 200
    assert Notification.objects.filter(recipient=owner, is_read=True).exists()
    assert Notification.objects.filter(recipient=peer, is_read=False).exists()
    assert Notification.objects.filter(recipient=owner, notification_type="welcome", is_read=True).exists()
    assert not Notification.objects.filter(recipient=peer, is_read=True).exists()
    assert not Notification.objects.filter(notification_type="example", is_read=True).exists()


def test_tenant_report_and_recruitment_removal():
    from apps.organizations.models import Organization, OrganizationMembership, OrganizationRecruiterEntitlement

    actor = UserFactory(role="recruiter")
    client = signed(actor)
    tenant, other = [Organization.objects.create(name=n, organization_type="company") for n in ("One", "Two")]
    for org in (tenant, other):
        OrganizationRecruiterEntitlement.objects.create(organization=org, can_search_candidates=True)
    grant = OrganizationMembership.objects.create(organization=tenant, user=actor, role="company_admin")
    paths = ["organizations/{}/", "organizations/{}/members/"]
    paths += ["organizations/{}/enterprise/" + name + "/" for name in (
        "analytics", "branding", "cohorts", "departments", "policies", "roles", "settings", "teams")]
    paths += ["jobs/organizations/{}/" + name + "/" for name in ("interviews", "saved-candidates", "talent-pools")]
    for org, status in ((tenant, 200), (other, 403), (tenant, 403)):
        if org == tenant and status == 403:
            grant.status = "removed"
            grant.save(update_fields=["status"])
        for template in paths:
            assert client.get("/api/v1/" + template.format(org.pk)).status_code == status, template


def test_platform_control_reads_not_ordinary_access():
    admin = signed(UserFactory(role="platform_admin"))
    ordinary = signed(UserFactory())
    for route in ("costs", "evaluations", "feature-flags", "knowledge/retrieval-evaluations",
                  "release-gates", "release-gates/history"):
        path = "/api/v1/ai/" + route + "/"
        assert ordinary.get(path).status_code == 403, route
        assert admin.get(path).status_code == 200, route


def test_version_ownership_and_parent_scope():
    from apps.courses.tests.factories import FreeCourseFactory, LessonFactory

    course, other = FreeCourseFactory(), FreeCourseFactory()
    lesson = LessonFactory(course=course, title="Original")
    author, peer = signed(course.instructor), signed(other.instructor)
    base = f"/api/v1/courses/{course.pk}/"
    path = base + f"lessons/{lesson.pk}/"
    for url in [base + key + "/" for key in ("quality", "publish-blockers", "reviews")] + [path+"versions/"]:
        assert author.get(url).status_code == 200
        assert peer.get(url).status_code == 403
    assert peer.post(path+"versions/").status_code == 403
    assert not lesson.versions.exists()
    assert author.post(path+"versions/").status_code == 201
    version = lesson.versions.get()
    assert peer.patch(path+"update/", {"title":"Denied"}, format="json").status_code == 403
    assert author.patch(path+"update/", {"title":"Changed"}, format="json").status_code == 200
    rollback = path + f"versions/{version.pk}/rollback/"
    assert peer.post(rollback).status_code == 403
    assert peer.post(rollback.replace(str(course.pk), str(other.pk))).status_code == 404
    lesson.refresh_from_db()
    assert lesson.title == "Changed" and lesson.versions.count() == 1
    assert author.post(rollback).status_code == 200
    lesson.refresh_from_db()
    assert lesson.title == "Original" and lesson.versions.count() == 2


def test_application_and_interview_scope():
    from django.utils import timezone
    from apps.jobs.models import JobApplication, JobListing, Interview
    from apps.organizations.models import Organization, OrganizationMembership, OrganizationRecruiterEntitlement

    def employer(name):
        actor = UserFactory(role="recruiter")
        org = Organization.objects.create(name=name, organization_type="company")
        OrganizationMembership.objects.create(organization=org, user=actor, role="recruiter")
        OrganizationRecruiterEntitlement.objects.create(organization=org, can_search_candidates=True)
        job = JobListing.objects.create(organization=org, posted_by=actor, title="Instructor", company_name=name)
        return signed(actor), JobApplication.objects.create(job=job, organization=org, candidate=UserFactory())

    client, app = employer("First")
    peer, foreign = employer("Second")
    initial = foreign.stage
    root = f"/api/v1/jobs/organizations/{app.organization_id}/"
    for kind in ("notes", "timeline"):
        path = root + f"applications/{app.pk}/{kind}/"
        assert client.get(path).status_code == 200
        assert peer.get(path).status_code == 403
        assert client.get(path.replace(str(app.pk), str(foreign.pk))).status_code == 404
    for command, stage in (("bulk-stage", "shortlisted"), ("bulk-reject", "rejected")):
        data = {"application_ids":[str(app.pk), str(foreign.pk)], "stage":stage}
        response = client.post(root+"applications/"+command+"/", data, format="json")
        assert response.status_code == 200
        assert [row["id"] for row in response.json()["data"]] == [str(app.pk)]
        app.refresh_from_db()
        foreign.refresh_from_db()
        assert app.stage == stage and foreign.stage == initial
    interview = Interview.objects.create(application=foreign, organization=foreign.organization,
                                         created_by=foreign.job.posted_by, scheduled_start=timezone.now())
    for action, relation in (("feedback",interview.feedback), ("scorecard",interview.scorecards)):
        path = root + f"interviews/{interview.pk}/{action}/"
        assert client.post(path).status_code == 404
        own = path.replace(str(app.organization_id), str(foreign.organization_id))
        assert client.post(own).status_code == 403
        assert not relation.exists()
        assert peer.post(own).status_code == 201
        assert relation.get().author_id == foreign.job.posted_by_id


def test_verification_decision_and_group_removal():
    from django.contrib.auth.models import Group, Permission
    from apps.profiles.models import InstructorProfile
    from apps.verification.models import VerificationRequest

    manager, assigned, peer = [UserFactory(role="mentor") for _ in range(3)]
    group = Group.objects.get_or_create(name="verification_staff")[0]
    manager.groups.add(group)
    permission = Permission.objects.get(content_type__app_label="verification",
                                        codename="request_assigned_information")
    for person in (assigned, peer):
        person.user_permissions.add(permission)
    subject, second = [InstructorProfile.objects.get_or_create(user=UserFactory(role="instructor"))[0]
                       for _ in range(2)]
    def new_case(profile, actor=None):
        return VerificationRequest.objects.create(subject_type="instructor", subject_id=profile.pk,
            submitted_by=profile.user, status="submitted", assigned_to=actor)

    case, scoped = new_case(subject), new_case(second, assigned)
    client, delegate, unrelated = signed(manager), signed(assigned), signed(peer)
    base = "/api/v1/verification/staff/"
    assign = base + f"queue/{case.pk}/assign/"
    assert delegate.post(assign).status_code == 403
    assert client.post(assign).status_code == 200
    case.refresh_from_db()
    assert case.assigned_to == manager
    info = base + f"queue/{scoped.pk}/more-info/"
    notes = {"reviewer_notes":"Please confirm your details."}
    assert unrelated.post(info, notes, format="json").status_code == 404
    assert delegate.post(info, notes, format="json").status_code == 200
    assigned.user_permissions.remove(permission)
    assert delegate.post(info, notes, format="json").status_code == 403
    actions = base + f"subjects/instructor/{subject.pk}/"
    for action, expected in (("suspend", "suspended"), ("reinstate", "verified")):
        body = {"reason":"Synthetic review decision"}
        assert unrelated.post(actions+action+"/", body, format="json").status_code == 403
        assert client.post(actions+action+"/", body, format="json").status_code == 200
        subject.refresh_from_db()
        assert subject.verification_status == expected
    manager.groups.remove(group)
    assert client.post(assign).status_code == 403
    assert client.post(actions+"suspend/", body, format="json").status_code == 403
    subject.refresh_from_db()
    assert subject.verification_status == "verified"


def test_enterprise_mutations_require_management_of_matching_tenant():
    from apps.organizations.models import Organization, OrganizationMembership, DataExportJob

    actor, reader = UserFactory(role="company_admin"), UserFactory()
    client, viewer = signed(actor), signed(reader)
    home, other = [Organization.objects.create(name=name, organization_type="company") for name in ("Home", "Other")]
    OrganizationMembership.objects.create(user=actor, organization=home, role="company_admin")
    grant = OrganizationMembership.objects.create(user=reader, organization=home, role="report_viewer")
    export = DataExportJob.objects.create(organization=home, export_type="members")
    base = f"/api/v1/organizations/{home.pk}/"
    assert viewer.get(base+"enterprise/settings/").status_code == 200
    paths = [("patch", "enterprise/settings/", {"name":"Changed"}),
             ("delete", f"enterprise/exports/{export.pk}/", {}),
             ("delete", f"members/{grant.pk}/", {})]
    for method, path, payload in paths:
        url = base + path
        assert getattr(viewer, method)(url, payload, format="json").status_code == 403
        assert getattr(client, method)(url.replace(str(home.pk), str(other.pk)), payload, format="json").status_code in (403,404)
    grant.refresh_from_db()
    export.refresh_from_db()
    home.refresh_from_db()
    assert grant.status == "active" and not export.deleted_at and home.name == "Home"
    for method, path, payload in paths:
        assert getattr(client, method)(base+path, payload, format="json").status_code == (204 if method=="delete" else 200)
    grant.refresh_from_db()
    export.refresh_from_db()
    home.refresh_from_db()
    assert grant.status == "removed" and export.deleted_at and home.name == "Changed"
    assert viewer.get(base+"enterprise/settings/").status_code == 403
