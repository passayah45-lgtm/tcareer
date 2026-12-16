import pytest
from django.utils import timezone
from apps.users.tests.factories import UserFactory
from apps.profiles import qa_timing
from apps.profiles.education_models import AcademicItem, StudySequence, TeacherRating
from apps.profiles.models import LearnerLanguageProfile
from apps.profiles.study_continuity import coverage
from apps.profiles.test_academic_library import people, CONTENT, BASE, publish, act, create
from apps.profiles.test_lesson_management import booked_lesson_fixture
from apps.profiles.test_teacher_quality import complete
from apps.profiles.test_teaching_calendar import calendar_offer_fixture, write, MONDAY
from apps.profiles.test_trial_booking import client

pytestmark = pytest.mark.django_db
HOME = "/api/v1/jobs/student/dashboard/?summary_only=1"
DIRECTORY = "/api/v1/english/teachers/"


def test_published_coverage_progress_and_history(people):
    author, _, publisher, learner = people
    create(author)
    assert not coverage({""})["A1"]["practice"]
    item = publish(people)
    release = AcademicItem.objects.get(pk=item["id"]).live
    meta = {k:CONTENT[k] for k in ("title","objective","level","skills","pathway","source","licence")}
    programme = publish(people, "curriculum", {**meta, "audience":"Readers", "completion":"Submit",
        "modules":[dict(title="First words", objective="Greet a visitor", resources=[str(release.practice_id)])]})
    counts = coverage({""})["A1"]
    assert counts["programmes"] == counts["practice"] == counts["skills"]["grammar"] == 1
    assert coverage({"business"})["A1"]["practice"] == 0
    LearnerLanguageProfile.objects.create(user=learner,language_id="en",skills=["reading"],current_level="A1")
    StudySequence.objects.create(learner=learner,local_qa=qa_timing.model() is not None,
        weekly_targets={"curriculum_edition":str(AcademicItem.objects.get(pk=programme["id"]).live_id)})
    user = client(learner)
    def progress():
        result = user.get(HOME).json()["data"]["english"]
        assert not {"expected", "definition", "answers", "guidance", "transcript"}.intersection(result)
        assert "Private guide" not in str(result)
        return result
    info = progress()
    assert info["curriculum"]["next"]["title"] == CONTENT["title"]
    assert info["suggested"] == "A1" and not info["measured"]
    assert user.get(BASE+"plan/").data["priorities"] == ["reading"]
    start = f"{BASE}practice/{release.practice_id}/start/"
    attempt = user.post(start).data
    detail = f"{BASE}attempts/{attempt['id']}/"
    assert client(UserFactory()).get(detail).status_code == 404
    assert client(UserFactory()).get(HOME).json()["data"]["english"] is None
    assert "expected" not in str(attempt["content"])
    assert user.put(detail,dict(submit=True,version=1,answers=["morning"]),format="json").status_code == 200
    assert progress()["curriculum"]["finished"] == 1
    act(publisher,item,"archive")
    assert user.post(start).status_code == 404
    assert coverage({""})["A1"]["practice"] == 0
    assert progress()["submitted"] == 1 and progress()["curriculum"]["finished"] == 1
    assert user.get(detail).data["result"]["correct"] == 1


def test_search_real_free_slot_and_recheck(offer, monkeypatch):
    monkeypatch.setattr(timezone, "now", lambda: MONDAY)
    def count(**filters):
        r=client(None).get(DIRECTORY,filters)
        assert r.status_code == 200, r.data
        return r.data["count"]
    assert not count(availability="week")
    write(offer,weekly={2:[(540,600)]})
    assert count(availability="week",timezone="UTC",min_experience=1,level="A2") == 1
    assert not count(min_experience=2) and not count(timezone="Asia/Kolkata")
    assert not count(min_rating=1)
    assert client(None).get(DIRECTORY,{"timezone":"Not/AZone"}).status_code == 400
    offer.opted_in=False
    offer.save()
    assert not count(availability="week")


