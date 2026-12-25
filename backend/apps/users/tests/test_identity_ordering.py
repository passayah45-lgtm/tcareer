"""Equal creation times must not let a random UUID restore staff privileges."""
from datetime import timedelta
from unittest.mock import patch
from uuid import UUID

import pytest
from django.utils import timezone

from apps.users.lifecycle import current_leaders
from apps.users.staff_access import identity, verified
from apps.users.staff_models import StaffAppointment, StaffDepartment, StaffIdentityDecision
from apps.users.tests.factories import AdminFactory, UserFactory
from apps.users.tests.test_governance_reconciliation import session

pytestmark = pytest.mark.django_db


@pytest.fixture
def director():
    department, _ = StaffDepartment.objects.get_or_create(code="academic", defaults={"name": "Academic"})
    # Model a historical active post. Suspension must not mask a faulty identity lookup.
    return StaffAppointment.objects.create(
        holder=UserFactory(role="internal", is_email_verified=True),
        issuer=AdminFactory(), department=department, role="academic_director",
        state="active", accepted_at=timezone.now(), pathway="general",
    )


def decision(post, pk, status, at, qa=False):
    with patch("django.utils.timezone.now", return_value=at):
        return StaffIdentityDecision.objects.create(
            id=UUID(int=pk), holder=post.holder, verifier=post.issuer, status=status,
            method="qa_fixture" if qa else "in_person", local_qa=qa,
        )


def listed(post):
    return current_leaders(StaffAppointment.objects.filter(pk=post.pk)).exists()


@pytest.mark.parametrize("negative", ["revoked", "rejected"])
@pytest.mark.parametrize("approval_id", [1, 3])
@pytest.mark.parametrize("qa", [False, True])
def test_tied_negative_wins_for_both_uuid_orders(director, settings, negative, approval_id, qa):
    settings.CLASSROOM_LOCAL = qa
    stamp = timezone.now()
    decision(director, approval_id, "verified", stamp, qa)
    denied = decision(director, 2, negative, stamp, qa)
    assert not listed(director)
    assert not verified(director.holder)
    assert identity(director.holder) == denied


def test_tie_blocks_existing_session_without_touching_the_appointment(director, settings):
    settings.CLASSROOM_LOCAL = False
    stamp = timezone.now()
    decision(director, 3, "verified", stamp)
    client = session(director.holder)
    desk = "/api/v1/staff/management/overview/"
    assert client.get(desk).status_code == 200
    decision(director, 1, "revoked", stamp)
    assert client.get(desk).status_code == 403
    director.refresh_from_db()
    assert director.state == "active"
    assert StaffIdentityDecision.objects.filter(holder=director.holder).count() == 2


def test_only_unique_latest_approval_in_same_scope_counts(director, settings):
    settings.CLASSROOM_LOCAL = False
    stamp = timezone.now()
    decision(director, 9, "revoked", stamp - timedelta(seconds=1))
    decision(director, 8, "verified", stamp)
    decision(director, 7, "revoked", stamp, qa=True)
    assert verified(director.holder) and listed(director)
    decision(director, 6, "verified", stamp)
    assert not verified(director.holder)
    assert not listed(director)
    # Ambiguity must not be mistaken for absence of identity history.
    assert identity(director.holder) is not None
    decision(director, 1, "verified", stamp + timedelta(seconds=1))
    assert verified(director.holder) and listed(director)


def test_bulk_directory_matches_individual_checks_in_one_query(director, settings, django_assert_num_queries):
    settings.CLASSROOM_LOCAL = False
    stamp = timezone.now()
    second = StaffAppointment.objects.create(
        holder=UserFactory(role="internal", is_email_verified=True),
        issuer=director.issuer, department=director.department, role="academic_director",
        state="active", accepted_at=stamp, pathway="business",
    )
    decision(director, 4, "verified", stamp)
    decision(director, 3, "rejected", stamp)
    revoked = decision(director, 2, "revoked", stamp)
    decision(second, 1, "verified", stamp)
    posts = StaffAppointment.objects.filter(pk__in=[director.pk, second.pk])
    with django_assert_num_queries(1):
        assert list(current_leaders(posts).values_list("holder_id", flat=True)) == [second.holder_id]
    assert identity(director.holder) == revoked
    assert not verified(director.holder) and verified(second.holder)


def test_audit_history_preserves_all_tied_decisions_in_safety_order(director, settings):
    settings.CLASSROOM_LOCAL = False
    stamp = timezone.now()
    decision(director, 1, "verified", stamp)
    decision(director, 3, "rejected", stamp)
    decision(director, 2, "revoked", stamp)
    path = "/api/v1/staff/management/identities/"
    assert session(director.holder).get(path).status_code == 403
    response = session(director.issuer).get(path)
    assert response.status_code == 200
    assert [r["status"] for r in response.data["results"]] == ["revoked", "rejected", "verified"]
