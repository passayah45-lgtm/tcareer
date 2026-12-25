"""Synthetic pilot journey: registration is neither verification nor publication."""
import pytest
from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework.test import APIClient

from apps.geo.models import Currency, Language
from apps.profiles.booking_models import TrialBooking
from apps.profiles.models import LanguageTeachingOffer
from apps.profiles.teaching_calendar import free_trial_slots
from apps.profiles.test_teaching_calendar import write
from apps.profiles.test_trial_booking import client, inputs, send
from apps.users.models import User
from apps.users.tests.factories import UserFactory
from apps.verification.models import SubjectType, VerificationRequest
from apps.verification.services import approve_verification


@pytest.mark.django_db
def test_new_google_instructor_to_first_free_trial(google_token):
    Language.objects.get_or_create(code="en", defaults={"name_en": "English", "is_content_language": True})
    Currency.objects.get_or_create(code="USD", defaults={"name": "Dollar"})
    register = reverse("users:google-auth")
    guest = APIClient()
    identity = {"id_token": google_token()}
    assert guest.post(register, identity, format="json").json()["data"]["role_required"]
    assert guest.post(register, {**identity, "role": "instructor"}, format="json").status_code == 201
    instructor = User.objects.get(email="google@example.com")
    teacher = client(instructor)
    links = teacher.get("/api/v1/staff/workspaces/", secure=True).json()["data"]["navigation"]["links"]
    assert links["Course instructor"] == "/instructor/dashboard"
    assert links["Language teaching"] == "/instructor/language-teaching"

    mine = "/api/v1/english/teaching-offer/"
    draft = teacher.put(mine, {
        "display_name": "Trial instructor", "biography": "English speaking practice",
        "qualifications": "Test qualification", "experience_years": 2, "levels": ["B1"],
        "specializations": ["conversation"], "price": "0", "currency": "USD",
        "trial_minutes": 30, "timezone": "UTC", "opted_in": True,
    }, format="json")
    assert draft.status_code == 200 and draft.data["application_status"] == "received"
    offer = LanguageTeachingOffer.objects.get(instructor__user=instructor)
    write(offer, weekly={day: [(540, 600)] for day in range(7)})
    assert not free_trial_slots(offer.pk)
    review = f"/api/v1/english/reviews/offers/{offer.pk}/"
    decision = {"decision": "approve", "revision": offer.revision}
    reviewer = client(UserFactory(role="platform_admin"))
    assert teacher.post(review, decision, format="json").status_code == 403
    assert reviewer.post(review, decision, format="json").status_code == 409

    submit = "/api/v1/verification/submit/"
    progress = "/api/v1/verification/my-status/"
    payload = {"subject_type": "instructor", "english_offer_id": str(offer.pk)}
    cases = VerificationRequest.objects.filter(subject_type=SubjectType.INSTRUCTOR, subject_id=offer.instructor_id)
    outsider = client(UserFactory(role="instructor"))
    assert outsider.post(submit, payload, format="json").status_code == 403
    assert reviewer.post(submit, payload, format="json").status_code == 403
    assert teacher.post(submit, {**payload, "subject_id": str(offer.instructor_id)}, format="json").status_code == 400
    assert teacher.post(submit, {**payload, "subject_type": "recruiter"}, format="json").status_code == 400
    LanguageTeachingOffer.objects.filter(pk=offer.pk).update(opted_in=False)
    assert teacher.post(submit, payload, format="json").status_code == 403
    LanguageTeachingOffer.objects.filter(pk=offer.pk).update(opted_in=True)
    assert not cases.exists()
    # Keep the original session, including its cached pre-submission profile.
    assert instructor.instructor_profile.verification_status == "pending"
    assert teacher.get(progress).json()["data"]["data"]["instructor"]["status"] == "pending"
    receipt = teacher.post(submit, payload, format="json")
    assert receipt.status_code == 201 and receipt.json()["data"]["data"]["status"] == "submitted"
    assert teacher.get(progress).json()["data"]["data"]["instructor"] == {"status": "submitted"}
    assert teacher.post(submit, payload, format="json").status_code == 403
    case = cases.get()
    assert case.submitted_by_id == instructor.pk and not free_trial_slots(offer.pk)
    verifier = UserFactory(is_staff=True)
    verifier.groups.add(Group.objects.get_or_create(name="verification_staff")[0])
    approve_verification(request_id=case.pk, staff_user=verifier, reason="Synthetic case reviewed")
    assert teacher.get(progress).json()["data"]["data"]["instructor"] == {"status": "verified"}
    assert teacher.post(submit, payload, format="json").status_code == 403
    assert cases.count() == 1
    assert reviewer.post(review, decision, format="json").status_code == 200
    assert not free_trial_slots(offer.pk)
    token = teacher.get(mine).data["edit_token"]
    assert teacher.post(mine + "publish/", {"edit_token": token}, format="json").status_code == 200

    offer.refresh_from_db()
    start, end = free_trial_slots(offer.pk)[0]
    learner = UserFactory(role="student")
    assert send(learner, inputs(offer, start)).status_code == 201
    booking = TrialBooking.objects.get(learner=learner, offer=offer)
    assert booking.price == 0 and booking.status == "confirmed"
    assert (start, end) not in free_trial_slots(offer.pk)
