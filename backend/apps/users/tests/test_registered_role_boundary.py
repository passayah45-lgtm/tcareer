"""Registration and admission contracts; these do not call business handlers."""
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from django.contrib.auth.models import AnonymousUser
from django.urls import URLResolver, get_resolver
from rest_framework.exceptions import NotAuthenticated, PermissionDenied
from rest_framework.permissions import AllowAny, SAFE_METHODS
from rest_framework_simplejwt.authentication import JWTAuthentication

from apps.users.internal_access import internal_session
from apps.users.session_security import SessionAuthentication
from apps.users.tests.factories import UserFactory
from common.permission_service import PermissionService


@pytest.mark.django_db
def test_invitation_collection_and_action_have_distinct_verbs(api_client):
    api_client.force_authenticate(UserFactory())
    path = "/api/v1/staff/invitations/"
    assert api_client.get(path).status_code == 200
    assert api_client.post(path, {}, format="json").status_code == 405
    assert api_client.get(path + f"{uuid4()}/accept/").status_code == 405


@pytest.mark.django_db
def test_interview_alias_checks_session_before_input_and_missing_cancellation_is_private(api_client):
    from apps.ai_platform.models import AIInterviewSession

    owner = UserFactory()
    session = AIInterviewSession.objects.create(user=owner)
    url = f"/api/v1/ai/interview/sessions/{session.pk}/evaluate-answer/"
    api_client.force_authenticate(UserFactory())
    assert api_client.post(url, {}, format="json").status_code == 403
    api_client.force_authenticate(owner)
    assert api_client.post(url, {}, format="json").status_code == 400
    assert api_client.post(f"/api/v1/ai/requests/{uuid4()}/cancel/").status_code == 404


@pytest.mark.parametrize("role", ["internal", "mentor", "instructor"])
def test_reviewer_scope_does_not_depend_on_primary_role(role, monkeypatch):
    from apps.courses.models import AcademicReviewerProfile
    from apps.courses.services import AcademicReviewAssignmentService

    user = UserFactory.build(role=role)
    profile = AcademicReviewerProfile(user=user, organization_id=uuid4(), is_active=True,
                                      reviewer_role="organization_academic_reviewer", subject_tags=["English"])
    membership = Mock()
    monkeypatch.setattr(type(user.organization_memberships), "filter", membership)
    membership.return_value.exists.return_value = False
    assert not PermissionService.is_academic_reviewer(user)
    assert not AcademicReviewAssignmentService.queue_for(user).exists()
    membership.return_value.exists.return_value = True
    assert PermissionService.is_academic_reviewer(user)
    membership.assert_called_with(organization_id=profile.organization_id, status="active")
    _, params = AcademicReviewAssignmentService.queue_for(user).query.sql_with_params()
    assert user.pk in params and profile.organization_id in params and "English" in params
    membership.return_value.exists.return_value = False
    assert not PermissionService.is_academic_reviewer(user)
    assert not AcademicReviewAssignmentService.queue_for(user).exists()
    profile.organization_id = None
    assert not PermissionService.is_academic_reviewer(user)


def api_views(patterns, prefix="", ns=""):
    for p in patterns:
        path = prefix + str(p.pattern)
        if isinstance(p, URLResolver):
            yield from api_views(p.url_patterns, path, ns + (p.namespace + ":" if p.namespace else ""))
        elif path.startswith("api/v1/") and hasattr(p.callback, "cls"):
            cb = p.callback
            yield ns + (p.name or ""), cb.cls(**cb.initkwargs)


def test_protected_api_entry_guards_without_business_grants(monkeypatch):
    # Isolate post-JWT admission from signature validation and object lookup.
    principal = (SimpleNamespace(role="internal", is_authenticated=True, is_active=True), object())
    monkeypatch.setattr(JWTAuthentication, "authenticate", lambda self, request: principal)
    checked = 0
    for name, view in api_views(get_resolver("config.urls").url_patterns):
        if not view.permission_classes or AllowAny in view.permission_classes:
            continue
        assert list(view.authentication_classes) == [SessionAuthentication], name
        for method in view.http_method_names:
            if method in ("head", "options") or not callable(getattr(view, method, None)):
                continue
            request = SimpleNamespace(resolver_match=SimpleNamespace(view_name=name),
                                      method=method.upper(), parser_context={"view": view},
                                      user=AnonymousUser(), authenticators=view.get_authenticators(),
                                      successful_authenticator=None)
            with pytest.raises((NotAuthenticated, PermissionDenied)):
                view.check_permissions(request)
            _check_internal_admission(name, view, request, principal)
            checked += 1
    assert checked >= 470


@pytest.mark.django_db
def test_unappointed_internal_identity_on_registered_api_views():
    # Use the product URLConf, not the optional lesson-clock routes in classroom tests.
    routes = list(api_views(get_resolver("config.urls").url_patterns))
    assert {"users:me", "payments:subscription-status", "community:create-thread",
            "account-workspaces", "courses:reviewer-dashboard"} <= {name for name, _ in routes}
    principal = (UserFactory(role="internal"), object())
    for name, view in routes:
        if name in {"users:login", "users:token-refresh"}:
            # These exchange credentials, rather than accepting a business-session bearer.
            assert not view.permission_classes and not view.authentication_classes, name
            assert callable(view.post) and not callable(getattr(view, "get", None)), name
            continue
        public = AllowAny in view.permission_classes
        if not public:
            assert list(view.authentication_classes) == [SessionAuthentication], name
        for method in view.http_method_names:
            if method in ("head", "options") or not callable(getattr(view, method, None)):
                continue
            request = SimpleNamespace(resolver_match=SimpleNamespace(view_name=name),
                                      method=method.upper(), parser_context={"view": view})
            _check_internal_admission(name, view, request, principal, direct=True)


def _check_internal_admission(name, view, request, principal, *, direct=False):
    def admit():
        return internal_session(request, principal) if direct else view.get_authenticators()[0].authenticate(request)

    personal = {
        "users:me", "users:update-profile", "users:logout", "users:token-refresh", "users:change-password",
        "users:privacy-settings", "account-workspaces", "notifications:list", "notifications:preferences",
        "notifications:delivery-history", "notifications:read-all", "notifications:read",
        "notifications:unsubscribe", "notifications:resubscribe",
    }
    if name in personal:
        assert admit() == principal, (name, request.method)
    elif AllowAny in view.permission_classes and request.method in SAFE_METHODS:
        assert admit() is None, (name, request.method)
    else:
        with pytest.raises(PermissionDenied):
            admit()