def test_ratings_and_evidence_scope(setup, monkeypatch):
    monkeypatch.setattr(qa_timing, "model",lambda:None)
    booking, learner, _, offer=setup
    complete(booking)
    rating=TeacherRating.objects.create(learner=learner,instructor=offer.instructor,
        booking=booking,stars=4,comment="Public lesson feedback",visible=True)
    def results(score):
        return client(None).get(DIRECTORY,{"min_rating":score,"ratings":1}).data["results"]
    rows=results(4)
    assert rows[0]["rating"]["count"] == 1 and not results(5)
    assert str(learner.pk) not in str(rows)
    assert not {"documents","reviewer","confidential_note","evidence","attachments"} & rows[0].keys()
    rating.visible=False
    rating.save()
    assert not results(4)


def test_busy_slot_then_cancellation(setup):
    from apps.profiles.test_lesson_management import payload, post
    booking, learner, _, offer=setup
    from apps.profiles.teaching_calendar import available_this_week
    # Narrow the synthetic calendar to the one booked interval.
    cal = offer.instructor.teachingcalendar
    from apps.profiles.teaching_calendar import replace_rules
    replace_rules(actor=offer.instructor.user,instructor_id=offer.instructor_id,
        expected_revision=cal.revision, zone="UTC", weekly={booking.start.weekday():[(540,570)]},
        overrides={}, active=True)
    offers=type(offer).objects.filter(pk=offer.pk)
    assert not available_this_week(offers, timezone.now())
    assert post(booking,learner,payload(booking,learner,"cancel")).status_code==200
    assert available_this_week(offers,timezone.now()) == [offer.instructor_id]


def test_qualification_evidence_requires_current_assignment_and_document_grant(offer):
    from unittest.mock import patch
    from django.contrib.auth.models import Permission
    from apps.verification.models import IdentityVerificationDocument, VerificationRequest
    teacher=offer.instructor.user
    viewer, peer=UserFactory(role="internal"), UserFactory(role="internal")
    grant=Permission.objects.get(content_type__app_label="verification",codename="view_identityverificationdocument")
    case=VerificationRequest.objects.create(subject_type="instructor",subject_id=offer.instructor_id,
        submitted_by=teacher,status="under_review",assigned_to=viewer)
    document=IdentityVerificationDocument.objects.create(owner_type="instructor",owner_id=offer.instructor_id,
        document_type="other",s3_bucket="qa",s3_key="protected/qualification.pdf",file_name="qualification.pdf",
        file_size=124,mime_type="application/pdf",is_encrypted=True,uploaded_by=teacher)
    path=f"/api/v1/verification/staff/documents/{document.pk}/signed-url/"
    session=client(viewer)
    with patch("apps.verification.services._get_s3_client") as storage:
        storage.return_value.generate_presigned_url.return_value="https://example.invalid/qa"
        assert session.get(path).status_code == 403
        viewer.user_permissions.add(grant)
        peer.user_permissions.add(grant)
        assert session.get(path).status_code == 200
        case.assigned_to=peer
        case.save(update_fields=["assigned_to"])
        assert session.get(path).status_code == 403
        assert client(teacher).get(path).status_code == 403
        assert client(UserFactory()).get(path).status_code == 403
        assert client(peer).get(path).status_code == 200
        peer.user_permissions.remove(grant)
        assert client(peer).get(path).status_code == 403
        assert storage.call_count == 2


def test_professional_paths_require_live_links_and_active_subjects(people):
    from apps.profiles.education_models import ProfessionalCategory
    from apps.profiles.study_continuity import professional_paths
    subject, _=ProfessionalCategory.objects.get_or_create(seed_key="business-english",
        defaults={"name":"Business English"})
    assert not professional_paths("business")
    item=publish(people,data={**CONTENT,"professional_categories":[str(subject.pk)]})
    assert professional_paths("business")==[dict(id=subject.pk,title=subject.name,goal_match=True)]
    assert not professional_paths("academic")
    subject.archived=True
    subject.save()
    assert not professional_paths("business")
    subject.archived=False
    subject.save()
    act(people[2],item,"archive")
    assert not professional_paths("business")
