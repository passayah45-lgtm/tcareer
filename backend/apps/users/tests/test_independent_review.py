import pytest
from rest_framework.test import APIClient

from apps.users.models import User
from apps.users.serializers import RegisterSerializer, UpdateProfileSerializer
from apps.courses.models import AcademicReviewerProfile, ReviewAssignment
from apps.courses.tests.factories import FreeCourseFactory
from apps.assessments.models import QuizQuestion


pytestmark = pytest.mark.django_db
BASE = "/api/v1/"


@pytest.mark.parametrize("role", ["lead_reviewer","course_reviewer"])
def test_catalogue_browsing_is_not_candidate_or_learning_access(role):
    from apps.careers.models import Portfolio
    from apps.jobs.models import JobListing, JobApplication, SavedJob, RecentlyViewedJob
    from apps.tracks.models import CareerTrack, UserTrackEnrollment
    user,client=session()
    profile=AcademicReviewerProfile.objects.create(user=user,reviewer_role=role)
    job=JobListing.objects.create(title="Demo junior analyst",company_name="Demo",is_active=True)
    track=CareerTrack.objects.create(title="Demo analyst",slug="demo-analyst")
    course=FreeCourseFactory(status="published")
    for path in ["jobs/",f"jobs/{job.pk}/","courses/",f"courses/{course.slug}/","tracks/",f"tracks/{track.slug}/"]:
        assert APIClient().get(BASE+path).status_code==client.get(BASE+path).status_code==200
    assert client.get(BASE+f"tracks/{track.slug}/").data["can_start"] is False
    assert client.get(BASE+"staff/workspaces/").data["workspaces"]=={"LMS Review":"/reviewer/dashboard"}
    for method,path,payload in [
        ("get","jobs/student/saved/",{}),("post","jobs/student/saved/",{"job_id":str(job.pk)}),
        ("get","jobs/student/applications/",{}),("post",f"jobs/{job.pk}/draft/",{}),
        ("post",f"jobs/{job.pk}/preview/",{}),("post",f"jobs/{job.pk}/apply/",{}),
        ("get","careers/portfolio/me/",{}),("patch","careers/portfolio/me/",{"headline":"Should not be saved"}),
        ("get","careers/resumes/",{}),("post",f"tracks/{track.slug}/enroll/",{}),
        ("post",f"courses/{course.pk}/enroll/",{}),
    ]:
        response=getattr(client,method)(BASE+path,payload,format="json")
        assert response.status_code==403,(method,path,response.status_code)
    profile.is_active=False
    profile.save(update_fields=["is_active"])
    assert client.get(BASE+"courses/reviewer/queue/").status_code==403
    assert client.get(BASE+"jobs/").status_code==200
    assert not SavedJob.objects.filter(user=user).exists()
    assert not JobApplication.objects.filter(candidate=user).exists()
    assert not Portfolio.objects.filter(user=user).exists()
    assert not RecentlyViewedJob.objects.filter(user=user).exists()
    assert not UserTrackEnrollment.objects.filter(user=user).exists()


def test_student_with_reviewer_profile_retains_own_candidate_access():
    from apps.jobs.models import JobListing,SavedJob
    from apps.tracks.models import CareerTrack
    user,client=session("student")
    profile=AcademicReviewerProfile.objects.create(user=user,reviewer_role="course_reviewer")
    track=CareerTrack.objects.create(title="Demo analyst",slug="demo-analyst")
    job=JobListing.objects.create(title="Demo junior analyst",company_name="Demo",is_active=True)
    assert client.get(BASE+f"tracks/{track.slug}/").data["can_start"] is True
    assert client.post(BASE+"jobs/student/saved/",{"job_id":str(job.pk)},format="json").status_code==201
    assert client.get(BASE+"careers/portfolio/me/").status_code==200
    profile.is_active=False
    profile.save(update_fields=["is_active"])
    assert client.get(BASE+"courses/reviewer/queue/").status_code==403
    assert client.get(BASE+"jobs/student/saved/").status_code==200
    assert SavedJob.objects.filter(job=job,user=user).count()==1


def session(role="internal"):
    user = User.objects.create_user("independent@example.test", "PrivateTestOnly!", role=role)
    client = APIClient()
    login = client.post(BASE+"auth/login/", {"email":user.email,"password":"PrivateTestOnly!"},format="json")
    assert login.status_code == 200
    client.credentials(HTTP_AUTHORIZATION="Bearer "+login.data["access"])
    return user, client


