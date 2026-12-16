"""Sensitivity tests for safety contracts, with no server, source or policy mutation.

Corrupt only the test consumer's copy of a response or permission projection.
The clean replay is a separate savepoint, inside pytest's disposable transaction.
"""
from unittest.mock import patch

import pytest
from django.contrib import admin
from django.db import connection, transaction
from django.test import Client

from apps.assessments.models import QuizAttempt
from apps.assessments.tests import test_issued_quiz
from apps.courses.tests import test_phase2_role_integrity
from apps.users.tests import test_independent_review, test_model_admin_boundaries
import role_depth_check as depth

pytestmark = pytest.mark.django_db


def assert_sensitive(check, replacement, assertion):
    assert connection.settings_dict["NAME"].startswith("test_")
    assert connection.in_atomic_block
    with transaction.atomic():
        with replacement, pytest.raises(AssertionError) as failure:
            check()
        assert failure.traceback[-1].name == assertion
        transaction.set_rollback(True)
    check()


def test_staff_projection():
    check = test_model_admin_boundaries.test_staff_flag_alone_grants_no_registered_model_operations
    fault = patch.object(admin.site._registry[QuizAttempt], "get_model_perms", return_value={"change": True})
    assert_sensitive(check, fault, check.__name__)


@pytest.mark.parametrize("fault", ["ownership", "tenant", "workspace", "answer", "grade"])
def test_response_control(fault, client):
    if fault == "ownership":
        check = depth.test_tracks_and_portfolio
        assertion = "call"
    elif fault == "tenant":
        def check():
            depth.test_enterprise("Cohort", 121, 122, 120)
        assertion = "call"
    elif fault == "workspace":
        original = test_independent_review.test_catalogue_browsing_is_not_candidate_or_learning_access
        def check():
            original("course_reviewer")
        assertion = original.__name__
    elif fault == "answer":
        check = test_issued_quiz.test_issued_revision_drives_feedback_and_cannot_change
        assertion = check.__name__
    else:
        original = test_phase2_role_integrity.test_finalized_grade_viewable_but_not_editable_by_root
        def check():
            original(Client())
        assertion = original.__name__

    baseline = Client.request
    injected = []

    def altered(self, **request):
        response = baseline(self, **request)
        path = request["PATH_INFO"]
        if fault == "ownership" and "/portfolio/me/projects/" in path and response.status_code == 404:
            response.status_code = 200
        elif fault == "tenant" and "/enterprise/cohorts/" in path and response.status_code == 404:
            response.status_code = 200
        elif fault == "workspace" and path.endswith("/staff/workspaces/") and response.status_code == 200:
            response.data["workspaces"]["Unexpected"] = "/unrelated"
        elif fault == "answer" and path.endswith("/start/") and response.status_code == 200:
            response.data["questions"][0]["correct_index"] = 1
        elif fault == "grade" and path.endswith("/change/") and response.status_code == 403:
            response.status_code = 200
        else:
            return response
        injected.append(fault)
        return response

    assert_sensitive(check, patch.object(Client, "request", altered), assertion)
    assert injected == [fault]
