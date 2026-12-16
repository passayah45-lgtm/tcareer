"""Object-level companion to the historical admission sweep. Synthetic test databases only."""
import os
from pathlib import Path
import re
from unittest.mock import patch

import pytest
from django.db import transaction
from django.urls import resolve
from django.utils import timezone

from role_method_check import METHODS, UserFactory, signed
from apps.courses.tests.factories import CourseFactory, FreeCourseFactory, EnrollmentFactory, LessonFactory
from apps.profiles.test_academic_library import people as editorial_staff  # noqa: F401
from apps.profiles.test_postlesson import ended, booked_lesson_fixture, calendar_offer_fixture  # noqa: F401

pytestmark = pytest.mark.django_db


@pytest.fixture(scope="module", autouse=True)
def enforce_depth():
    """Full gate requires an authorized result and a revoked-session denial per original method."""
    yield
    if os.environ.get("TCAREER_REQUIRE_DEPTH") == "1":
        ledger = Path(__file__).resolve().parents[1] / "platform-role-architecture-methods.md"
        expected = {}
        for row in ledger.read_text(encoding="utf-8").splitlines():
            if row.startswith("| ") and "| Admission only |" in row:
                _, number, method, *_ = row.split("|")
                expected[int(number)] = method.strip().replace("`", "")
        assert len(expected) == 92
        assert verified == expected


verified = {}


def call(actor, number, *objects, data=None, expected=200):
    verb, template = METHODS[number - 1].split()
    values = iter(objects)
    path = re.sub(r"<[^>]+>", lambda _: str(next(values)), template)
    assert next(values, None) is None and "/" + resolve(path).route == template
    response = getattr(actor, verb.lower())(path, data or {}, format="json")
    allowed = expected if isinstance(expected, tuple) else (expected,)
    assert response.status_code in allowed, (number, response.status_code, allowed)
    if 200 <= response.status_code < 300 and number not in verified:
        # Replay the same bearer against the same route with only account status changed.
        # Roll back this local status change even if the assertion fails.
        user = response.wsgi_request.user
        with transaction.atomic():
            changed = type(user).objects.filter(pk=user.pk, is_active=True).update(is_active=False)
            assert changed == 1
            replay = getattr(actor, verb.lower())(path, data or {}, format="json")
            assert replay.status_code == 401, (number, replay.status_code)
            transaction.set_rollback(True)
        verified[number] = METHODS[number - 1]
    return response.data


def isolated(result, own, foreign):
    assert str(own) in str(result)
    assert str(foreign) not in str(result)


@pytest.mark.parametrize("kind,read,edit,archive", [
    ("Cohort", 121, 122, 120), ("Department", 125, None, 124), ("OrganizationTeam", 133, 134, 132),
])
def test_enterprise(kind, read, edit, archive):
    from apps.organizations import models as org
    home, other = [org.Organization.objects.create(name=n, organization_type="company") for n in ("A", "B")]
    manager, reader = UserFactory(), UserFactory()
    grant = org.OrganizationMembership.objects.create(user=manager, organization=home, role="company_admin")
    org.OrganizationMembership.objects.create(user=reader, organization=home, role="report_viewer")
    client, viewer = signed(manager), signed(reader)
    model = getattr(org, kind)
    mine, foreign = [model.objects.create(organization=o, name=n) for o, n in ((home, "Alpha"), (other, "Beta"))]
    for action in filter(None, [read, edit, archive]):
        call(client, action, home.pk, foreign.pk, data={"name": "Wrong"}, expected=404)
        call(client, action, other.pk, foreign.pk, data={"name": "Wrong"}, expected=403)
        if action != read:
            call(viewer, action, home.pk, mine.pk, data={"name": "Wrong"}, expected=403)
    isolated(call(viewer, read, home.pk, mine.pk), mine.pk, foreign.pk)
    if edit:
        call(client, edit, home.pk, mine.pk, data={"name": "Updated"})
        mine.refresh_from_db()
        assert mine.name == "Updated"
    grant.status = "removed"
    grant.save()
    for action in filter(None, [read, edit, archive]):
        call(client, action, home.pk, mine.pk, data={"name": "Wrong"}, expected=403)
    grant.status = "active"
    grant.save()
    call(client, archive, home.pk, mine.pk, expected=204)
    mine.refresh_from_db()
    foreign.refresh_from_db()
    assert mine.status == "archived" and foreign.status != "archived" and foreign.name == "Beta"