@pytest.mark.django_db(transaction=True)
def test_classification_is_not_a_public_grant():
    assert "internal" not in RegisterSerializer().fields["role"].choices
    assert "role" not in UpdateProfileSerializer().fields
    user,client=session()
    assert not user.is_staff and not user.is_superuser and not user.get_all_permissions()
    assert client.get(BASE+"staff/workspaces/").data["workspaces"] == {}
    for path in ("courses/reviewer/queue/", "courses/mine/", "jobs/student/dashboard/",
                 "platform/management/dashboard/", "staff/management/overview/", "english/teaching-offer/"):
        assert client.get(BASE+path).status_code==403,path
    assert client.get(BASE+"auth/me/").status_code==200
    public=APIClient()
    denied=public.post(BASE+"auth/register/",{"email":"public@example.test","role":"internal","full_name":"Example User",
                       "password":"PrivateTestOnly!","password_confirm":"PrivateTestOnly!"},format="json")
    assert denied.status_code==400 and not User.objects.filter(email="public@example.test").exists()
    assert client.patch(BASE+"auth/me/update/",{"role":"instructor"},format="json").status_code==200
    user.refresh_from_db()
    assert user.role=="internal"


@pytest.mark.parametrize("role", ["internal", "instructor", "mentor"])
def test_internal_subject_scope_and_removed_membership(role):
    from apps.organizations.models import Organization, OrganizationMembership
    user,client=session(role)
    org=Organization.objects.create(name="Example faculty",organization_type="university")
    profile=AcademicReviewerProfile.objects.create(user=user,organization=org,reviewer_role="organization_academic_reviewer",subject_tags=["English"])
    before = client.get(BASE+"staff/workspaces/").data["workspaces"]
    if role == "internal":
        assert before == {}
    assert "LMS Review" not in before
    assert client.get(BASE+"courses/reviewer/queue/").status_code == 403
    membership=OrganizationMembership.objects.create(user=user,organization=org,role="mentor")
    course=FreeCourseFactory()
    for subject in ("English","History"):
        ReviewAssignment.objects.create(target_type="course",course=course,target_id=course.pk,assigned_reviewer=user,
                                       organization=org,subject=subject)
    data=client.get(BASE+"courses/reviewer/queue/").data
    assert [r["subject"] for r in data["results"]]==["English"]
    assert client.get(BASE+"courses/reviewer/dashboard/").data["metrics"]["total"] == 1
    membership.status="removed"
    membership.save(update_fields=["status"])
    assert client.get(BASE+"courses/reviewer/queue/").status_code==403
    assert client.get(BASE+"courses/reviewer/dashboard/").status_code==403
    assert client.get(BASE+"staff/workspaces/").data["workspaces"] == before
    if role == "instructor":
        assert client.get(BASE+"courses/mine/").status_code == 200
    assert AcademicReviewerProfile.objects.filter(pk=profile.pk,is_active=True).exists()


@pytest.mark.parametrize("role", ["internal", "instructor"])
def test_lesson_preview_and_decision_use_current_assignment(role):
    from apps.courses.tests.factories import LessonFactory
    from apps.courses.models import LessonStructuredReview
    user, client = session(role)
    profile = AcademicReviewerProfile.objects.create(user=user, reviewer_role="course_reviewer")
    lesson = LessonFactory(content="Private lesson example")
    other = LessonFactory(course=lesson.course)
    preview = BASE+f"courses/reviewer/lessons/{lesson.pk}/preview/"
    submit = BASE+f"courses/{lesson.course_id}/lessons/{lesson.pk}/structured-review/"
    assert APIClient().get(preview).status_code == 401
    assert client.get(preview).status_code == 403
    assert client.post(submit, {"decision":"approve"}, format="json").status_code == 403
    row = ReviewAssignment.objects.create(target_type="lesson", target_id=lesson.pk, course=lesson.course,
                                          lesson=lesson, assigned_reviewer=user)
    data = client.get(preview).data
    assert set(data) == {"course","course_title","title","content","type","status"}
    assert data["content"] == lesson.content and data["course"] == str(lesson.course_id)
    assert client.get(preview, {"course":str(other.pk)}).status_code == 403
    outsider = client.get(BASE+f"courses/reviewer/lessons/{other.pk}/preview/")
    assert outsider.status_code == 403 and other.content.encode() not in outsider.content
    profile.is_active = False
    profile.save()
    assert client.get(preview).status_code == 403
    assert client.post(submit, {"decision":"approve"}, format="json").status_code == 403
    profile.is_active = True
    profile.save()
    assert client.post(submit, {"section_comments":{"clarity":"Clear"}}, format="json").status_code == 400
    assert not LessonStructuredReview.objects.filter(lesson=lesson).exists()
    assert client.post(submit, {"decision":"approve"}, format="json").status_code == 201
    row.refresh_from_db()
    assert row.completed_at and row.review_status == "approved"
    assert client.get(preview).status_code == 403
    assert client.post(submit, {"decision":"approve"}, format="json").status_code == 403
    assert LessonStructuredReview.objects.filter(lesson=lesson).count() == 1


