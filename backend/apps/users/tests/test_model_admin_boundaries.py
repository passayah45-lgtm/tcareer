import pytest
from django.contrib import admin
from django.contrib.auth.models import Permission
from django.core.exceptions import PermissionDenied
from django.test import RequestFactory

from apps.users.models import User
from apps.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_staff_flag_alone_grants_no_registered_model_operations():
    request = RequestFactory().get("/admin/")
    request.user = UserFactory(is_staff=True, is_superuser=False)
    assert admin.site.has_permission(request)
    assert not request.user.get_all_permissions()
    unexpected = {model._meta.label: perms for model, cfg in admin.site._registry.items()
                  if any((perms := cfg.get_model_perms(request)).values())}
    assert unexpected == {}


def test_delegated_delete_cannot_remove_a_protected_account_in_a_mixed_selection():
    request = RequestFactory().get("/admin/")
    request.user = UserFactory(is_staff=True)
    request.user.user_permissions.add(Permission.objects.get(content_type__app_label="users", codename="delete_user"))
    ordinary, protected = UserFactory(), UserFactory(role="platform_admin")
    cfg = admin.site._registry[User]
    assert cfg.has_delete_permission(request, ordinary)
    assert not cfg.has_delete_permission(request, protected)
    selected = User.objects.filter(pk__in=[ordinary.pk, protected.pk])
    with pytest.raises(PermissionDenied):
        cfg.delete_queryset(request, selected)
    assert selected.count() == 2