def test_recruiter_revocation():
    from apps.organizations.models import Organization, OrganizationMembership, OrganizationRecruiterEntitlement
    from apps.jobs.models import SavedCandidate, TalentPool
    recruiter, applicant = UserFactory(role="recruiter"), UserFactory()
    client = signed(recruiter)
    home, other = [Organization.objects.create(name=n, organization_type="company") for n in ("A", "B")]
    grant = OrganizationMembership.objects.create(user=recruiter, organization=home, role="recruiter")
    for org in (home, other):
        OrganizationRecruiterEntitlement.objects.create(organization=org, can_search_candidates=True)
        SavedCandidate.objects.create(organization=org, saved_by=recruiter, candidate=applicant)
    for target in (other, home):
        if target == home:
            call(client, 109, home.pk, data={"name": "QA pool", "organization": str(other.pk)}, expected=201)
            call(client, 107, home.pk, applicant.pk)
            grant.status = "removed"
            grant.save()
        call(client, 109, target.pk, data={"name": "Wrong"}, expected=403)
        call(client, 107, target.pk, applicant.pk, expected=403)
    assert TalentPool.objects.get().organization == home
    assert SavedCandidate.objects.get().organization == other


def test_personal_settings(django_capture_on_commit_callbacks):
    from apps.users.views import PrivacyService
    from apps.notifications.models import EmailSuppression
    owner, peer = UserFactory(is_email_verified=False), UserFactory(is_email_verified=True)
    client = signed(owner)
    for user in (owner, peer):
        prefs = PrivacyService.get_settings(user)
        prefs.open_to_work = user == owner
        prefs.save()
        EmailSuppression.objects.create(user=user, email=user.email)
    forged = {"user": str(peer.pk), "email": peer.email}
    assert call(client, 43, data=forged)["open_to_work"] is True
    assert call(signed(peer), 43)["open_to_work"] is False
    with patch("tasks.email.send_verification_email.delay") as send:
        with django_capture_on_commit_callbacks(execute=True):
            call(signed(peer), 44, expected=400)
        send.assert_not_called()
        with django_capture_on_commit_callbacks(execute=True):
            call(client, 44, data=forged)
            send.assert_not_called()
        send.assert_called_once()
        assert send.call_args.args[0] == str(owner.pk)
    call(client, 115, data=forged)
    assert EmailSuppression.objects.get(is_active=True).user == peer


def test_candidate_lists():
    from apps.jobs.models import JobAlert, JobListing, RecentlyViewedJob, SavedJobCollection
    owner, peer = UserFactory(), UserFactory()
    for user, label in [(owner, "UniqueMine"), (peer, "UniquePeer")]:
        job = JobListing.objects.create(title=label, company_name="Example", is_active=True)
        RecentlyViewedJob.objects.create(user=user, job=job, last_viewed_at=timezone.now())
        SavedJobCollection.objects.create(user=user, name=label)
        client = signed(user)
        call(client, 111, data={"name": label, "user": str(peer.pk)}, expected=201)
        assert JobAlert.objects.get(name=label).user == user
        assert "tracked" in str(call(client, 97, job.pk))
        job.is_active = False
        job.save()
        call(client, 97, job.pk, expected=404)
    for number in (110, 112, 113):
        isolated(call(signed(owner), number, data={"user": str(peer.pk)}), "UniqueMine", "UniquePeer")