def test_search_and_queue_filters_match_dashboard_scope():
    from django.utils import timezone
    from apps.courses.tests.factories import LessonFactory
    user, client = session()
    AcademicReviewerProfile.objects.create(user=user, reviewer_role="course_reviewer")
    other = User.objects.create_user("other@example.test",role="internal")
    now = timezone.now()
    for title,who,status,priority in [("Giving directions",user,"needs_review","urgent"),
            ("Directions practice",user,"approved","normal"),("Secret directions",other,"needs_review","urgent")]:
        lesson = LessonFactory(title=title)
        ReviewAssignment.objects.create(target_type="lesson", target_id=lesson.pk, course=lesson.course,
            lesson=lesson, assigned_reviewer=who, review_status=status, priority=priority,
            completed_at=now if status=="approved" else None, due_date=now-timezone.timedelta(days=1))
    queue=BASE+"courses/reviewer/queue/"
    metrics=client.get(BASE+"courses/reviewer/dashboard/").data["metrics"]
    assert metrics["total"]==2 and metrics["approval_rate"]==50
    for filters,expected in [({"search":"DIRECTIONS"},2),({"completed":"true"},metrics["completed"]),
            ({"overdue":"true"},metrics["overdue"]),({"overdue":"false"},2),({"search":"Secret"},0),
            ({"search":"directions","priority":"urgent","status":"needs_review","target_type":"lesson"},1),
            ({"status":"approved"},1),({"target_type":"project"},0)]:
        response=client.get(queue,filters)
        assert response.status_code==200 and response.data["count"]==expected
        assert all("Secret" not in r["assignment_title"] for r in response.data["results"])


def test_review_preview_is_readable_without_loading_embeds():
    from apps.courses.review_text import lesson_review_text
    assert lesson_review_text("Two < three") == "Two < three"
    text = lesson_review_text('<p>Compare <b>tea</b> &amp; coffee.</p><p>Discuss.<br>Explain.</p>'
                            '<img src="private-location" alt="Coffee cup"><iframe>Embedded tool</iframe>')
    assert text.splitlines() == ["Compare tea & coffee.", "", "Discuss.", "Explain.", "Coffee cup"]


def test_lesson_preview_and_submission_recheck_tenant_subject_and_owner():
    from apps.organizations.models import Organization, OrganizationMembership
    from apps.courses.tests.factories import LessonFactory
    from apps.courses.models import LessonStructuredReview
    user, client = session()
    org = Organization.objects.create(name="Assigned faculty",organization_type="university")
    foreign = Organization.objects.create(name="Other faculty",organization_type="university")
    AcademicReviewerProfile.objects.create(user=user, organization=org, subject_tags=["English"],
                                          reviewer_role="organization_academic_reviewer")
    membership = OrganizationMembership.objects.create(user=user,organization=org,role="mentor")
    lesson = LessonFactory()
    row = ReviewAssignment.objects.create(target_type="lesson",target_id=lesson.pk,lesson=lesson,
        course=lesson.course,assigned_reviewer=user,organization=org,subject="English")
    read = BASE+f"courses/reviewer/lessons/{lesson.pk}/preview/"
    write = BASE+f"courses/{lesson.course_id}/lessons/{lesson.pk}/structured-review/"
    def denied():
        assert client.get(read).status_code == 403
        assert client.post(write, {"decision":"approve"}, format="json").status_code == 403
        assert not LessonStructuredReview.objects.filter(lesson=lesson).exists()
    assert client.get(read).status_code == 200
    ReviewAssignment.objects.filter(pk=row.pk).update(organization=foreign)
    denied()
    ReviewAssignment.objects.filter(pk=row.pk).update(organization=org,subject="History")
    denied()
    ReviewAssignment.objects.filter(pk=row.pk).update(subject="English")
    membership.status="removed"
    membership.save()
    denied()
    membership.status="active"
    membership.save()
    lesson.course.instructor=user
    lesson.course.save(update_fields=["instructor"])
    denied()


@pytest.mark.parametrize("role",["internal","instructor"])
def test_assigned_question_and_revocation_on_existing_token(role):
    user,client=session(role)
    course=FreeCourseFactory()
    question=QuizQuestion.objects.create(course=course,question_text="Choose a greeting.",options=["Hello","Bye"],correct_index=0)
    url=BASE+f"assessments/{course.pk}/questions/{question.pk}/structured-review/"
    profile=AcademicReviewerProfile.objects.create(user=user,reviewer_role="course_reviewer")
    assert client.get(BASE+"staff/workspaces/").data["workspaces"]["LMS Review"]=="/reviewer/dashboard"
    assert client.get(url).status_code==403
    row=ReviewAssignment.objects.create(target_type="assessment",target_id=question.pk,course=course,assigned_reviewer=user)
    assert client.get(url).data=={"prompt":question.question_text,"options":question.options}
    assert client.post(url,{"decision":"request_changes","notes":"Clarify the context."},format="json").status_code==201
    profile.is_active=False
    profile.save(update_fields=["is_active"])
    assert client.get(url).status_code==403
    assert client.post(url,{"decision":"approve"},format="json").status_code==403
    assert client.get(BASE+"courses/reviewer/queue/").status_code==403
    assert "LMS Review" not in client.get(BASE+"staff/workspaces/").data["workspaces"]
    assert client.get(BASE+"courses/mine/").status_code==(200 if role=="instructor" else 403)
    assert ReviewAssignment.objects.filter(pk=row.pk).exists()
