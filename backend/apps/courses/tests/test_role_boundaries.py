import pytest
from django.contrib.auth.models import Group, Permission
from django.urls import reverse
from rest_framework.test import APIClient

from apps.courses.models import Enrollment
from apps.courses.tests.factories import FreeCourseFactory
from apps.users.tests.factories import UserFactory
from apps.geo.models import Currency, ExchangeRate
from apps.verification.services import generate_signed_document_url
from common.candidate_visibility import CandidateVisibilityService
from common.permission_service import PermissionService
from uuid import uuid4

pytestmark = pytest.mark.django_db


def grant(u, app, code):
    u.user_permissions.add(Permission.objects.get(content_type__app_label=app, codename=code))


@pytest.mark.parametrize("role", ["student","instructor","mentor","recruiter","content_moderator","company_admin","finance_admin","super_admin"])
def test_new_enrollment_after_explicit_participation(role):
    course = FreeCourseFactory()
    user = UserFactory(role=role, is_staff=role in ("content_moderator","super_admin"), is_superuser=role=="super_admin")
    c = APIClient()
    c.force_authenticate(user)
    url = f"/api/v1/courses/{course.pk}/"
    assert c.get(url+"participation/").data["can_enroll"] == (role=="student")
    if role != "student":
        assert c.post(url+"enroll/").status_code == 403
        assert not Enrollment.objects.filter(user=user).exists()
        grant(user,"courses","participate_as_learner")
    assert c.post(url+"enroll/").status_code == 201
    assert Enrollment.objects.filter(user=user,course=course).count() == 1
    user.user_permissions.clear()
    assert c.get(url+"participation/").data["enrollment"] == "active"


def test_independent_domain_grants_and_revocation():
    u = UserFactory(role="content_moderator", is_staff=True)
    c = APIClient()
    c.force_authenticate(u)
    other = UserFactory()
    assert not CandidateVisibilityService.can_view_resume(u,other)
    assert not CandidateVisibilityService.can_contact(u,other)
    assert not CandidateVisibilityService.can_view_portfolio(u,other)
    assert CandidateVisibilityService.can_view_resume(other,other)
    with pytest.raises(PermissionError):
        generate_signed_document_url(document_id=uuid4(), requesting_user=u)
    group = Group.objects.get_or_create(name="verification_staff")[0]
    u.groups.add(group)
    assert PermissionService.can_manage_verification(u)
    u.groups.remove(group)
    assert not PermissionService.can_manage_verification(u)
    url = reverse("geo:update_exchange_rate")
    for code in ("TSA","TSB"):
        Currency.objects.create(code=code,name=code,symbol=code)
    data = {"from_currency":"TSA","to_currency":"TSB","rate":"1.23"}
    assert c.post(url,data,format="json").status_code == 403
    assert not ExchangeRate.objects.filter(from_currency_id="TSA").exists()
    grant(u,"geo","change_exchangerate")
    assert c.post(url,data,format="json").status_code in (200,201)
    assert ExchangeRate.objects.filter(from_currency_id="TSA").count() == 1
    u.user_permissions.clear()
    assert c.post(url,data,format="json").status_code == 403


def test_assigned_case_visibility_and_revocation():
    from apps.verification.models import VerificationRequest
    from apps.profiles.models import InstructorProfile
    c = APIClient()
    officer = UserFactory(role="content_moderator",is_staff=True)
    owner = UserFactory(role="instructor")
    profile = InstructorProfile.objects.create(user=owner)
    case = VerificationRequest.objects.create(submitted_by=owner,subject_type="instructor",
        subject_id=profile.pk,assigned_to=officer,status="submitted")
    detail = reverse("verification:staff_detail",args=[case.pk])
    c.force_authenticate(officer)
    assert c.get(detail).status_code == 403
    grant(officer,"verification","view_verificationrequest")
    assert c.get(detail).status_code == 200
    assert c.post(reverse("verification:staff_approve",args=[case.pk]),{},format="json").status_code == 403
    case.status = "approved"
    case.save()
    assert c.get(detail).status_code == 404
    case.status = "submitted"
    case.assigned_to = None
    case.save()
    assert c.get(detail).status_code == 404
    officer.user_permissions.clear()
    assert c.get(detail).status_code == 403


def test_private_resume_download_requires_candidate_relationship():
    from apps.careers.models import CareerResume
    candidate = UserFactory()
    resume = CareerResume.objects.create(user=candidate,title="Demo private resume")
    c = APIClient()
    c.force_authenticate(UserFactory(role="content_moderator",is_staff=True))
    assert c.post(reverse("careers:career-resume-download",args=[resume.pk])).status_code == 403
