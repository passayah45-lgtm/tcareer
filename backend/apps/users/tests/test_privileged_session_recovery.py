"""No recovery grants: exercise the effects of credential replacement on disposable accounts."""
import secrets

import pytest
from django.db import transaction
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from apps.users.session_security import (
    SessionAuthentication, SessionRefreshSerializer, SessionRefreshToken,
)
from apps.users.tests.factories import UserFactory
from common.permission_service import PermissionService

pytestmark = pytest.mark.django_db


def access_user(raw):
    auth = SessionAuthentication()
    return auth.get_user(auth.get_validated_token(raw))


def replace_password(user):
    user.set_password(secrets.token_urlsafe(32))
    user.save(update_fields=["password"])


@pytest.mark.parametrize("attributes", [
    {"role": "super_admin"}, {"role": "platform_admin"}, {"role": "admin"},
    {"role": "student", "is_superuser": True},
])
def test_all_privileged_sessions_end_on_replacement(settings, attributes):
    settings.CORE_PRIVILEGE_HOLD = True
    user = UserFactory(**attributes)
    one, two = [SessionRefreshToken.for_user(user) for _ in range(2)]
    assert one["pcb"] != two["pcb"] and user.password not in str(one.payload)
    original = str(one.access_token)
    rotated = SessionRefreshSerializer().validate({"refresh": str(one)})
    assert access_user(rotated["access"]).pk == user.pk
    replace_password(user)
    for raw in (original, rotated["access"], str(two.access_token)):
        with pytest.raises(InvalidToken):
            access_user(raw)
    for raw in (str(two), rotated["refresh"]):
        with pytest.raises(InvalidToken):
            SessionRefreshSerializer().validate({"refresh": raw})
    current = SessionRefreshToken.for_user(user)
    restored = access_user(str(current.access_token))
    assert restored.pk == user.pk and not PermissionService.is_platform_admin(restored)
    assert restored.role == user.role and restored.is_superuser == user.is_superuser


def test_aborted_change_preserves_valid_session_and_unrelated_user():
    user = UserFactory(role="super_admin")
    active = SessionRefreshToken.for_user(user)
    other = UserFactory(role="super_admin")
    unrelated = SessionRefreshToken.for_user(other)
    with pytest.raises(RuntimeError):
        with transaction.atomic():
            replace_password(user)
            raise RuntimeError("interrupted")
    assert access_user(str(active.access_token)).pk == user.pk
    assert SessionRefreshToken(str(active))["sid"] == active["sid"]
    user.refresh_from_db()
    replace_password(user)
    assert access_user(str(unrelated.access_token)).pk == other.pk


def test_unbound_session_never_inherits_admin_authority():
    user = UserFactory(role="student")
    refresh = str(RefreshToken.for_user(user))
    access = str(AccessToken.for_user(user))
    assert access_user(access).pk == user.pk
    assert SessionRefreshToken(refresh)["sid"]
    user.role = "super_admin"
    user.save(update_fields=["role"])
    with pytest.raises(InvalidToken):
        access_user(access)
    with pytest.raises(InvalidToken):
        SessionRefreshToken(refresh)


def test_credential_proof_cannot_move_between_session_families():
    user = UserFactory(role="super_admin")
    first, second = [SessionRefreshToken.for_user(user) for _ in range(2)]
    second["pcb"] = first["pcb"]
    with pytest.raises(InvalidToken):
        SessionRefreshToken(str(second))
    with pytest.raises(InvalidToken):
        access_user(str(second.access_token))
