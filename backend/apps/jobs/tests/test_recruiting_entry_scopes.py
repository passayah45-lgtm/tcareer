"""Database-free checks of scheduling and read-boundary decisions."""
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from apps.jobs.models import JobListing
from apps.jobs.services import JobAlertService, RecruitingService
from apps.organizations import views
from common.exceptions import PermissionError
from rest_framework.test import APIRequestFactory, force_authenticate


def test_extra_interviewers_are_scoped_and_required_participants_are_deduplicated():
    actor = SimpleNamespace(pk=uuid4())
    org = SimpleNamespace(memberships=Mock())
    application = SimpleNamespace(organization=org, candidate_id=uuid4())
    participant_ids = RecruitingService._interview_participants
    colleague = uuid4()
    members = org.memberships.filter.return_value.values_list
    members.return_value = [colleague]
    participants = participant_ids(actor, application, [actor.pk, application.candidate_id, colleague])
    assert participants == {str(actor.pk), str(application.candidate_id), str(colleague)}
    org.memberships.filter.assert_called_once_with(user_id__in={str(colleague)}, user__is_active=True, status="active")
    with pytest.raises(PermissionError):
        participant_ids(actor, application, [colleague, uuid4()])
    members.return_value = []
    with pytest.raises(PermissionError):
        participant_ids(actor, application, [colleague])


def test_recruiter_settings_reject_ordinary_tenant_member_before_reading_private_data(monkeypatch):
    org = SimpleNamespace(pk=uuid4())
    monkeypatch.setattr(views, "get_object_or_404", lambda *args, **kwargs: org)
    memberships = Mock()
    memberships.filter.side_effect = lambda **kw: SimpleNamespace(
        exists=lambda: kw["organization"] is org and "student" in kw["role__in"] and kw["status"] == "active"
    )
    pk = uuid4()
    user = SimpleNamespace(role="student", is_active=True, is_authenticated=True, is_superuser=False,
                           id=pk, pk=pk, organization_memberships=memberships)
    assert views.PermissionService.can_view_organization(user, org)
    request = APIRequestFactory().get("/")
    force_authenticate(request, user=user)
    response = views.organization_recruiter_settings(request, org.pk)
    assert response.status_code == 403
    assert "pending_invitations" not in response.data


def test_alerts_use_published_job_scope(monkeypatch):
    listings = Mock()
    jobs = listings.return_value.select_related.return_value.order_by.return_value
    jobs.__getitem__ = Mock(return_value=[])
    monkeypatch.setattr(JobListing, "open_listings", listings)
    assert JobAlertService.matching_jobs(SimpleNamespace(filters={})) == []
    listings.assert_called_once_with()