def test_tracks_and_portfolio():
    from apps.tracks.models import CareerTrack, UserTrackEnrollment
    from apps.careers.models import Portfolio, PortfolioSkill, PortfolioProject, PortfolioProjectMedia
    owner, peer = UserFactory(), UserFactory()
    client, outsider = signed(owner), signed(peer)
    for user, label in [(peer, "UniquePeer"), (owner, "UniqueMine")]:
        track = CareerTrack.objects.create(title=label, slug=label.lower(), is_active=True)
        enrollment = UserTrackEnrollment.objects.create(user=user, track=track)
        portfolio, _ = Portfolio.objects.get_or_create(user=user)
        PortfolioSkill.objects.create(portfolio=portfolio, name=label)
        project = PortfolioProject.objects.create(portfolio=portfolio, title=label)
        media = PortfolioProjectMedia.objects.create(project=project, title=label, media_type="image",
                                                     url="https://example.test/image.png")
    for number in (45, 49, 141):
        isolated(call(client, number), "UniqueMine", "UniquePeer")
    call(outsider, 140, track.slug, expected=404)
    call(client, 140, track.slug, data={"courses_completed": 999})
    enrollment.refresh_from_db()
    assert enrollment.courses_completed == 0
    call(client, 50, data={"user": str(peer.pk)})
    isolated(call(client, 49), "UniqueMine", "UniquePeer")
    call(outsider, 46, project.pk, expected=404)
    isolated(call(client, 46, project.pk), "UniqueMine", "UniquePeer")
    for number in (48, 47):
        call(outsider, number, project.pk, media.pk, data={"title": "Wrong"}, expected=404)
        media.refresh_from_db()
        assert media.title == "UniqueMine"
    call(client, 48, project.pk, media.pk, data={"title": "Edited"})
    media.refresh_from_db()
    assert media.title == "Edited"
    call(client, 47, project.pk, media.pk, expected=204)
    assert not PortfolioProjectMedia.objects.filter(pk=media.pk).exists()
    with patch("apps.careers.views.ResumeService.generate_pdf", return_value="local-only") as pdf:
        call(client, 51, data={"user": str(peer.pk)})
        assert pdf.call_args.args[0].user_id == owner.pk


def test_ai_owner_projections():
    from apps.ai_platform import models as ai
    from apps.ai_tutor.models import TutorConversation, TutorMessage
    from apps.courses.tests.factories import EnrollmentFactory, LessonFactory, LessonProgressFactory
    owner, peer = UserFactory(), UserFactory()
    lesson = LessonFactory()
    records = {}
    for actor, marker in ((owner, "Primary"), (peer, "Secondary")):
        records[actor] = {
            3: ai.AICareerGoal.objects.create(user=actor, title=marker, target_role=marker),
            5: ai.AIConversation.objects.create(user=actor, title=marker),
            13: ai.AIFeedback.objects.create(user=actor, feature="chat", rating="positive"),
            14: ai.AIRequest.objects.create(user=actor, feature="chat"),
            22: ai.AIJob.objects.create(user=actor, feature="chat"),
            30: LessonProgressFactory(lesson=lesson, enrollment=EnrollmentFactory(user=actor, course=lesson.course),
                                      is_completed=True, completed_at=timezone.now()),
        }
        convo = TutorConversation.objects.create(user=actor, lesson=lesson)
        TutorMessage.objects.create(conversation=convo, role="user", content=marker)
    client = signed(owner)
    summary = call(client, 1)
    assert summary["requests"] == summary["conversations"] == 1
    assert "estimated_cost" not in str(summary)
    for number, record in records[owner].items():
        result = call(client, number, data={"user": str(peer.pk), "kind": "lessons"})
        isolated(result, record.pk, records[peer][number].pk)
        assert "estimated_cost" not in str(result)
    isolated(call(client, 15, lesson.pk), "Primary", "Secondary")
    call(client, 16, lesson.pk)
    assert call(client, 15, lesson.pk) == []
    isolated(call(signed(peer), 15, lesson.pk), "Secondary", "Primary")
    call(signed(peer), 4, owner.pk, expected=403)
    assert "career_growth" in call(signed(UserFactory(role="platform_admin")), 4, owner.pk)
    ai.AIProvider.objects.create(name="PrivateConfig", provider_type="local", is_active=True)
    assert "PrivateConfig" not in str(call(client, 37))
    assert "PrivateConfig" in str(call(signed(UserFactory(role="platform_admin")), 37))


