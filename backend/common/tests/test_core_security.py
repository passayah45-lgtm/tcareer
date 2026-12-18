from unittest.mock import MagicMock

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.test import override_settings
from django.urls import reverse

from apps.courses.tests.factories import EnrollmentFactory, LessonFactory
from apps.notifications.access import Inbox
from apps.notifications.models import Notification, NotificationType
from apps.users.tests.factories import UserFactory
from apps.users.tests.test_governance_reconciliation import session
from common.core_security import check_runtime_role


@pytest.mark.django_db
@override_settings(CORE_PRIVILEGE_HOLD=True)
def test_hold_keeps_personal_notifications_without_restoring_staff_access():
    owner = UserFactory(role="admin", is_staff=True, is_superuser=True)
    client = session(owner)
    personal = Notification.objects.create(recipient=owner, notification_type=NotificationType.WELCOME,
                                           title="Welcome", body="Account notice")
    hidden = Notification.objects.create(recipient=owner, notification_type=NotificationType.STAFF_APPOINTMENT_INVITATION,
                                         title="Restricted", body="Private invitation")
    other = Notification.objects.create(recipient=UserFactory(), notification_type=NotificationType.WELCOME,
                                        title="Other", body="Other account")
    for endpoint in ("preferences", "delivery-history"):
        assert client.get(reverse("notifications:" + endpoint)).status_code == 200
    result = client.get(reverse("notifications:list"))
    assert result.status_code == 200
    assert result.data["unread_count"] == 1
    assert [str(row["id"]) for row in result.data["notifications"]] == [str(personal.pk)]
    assert not client.get(reverse("notifications:list"), {"context": "staff"}).data["notifications"]
    for blocked in (hidden, other):
        assert not Inbox.for_session(owner).mail_allowed(blocked, "welcome")
        assert client.post(reverse("notifications:read", args=[blocked.pk])).status_code == 404
    assert client.post(reverse("notifications:read-all")).status_code == 200
    assert Notification.objects.filter(pk__in=[hidden.pk, other.pk], is_read=False).count() == 2
    assert client.get("/api/v1/staff/management/accounts/").status_code == 403


@pytest.mark.django_db
@override_settings(CORE_PRIVILEGE_HOLD=True, AUTH_COOKIE_DOMAIN=None, AUTH_COOKIE_SECURE=True)
def test_held_account_logout_requires_csrf_and_revokes_session(settings):
    from secrets import token_urlsafe

    from rest_framework.test import APIClient

    user = UserFactory(role="admin", is_staff=True, is_superuser=True, is_email_verified=True)
    password = token_urlsafe(32)
    user.set_password(password)
    user.save()
    client = APIClient()
    response = client.post(reverse("users:login"), {"email": user.email, "password": password},
                           format="json", secure=True)
    assert response.status_code == 200
    csrf = response.cookies[settings.AUTH_CSRF_COOKIE_NAME]
    assert not csrf["domain"] and csrf["secure"]
    client.credentials(HTTP_AUTHORIZATION="Bearer " + response.json()["data"]["access"])
    path = reverse("users:logout")
    assert client.post(path, {}, format="json", secure=True).status_code == 403
    assert client.post(path, {}, format="json", secure=True, HTTP_X_CSRFTOKEN=csrf.value).status_code == 204
    assert client.get(reverse("users:me"), secure=True).status_code == 401


@pytest.mark.django_db
@override_settings(CORE_PRIVILEGE_HOLD=True)
def test_hold_uses_current_grants_and_keeps_learning():
    user = UserFactory()
    enrollment = EnrollmentFactory(user=user)
    lesson = LessonFactory(course=enrollment.course, lesson_type="text", content="Ordinary lesson")
    client = session(user)
    path = reverse("courses:lesson-detail", args=[lesson.course_id, lesson.id])
    assert client.get(path).status_code == 200
    user.is_staff = user.is_superuser = True
    user.save(update_fields=["is_staff", "is_superuser"])
    # A pre-promotion token must not inherit elevated access, even outside the hold.
    assert client.get("/api/v1/staff/management/accounts/").status_code == 401
    assert client.get(path).status_code == 401
    with override_settings(CORE_PRIVILEGE_HOLD=False):
        assert client.get(reverse("account-workspaces")).status_code == 401
    client = session(user)
    assert client.get("/api/v1/staff/management/accounts/").status_code == 403
    assert client.get("/api/v1/platform/operations/", HTTP_X_PILOT_ASSURANCE="true").status_code == 403
    assert client.post("/api/v1/staff/management/appointments/", {}, format="json").status_code == 403
    assert client.get(path).status_code == 200
    response = client.get(reverse("account-workspaces"))
    assert response.status_code == 200
    assert response.data["navigation"]["links"] == {"Learning": "/dashboard"}
    assert response.data["navigation"]["administration"] == {}
    other = LessonFactory()
    assert client.get(reverse("courses:lesson-detail", args=[other.course_id, other.pk])).status_code in (403, 404)
    user.refresh_from_db()
    assert user.is_superuser and user.is_staff and user.role == "student"
    with override_settings(CORE_PRIVILEGE_HOLD=False):
        assert "Platform administration" in client.get(reverse("account-workspaces")).data["navigation"]["links"]


@pytest.mark.django_db
@override_settings(CORE_PRIVILEGE_HOLD=True)
def test_admin_role_cannot_read_answers_or_open_staff_api():
    user = UserFactory(role="admin", is_staff=True, is_superuser=True)
    lesson = LessonFactory()
    client = session(user)
    assert client.get(reverse("assessments:questions", args=[lesson.course_id])).status_code == 404
    assert client.get(reverse("api-health-ops")).status_code == 403
    assert client.post("/api/v1/auth/logout/", {}, format="json").status_code != 403


@pytest.mark.django_db
def test_admin_cookie_blocked_even_if_session_predates_hold(client, settings):
    user = UserFactory(is_staff=True, is_superuser=True)
    client.force_login(user)
    settings.MIDDLEWARE = [*settings.MIDDLEWARE, "common.core_security.AdminHold"]
    settings.CORE_PRIVILEGE_HOLD = True
    assert client.get("/admin/").status_code == 403
    assert client.post("/admin/login/", {}).status_code == 403
    assert client.get("/api/v1/health/live/").status_code == 200


@pytest.mark.parametrize("result", [(False,), None, (True,)])
def test_invalid_connection_cannot_be_reused(result):
    conn = MagicMock(vendor="postgresql")
    conn.cursor.return_value.__enter__.return_value.fetchone.return_value = result
    if result == (True,):
        check_runtime_role(None, conn)
        conn.close.assert_not_called()
    else:
        with pytest.raises(ImproperlyConfigured):
            check_runtime_role(None, conn)
        conn.close.assert_called_once()
