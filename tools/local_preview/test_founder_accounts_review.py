"""Synthetic PostgreSQL checks, separate from production application routes."""
from dataclasses import asdict
from secrets import token_urlsafe
from uuid import uuid4

import pytest
from django.db import connection

from apps.organizations.models import Organization
from apps.users.models import User
from apps.users.tests.factories import UserFactory
from founder_accounts_review import FounderAccounts, PURPOSES

pytestmark = pytest.mark.django_db


@pytest.fixture
def team(settings):
    assert connection.settings_dict["NAME"].startswith("test_")
    assert settings.EMAIL_BACKEND.endswith("locmem.EmailBackend")
    settings.CORE_PRIVILEGE_HOLD = True
    users = {
        role: UserFactory(role=role, username=f"lab-{n}", email=f"lab-{n}@example.invalid",
                          password=token_urlsafe(), is_email_verified=True,
                          is_superuser=role == "super_admin", is_staff=role == "super_admin")
        for n, role in enumerate(PURPOSES)
    }
    return FounderAccounts(uuid4(), users.values()), users


def test_all_pairs_have_one_controller_and_no_independent_authority(team):
    model, users = team
    reviews = [model.review(actor, "independent_review", subject=subject, assured=True)
               for actor in users.values() for subject in users.values()]
    assert len(reviews) == 25
    assert len({row.controller for row in reviews}) == 1
    assert len({row.actor for row in reviews}) == 5
    assert all(row.restriction == "same_controller" for row in reviews)
    assert len({(row.actor, row.subject) for row in reviews}) == 25
    assert all(set(asdict(row)) == {"actor", "controller", "purpose", "action", "subject", "restriction"}
               for row in reviews)
    outsider = UserFactory()
    assert model.review(users["super_admin"], "independent_review",
                        subject=outsider).restriction == "no_review_authority"
    with pytest.raises(ValueError):
        model.review(outsider, "aggregate_counts")


def test_restrictions_remain_additive(team):
    model, users = team
    for role, user in users.items():
        for operation in ("publish", "reset_other", "change_role", "read_user_records",
                          "issue_refund", "collect_payment", "export", "read_evidence"):
            assert model.review(user, operation, assured=True).restriction == "outside_scope"
        action = PURPOSES[role][1]
        if role in ("super_admin", "platform_admin"):
            assert model.review(user, action, assured=True).restriction == "privilege_hold"
            continue
        if role != "instructor":
            assert model.review(user, action, subject=user, assured=True).restriction == "sandbox_required"
        assert model.review(user, action, subject=user, sandbox=True).restriction == "fresh_assurance_required"
        assert model.review(user, action, subject=users["super_admin"], sandbox=True,
                            assured=True).restriction == "wrong_owner"
        assert model.review(user, action, subject=user, sandbox=True,
                            assured=True).restriction == "existing_permissions_still_required"


@pytest.mark.parametrize("attr,value", [("role", "super_admin"), ("is_active", False),
                                       ("is_email_verified", False)])
def test_stale_role_and_revocation(team, attr, value):
    model, users = team
    user = users["instructor"]
    User.objects.filter(pk=user.pk).update(**{attr: value})
    # Intentionally keep the caller's stale instance after an out-of-band change.
    assert model.review(user, "own_draft", subject=user, assured=True).restriction == "binding_invalid"


@pytest.mark.parametrize("attr", ["email", "username", "pk", "role"])
def test_conflicting_binding_rejected(team, attr):
    _, users = team
    source = getattr(users["student"], attr)
    setattr(users["recruiter"], attr, source.upper() if isinstance(source, str) else source)
    with pytest.raises(ValueError):
        FounderAccounts(uuid4(), users.values())


def test_customer_counts_and_registration_candidates(team):
    model, users = team
    customers = [UserFactory(role=role) for role in ("student", "instructor", "recruiter", "recruiter")]
    for owner, slug in [(users["recruiter"], "sandbox"), (customers[-1], "customer")]:
        Organization.objects.create(owner=owner, created_by=owner, name=slug, slug=slug,
                                    organization_type="company")
    assert User.objects.count() == 9
    assert model.business_counts(User.objects.all(), Organization.objects.all()) == {
        "learners": 1, "instructors": 1, "recruiters": 2, "organisations": 1
    }
    assert set(model.registration_candidates(User.objects.all())) == set(customers)
    assert User.objects.count() == 9 and Organization.objects.count() == 2