def test_interview_transition_scope():
    from apps.ai_platform.models import AIInterviewSession
    from apps.organizations.models import Organization, OrganizationMembership
    owner, linked, outsider = UserFactory(), UserFactory(), UserFactory()
    org = Organization.objects.create(name="Team", organization_type="company")
    grant = OrganizationMembership.objects.create(organization=org, user=linked, role="company_admin")
    session = AIInterviewSession.objects.create(user=owner, status="active", organization=org)
    delegate = signed(linked)
    for number, state in [(19, "paused"), (20, "active"), (17, "cancelled")]:
        before = session.status
        call(signed(outsider), number, session.pk, expected=403)
        if number != 19:
            call(delegate, number, session.pk, expected=403)
        session.refresh_from_db()
        assert session.status == before
        call(signed(owner), number, session.pk)
        session.refresh_from_db()
        assert session.status == state
        grant.status = "removed"
        grant.save()


@pytest.mark.parametrize("number", [2, 21, 23, 27, 29, 31, 36])
def test_feature_context(number, settings):
    from apps.ai_platform.models import AIRequest, AIJob
    from apps.organizations.models import Organization, OrganizationMembership
    assert tuple(settings.AI_AUTHORIZED_PROVIDER_TYPES) == ("mock",)
    org = Organization.objects.create(name="Scope", organization_type="company")
    user = UserFactory()
    client = signed(user)
    prompt = {"input_text": "Practice a professional introduction."}
    payload = {23: {"feature": "chat", "input_payload": prompt}, 27: {"query": "Introduction"}}.get(number, prompt)
    payload["organization_id"] = str(org.pk)
    call(client, number, data=payload, expected=403)
    assert not AIRequest.objects.filter(user=user).exists() and not AIJob.objects.filter(user=user).exists()
    membership = OrganizationMembership.objects.create(organization=org, user=user, role="company_admin")
    result = call(client, number, data=payload, expected=202 if number == 23 else 200)
    model = AIJob if number == 23 else AIRequest
    if number != 27:
        assert model.objects.filter(user=user, organization=org).exists()
    assert "estimated_cost" not in str(result)
    count = model.objects.count()
    membership.status = "removed"
    membership.save()
    call(client, number, data=payload, expected=403)
    assert model.objects.count() == count


def test_platform_ai_controls(settings):
    from apps.ai_platform.services import AIService
    from apps.ai_platform.models import AIFeature
    assert tuple(settings.AI_AUTHORIZED_PROVIDER_TYPES) == ("mock",)
    admin = UserFactory(role="platform_admin")
    client, bare = signed(admin), signed(UserFactory(is_staff=True))
    record = AIService.generate_text(user=UserFactory(), feature=AIFeature.CHAT, input_text="Local test")["request"]
    bodies = {
        7: {"request_id": str(record.pk), "actual_cost": "0.000001"},
        9: {"name": "QA only", "feature": "chat"},
        12: {"feature": "chat", "is_enabled": True, "user": str(admin.pk), "organization": None},
        25: {"name": "QA retrieval", "feature": "chat"},
        28: {"backend": "local"},
        32: {"name": "QA suite", "suite_type": "unsafe_url", "feature": "chat"},
    }
    for number in (7, 9, 10, 12, 25, 26, 28, 32):
        body = bodies[number]
        call(bare, number, data=body, expected=403)
        result = call(client, number, data=body, expected={7: 200, 10: 202, 26: 200, 28: 200}.get(number, 201))
        if number in (9, 25):
            bodies[number + 1] = {"dataset_id": str(result["id"])}
        if number == 7:
            assert result["request_id"] == str(record.pk)
    admin.role = "student"
    admin.save()
    for number, body in bodies.items():
        call(client, number, data=body, expected=403)


