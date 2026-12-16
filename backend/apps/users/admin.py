from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.admin import GroupAdmin
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.db import transaction
from common.audit import AuditService
from .models import User, OAuthAccount
from .staff_access import highest, protected_accounts


def _authority(user):
    return {field: getattr(user, field) for field in
            ("role", "is_active", "is_superuser", "is_staff", "is_verified", "is_email_verified")}


def _assignments(user):
    return {field: list(getattr(user, field).order_by("pk").values_list("pk", flat=True))
            for field in ("groups", "user_permissions")}


def _record(actor, obj, action, before, after):
    AuditService.required(actor=actor, target=obj, action=action, previous=before, result=after,
                          source="highest" if highest(actor) else "Django model permission")


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    @staticmethod
    def _protected_accounts():
        return protected_accounts()

    def has_change_permission(self,request,obj=None):
        if obj is not None and not highest(request.user) and self._protected_accounts().filter(pk=obj.pk).exists():
            return False
        return super().has_change_permission(request,obj)

    def get_readonly_fields(self,request,obj=None):
        fields=super().get_readonly_fields(request,obj)
        return fields if highest(request.user) else [*fields,"role","groups","user_permissions","is_staff","is_superuser","is_verified"]

    def has_delete_permission(self,request,obj=None):
        if obj is not None and (obj.is_superuser or (
                not highest(request.user) and self._protected_accounts().filter(pk=obj.pk).exists())):
            return False
        return super().has_delete_permission(request,obj)

    @transaction.atomic
    def delete_queryset(self,request,queryset):
        for obj in queryset.select_for_update().order_by("pk"):
            self.delete_model(request, obj)

    @transaction.atomic
    def delete_model(self, request, obj):
        target = User.objects.select_for_update().get(pk=obj.pk)
        if target.pk == request.user.pk or not self.has_delete_permission(request, target):
            raise PermissionDenied()
        _record(request.user, target, "admin.account_delete", _authority(target), "deleted")
        super().delete_model(request, target)

    @transaction.atomic
    def save_model(self,request,obj,form,change):
        before = None
        if change:
            roots=list(User.objects.select_for_update().filter(is_superuser=True,is_staff=True,is_active=True,is_verified=True).order_by("pk").values_list("pk",flat=True))
            if obj.pk in roots and not request.user.is_superuser:raise PermissionDenied()
            if roots==[obj.pk] and not (obj.is_superuser and obj.is_staff and obj.is_active and obj.is_verified):
                raise PermissionDenied("Keep an active administrator before changing this account.")
            old = User.objects.select_for_update().get(pk=obj.pk)
            before = _authority(old)
            if not self.has_change_permission(request, old):
                raise PermissionDenied()
            if old.pk == request.user.pk and before != _authority(obj):
                raise PermissionDenied()
            if not highest(request.user) and any(before[k] != v for k,v in _authority(obj).items() if k != "is_active"):
                raise PermissionDenied()
        elif not highest(request.user) and (obj.is_staff or obj.is_superuser or obj.role != "student"):
            raise PermissionDenied()
        super().save_model(request,obj,form,change)
        _record(request.user, obj, "admin.account_update" if change else "admin.account_create", before, _authority(obj))

    @transaction.atomic
    def save_related(self, request, form, formsets, change):
        target = User.objects.select_for_update().get(pk=form.instance.pk)
        previous = _assignments(target)
        super().save_related(request, form, formsets, change)
        current = _assignments(target)
        if previous != current:
            if not highest(request.user) or target.pk == request.user.pk:
                raise PermissionDenied()
            _record(request.user, target, "admin.permission_change", previous, current)

    list_display = ["email", "full_name", "role", "is_active", "is_verified", "created_at"]
    list_filter = ["role", "is_active", "is_verified", "created_at"]
    search_fields = ["email", "full_name"]
    ordering = ["-created_at"]
    readonly_fields = ["id", "created_at", "updated_at", "last_login"]

    fieldsets = (
        (None, {"fields": ("id", "email", "password")}),
        ("Personal info", {"fields": ("full_name", "avatar_url")}),
        ("Roles and status", {"fields": ("role", "is_active", "is_verified", "is_staff", "is_superuser")}),
        ("Permissions", {"fields": ("groups", "user_permissions")}),
        ("Timestamps", {"fields": ("last_login", "created_at", "updated_at")}),
    )

    add_fieldsets = (
        (None, {
            "classes": ("wide",),
            "fields": ("email", "full_name", "password1", "password2", "role"),
        }),
    )


@admin.register(OAuthAccount)
class OAuthAccountAdmin(admin.ModelAdmin):
    exclude = ("access_token", "extra_data")

    @transaction.atomic
    def save_model(self, request, obj, form, change):
        if not highest(request.user):
            raise PermissionDenied()
        previous = OAuthAccount.objects.select_for_update().get(pk=obj.pk) if change else None
        super().save_model(request, obj, form, change)
        _record(request.user, obj, "admin.link_update",
                str(previous.user_id) if previous else None, str(obj.user_id))

    @transaction.atomic
    def delete_model(self, request, obj):
        if not highest(request.user):
            raise PermissionDenied()
        link = OAuthAccount.objects.select_for_update().get(pk=obj.pk)
        _record(request.user, link, "admin.link_remove", str(link.user_id), "removed")
        super().delete_model(request, link)

    @transaction.atomic
    def delete_queryset(self, request, queryset):
        for obj in queryset.select_for_update().order_by("pk"):
            self.delete_model(request, obj)

    def has_add_permission(self, request):
        return highest(request.user) and super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        return highest(request.user) and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return highest(request.user) and super().has_delete_permission(request, obj)

    list_display = ["user", "provider", "provider_uid", "created_at"]
    search_fields = ["user__email", "provider_uid"]
    raw_id_fields = ["user"]


admin.site.unregister(Group)


@admin.register(Group)
class ControlledGroupAdmin(GroupAdmin):
    def has_add_permission(self, request):
        return highest(request.user) and super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        return highest(request.user) and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return highest(request.user) and super().has_delete_permission(request, obj)

    def save_model(self, request, obj, form, change):
        if not highest(request.user) or (change and request.user.groups.filter(pk=obj.pk).exists()):
            raise PermissionDenied()
        if change:
            Group.objects.select_for_update().get(pk=obj.pk)
        super().save_model(request, obj, form, change)

    def save_related(self, request, form, formsets, change):
        group = form.instance
        before = list(group.permissions.values_list("pk", flat=True))
        super().save_related(request, form, formsets, change)
        _record(request.user, group, "admin.group_change", before, list(group.permissions.values_list("pk", flat=True)))

    def delete_model(self, request, obj):
        if not highest(request.user) or request.user.groups.filter(pk=obj.pk).exists():
            raise PermissionDenied()
        _record(request.user, obj, "admin.group_delete", list(obj.permissions.values_list("pk", flat=True)), "deleted")
        super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        for group in queryset.select_for_update().order_by("pk"):
            self.delete_model(request, group)
