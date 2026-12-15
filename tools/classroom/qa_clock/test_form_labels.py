"""Opt-in role checks against the built loopback frontend and a disposable Django test DB."""
import json
import os
from pathlib import Path
import secrets
import subprocess

import pytest
from django.db import connection
from apps.organizations.models import (
    Organization, OrganizationMembership, OrganizationRecruiterEntitlement, OrganizationRole, OrganizationType,
)
from apps.users.tests.factories import UserFactory


@pytest.mark.django_db(transaction=True)
def test_authorized_form_labels(django_db_setup, request):
    server = request.getfixturevalue("live_server")
    assert connection.vendor == "postgresql" and connection.settings_dict["NAME"].startswith("test_")
    org = Organization.objects.create(name="Form QA", organization_type=OrganizationType.ENTERPRISE, status="active")
    OrganizationRecruiterEntitlement.objects.create(organization=org, max_recruiter_seats=1,
        can_post_jobs=True, can_search_candidates=True, can_view_candidate_profiles=True)
    credentials = {}
    for role in ("company_admin", "recruiter", "platform_admin"):
        secret = secrets.token_urlsafe(28)
        user = UserFactory(role=role, password=secret, is_staff=role == "platform_admin")
        if role != "platform_admin":
            OrganizationMembership.objects.create(organization=org, user=user,
                role=OrganizationRole.COMPANY_ADMIN if role == "company_admin" else OrganizationRole.RECRUITER)
        credentials[role] = [user.email, secret]
    subprocess.run(["node", "tests/restricted-form-labels.mjs"], check=True, timeout=150,
        cwd=Path(__file__).resolve().parents[3] / "frontend",
        env={**os.environ, "FORM_TEST_API":server.url, "FORM_TEST_ACCOUNTS":json.dumps(credentials), "FORM_TEST_ORG":str(org.pk)})