def test_enrolled_learner():
    from apps.community.models import DiscussionThread
    course = FreeCourseFactory()
    lesson = LessonFactory(course=course, is_free_preview=False)
    enrollment = EnrollmentFactory(course=course)
    student, other = signed(enrollment.user), signed(UserFactory())
    body = {"title": "Question", "body": "Example question"}
    call(other, 69, course.pk, expected=(403, 404))
    call(student, 69, course.pk)
    call(other, 57, lesson.pk, data=body, expected=(403, 404))
    call(student, 57, lesson.pk, data=body, expected=201)
    thread = DiscussionThread.objects.get(lesson=lesson)
    assert thread.author == enrollment.user
    call(other, 58, thread.pk, expected=403)
    call(student, 58, thread.pk, expected=204)
    for number in (42, 56):
        call(student, number, course.pk, data={"stars": 4}, expected=403)
    enrollment.status = "completed"
    enrollment.save()
    for number in (42, 56):
        call(student, number, course.pk, data={"stars": 4}, expected=201)
    enrollment.status = "expired"
    enrollment.save()
    call(student, 57, lesson.pk, data=body, expected=(403, 404))


def test_course_owner():
    from apps.courses.services import LessonVersionService
    first, second = CourseFactory(), CourseFactory()
    client, peer = signed(first.instructor), signed(second.instructor)
    for number, data, code in [
        (78, {"title": "Scope test"}, 200),
        (68, {"title": "Lesson test", "lesson_type": "text", "position": 20}, 201),
        (77, {"comments": "Review requested"}, 201),
    ]:
        call(peer, number, first.pk, data=data, expected=403)
        call(client, number, first.pk, data=data, expected=code)
    lesson = first.lessons.get()
    foreign = LessonFactory(course=second)
    def capture(item):
        return str(LessonVersionService.capture(item, item.course.instructor, summary="Audit").pk)
    body = {"left_version_id": capture(lesson), "right_version_id": capture(lesson)}
    call(peer, 67, first.pk, lesson.pk, data=body, expected=403)
    call(client, 67, first.pk, lesson.pk, data=body)
    call(client, 67, first.pk, lesson.pk, data={**body, "right_version_id": capture(foreign)}, expected=404)
    call(peer, 59, first.pk, expected=403)
    first.refresh_from_db()
    assert first.deleted_at is None and first.title == "Scope test"
    call(client, 59, first.pk, expected=204)
    first.refresh_from_db()
    assert first.deleted_at is not None


def test_lesson_media_scope(django_capture_on_commit_callbacks):
    course = CourseFactory()
    client, peer = signed(course.instructor), signed(CourseFactory().instructor)
    lesson = LessonFactory(course=course)
    key = f"courses/{course.pk}/lessons/{lesson.pk}/original/sample.mp4"
    with patch("apps.courses.services.generate_presigned_upload_url", return_value={"key": key}) as signer, \
            patch("tasks.video.trigger_transcoding.delay") as send:
        for number, payload in [(63, {"file_name": "sample.mp4"}), (60, {"s3_key": key})]:
            call(peer, number, course.pk, lesson.pk, data=payload, expected=403)
            send.assert_not_called()
            if number == 63:
                signer.assert_not_called()
            with django_capture_on_commit_callbacks(execute=True):
                call(client, number, course.pk, lesson.pk, data=payload)
        send.assert_called_once()
        assert send.call_args.kwargs["s3_key"] == key
        call(client, 60, course.pk, lesson.pk, data={"s3_key": "different-upload.mp4"}, expected=(400, 403, 409))
        send.assert_called_once()


def review_pair(carrier="internal"):
    from apps.courses.models import AcademicReviewerProfile
    lead, reviewer = UserFactory(role="internal"), UserFactory(role=carrier)
    AcademicReviewerProfile.objects.create(user=lead, reviewer_role="lead_reviewer")
    AcademicReviewerProfile.objects.create(user=reviewer, reviewer_role="course_reviewer")
    return lead, reviewer


def assign(course, target, kind, pair):
    from apps.courses.models import ReviewAssignment
    lead, reviewer = pair
    return ReviewAssignment.objects.create(course=course, target_id=target.pk, target_type=kind,
                                           lesson=target if kind == "lesson" else None,
                                           assigned_by=lead, assigned_reviewer=reviewer)


def decision(course, target, kind, number, args, data, code=200):
    # Legacy unstructured decisions are not on the internal route allowlist.
    if number in (40, 61):
        internal = review_pair()
        assign(course, target, kind, internal)
        call(signed(internal[1]), number, *args, data=data, expected=403)
    carrier = "mentor" if number in (40, 61) else "internal"
    pair = review_pair(carrier)
    reviewer = pair[1]
    client = signed(reviewer)
    assign(course, target, kind, pair)
    call(signed(course.instructor), number, *args, data=data, expected=403)
    call(signed(review_pair(carrier)[1]), number, *args, data=data, expected=403)
    profile = reviewer.academic_reviewer_profile
    profile.is_active = False
    profile.save()
    call(client, number, *args, data=data, expected=403)
    profile.is_active = True
    profile.save()
    return call(client, number, *args, data=data, expected=code)


def test_question_lifecycle():
    from apps.assessments.models import QuizQuestion
    course, other = CourseFactory(), CourseFactory()
    owner, peer = signed(course.instructor), signed(other.instructor)
    body = {"question_text": "Select one", "options": ["A", "B", "C", "D"], "correct_index": 2, "position": 1}
    call(peer, 41, course.pk, data=body, expected=403)
    call(owner, 41, course.pk, data=body, expected=201)
    q = QuizQuestion.objects.get(course=course)
    for number in (39, 38):
        call(peer, number, course.pk, q.pk, data=body, expected=403)
        call(peer, number, other.pk, q.pk, data=body, expected=404)
    call(owner, 39, course.pk, q.pk, data={"review_status": "approved", "is_certificate_eligible": True})
    q.refresh_from_db()
    assert not q.is_certificate_eligible and q.review_status != "approved"
    decision(course, q, "assessment", 40, [course.pk, q.pk], {})
    q.refresh_from_db()
    assert q.review_status == "approved"
    call(owner, 38, course.pk, q.pk, expected=204)
    assert not QuizQuestion.objects.filter(pk=q.pk).exists()


def test_lesson_and_publication():
    course = CourseFactory()
    lesson = LessonFactory(course=course, content="Approved content", lesson_type="text",
                           review_status="needs_review", published_version=1)
    decision(course, lesson, "lesson", 61, [course.pk, lesson.pk], {"status": "approved"})
    decision(course, course, "course", 76, [course.pk], {"status": "approved"}, 201)
    call(signed(CourseFactory().instructor), 73, course.pk, expected=403)
    call(signed(course.instructor), 73, course.pk)
    course.refresh_from_db()
    assert course.status == "published"


def test_projects():
    from apps.courses.models import CourseProject
    course = CourseFactory()
    data = {"instructions": "Write a dialogue."}
    call(signed(CourseFactory().instructor), 70, course.pk, data=data, expected=403)
    call(signed(course.instructor), 70, course.pk, data=data)
    project = CourseProject.objects.get(course=course)
    decision(course, project, "project", 71, [course.pk], {"decision": "approve"}, 201)


def test_assignments():
    course = CourseFactory()
    pair = review_pair()
    task = assign(course, course, "course", pair)
    replacement = review_pair()[1]
    data = {"reviewer_id": str(replacement.pk), "reason": "Schedule"}
    call(signed(pair[1]), 86, task.pk, data=data, expected=403)
    call(signed(pair[0]), 86, task.pk, data=data)
    task.refresh_from_db()
    assert task.assigned_reviewer == replacement
    call(signed(pair[1]), 76, course.pk, data={"status": "approved"}, expected=403)
    for person, code in [(CourseFactory().instructor, 403), (course.instructor, 200)]:
        call(signed(person), 87, task.pk, data={"response": "Ready"}, expected=code)


def test_author_reporting():
    first, second = CourseFactory(), CourseFactory()
    call(signed(UserFactory(is_staff=True)), 79, expected=403)
    from apps.audit.models import AuditLog
    row = AuditLog.objects.create(action="lesson_review_status_changed", target_type="lesson", target_id="local")
    result = call(signed(UserFactory(role="platform_admin")), 79)
    assert str(row.pk) in str(result) and "timestamp" in str(result)
    result = call(signed(first.instructor), 80)
    assert str(second.pk) not in str(result) and second.title not in str(result)
    assert 1 in result.values()


def test_resource_scope():
    from apps.courses.models import ResourceLibraryItem
    course, other = CourseFactory(), CourseFactory()
    owner, peer = signed(course.instructor), signed(other.instructor)
    payload = {"title": "Worksheet", "resource_type": "pdf", "course_id": str(course.pk)}
    call(peer, 82, data=payload, expected=403)
    call(owner, 82, data=payload, expected=201)
    item = ResourceLibraryItem.objects.get(owner=course.instructor)
    assert str(item.pk) in str(call(owner, 81))
    assert str(item.pk) not in str(call(peer, 81))
    pair = review_pair("mentor")
    assign(course, item, "resource", pair)
    call(signed(review_pair("mentor")[1]), 84, item.pk, expected=403)
    assigned = signed(pair[1])
    profile = pair[1].academic_reviewer_profile
    profile.is_active = False
    profile.save()
    call(assigned, 84, item.pk, expected=403)
    call(assigned, 83, item.pk, data={"status": "changes_requested"}, expected=403)
    profile.is_active = True
    profile.save()
    call(assigned, 84, item.pk)
    for user, code in [(other.instructor, 403), (course.instructor, 403), (pair[1], 200)]:
        call(signed(user), 83, item.pk, data={"status": "changes_requested"}, expected=code)
    with patch("apps.courses.services.generate_presigned_upload_url", return_value={"key": "fixture.pdf"}) as signer:
        data = {"course_id": str(course.pk), "file_name": "fixture.pdf", "file_size": 10,
                "content_type": "application/pdf"}
        call(peer, 85, data=data, expected=403)
        signer.assert_not_called()
        call(owner, 85, data=data, expected=201)
        signer.assert_called_once()


def test_homework(ended):
    from uuid import uuid4
    booking, teacher, _ = ended
    learner = signed(booking.learner)
    task = booking.homework.create(definition={}, category="grammar", state="assigned", token=uuid4())
    def attachment(submitted):
        return task.files.create(owner=booking.learner, client_id=uuid4(), blob=uuid4().hex,
                                 size=1, name="sample.txt", submitted=submitted)
    draft, sent = attachment(False), attachment(True)
    for client, code in [(teacher, 403), (signed(UserFactory()), 404), (learner, 204)]:
        call(client, 90, booking.pk, task.pk, draft.client_id, expected=code)
    call(learner, 90, booking.pk, task.pk, sent.client_id, expected=204)
    assert task.files.get().pk == sent.pk


def test_offer_queue(offer):
    from django.contrib.auth.models import Permission
    person = UserFactory(is_staff=True)
    client = signed(person)
    grant = Permission.objects.get(content_type__app_label="profiles", codename="review_english_offer")
    call(client, 91, expected=403)
    person.user_permissions.add(grant)
    assert str(offer.pk) in str(call(client, 91))
    person.user_permissions.remove(grant)
    call(client, 91, expected=403)


def test_english_study(editorial_staff):
    from apps.profiles.test_english_education import resource
    from apps.profiles.education_models import PracticeAttempt
    from apps.users.staff_models import StaffAppointment
    author, _, _, learner = editorial_staff
    editor, client = signed(author), signed(learner)
    call(client, 92, expected=403)
    assert "rights" in call(editor, 92)
    StaffAppointment.objects.filter(holder=author).update(state="suspended")
    call(editor, 92, expected=403)
    taxonomy = call(client, 93)
    assert set(taxonomy) == {"levels", "skills", "pathways"}
    item = resource(author)
    mine, other = [PracticeAttempt.objects.create(learner=u, resource=item) for u in (learner, UserFactory())]
    isolated(call(client, 94), mine.pk, other.pk)
    assert set(call(client, 95, item.pk)) == {"policy"}
    item.course = CourseFactory()
    item.save()
    call(client, 95, item.pk, expected=404)
