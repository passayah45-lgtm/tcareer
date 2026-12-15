"""G5 correction: effective authority on projection, not just historical addressing."""
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.jobs.models import JobApplication
from apps.jobs.tests.test_revenue_pass2 import recruiting_org
from apps.users import governance as g
from apps.users.tests.factories import AdminFactory, UserFactory
from apps.users.tests.test_staff_governance import setup, BASE, activate, attest, invite
from apps.users.tests.test_g3_lifecycle import propose, decide, assignment, change
from apps.users.tests.test_governance_reconciliation import session
from apps.users.tests.test_g5_departments import person
from apps.notifications.models import (
    Notification, NotificationType as T, NotificationService as Service,
    NotificationPreference, EmailDelivery, EmailDeliveryService,
)

pytestmark = pytest.mark.django_db
URL = "/api/v1/notifications/"


def feed(client, context="all", page=1):
    response = client.get(URL, {"context": context, "page": page})
    assert response.status_code == 200 and "no-store" in response["Cache-Control"]
    return response.json()["data"]


def read(client, note):
    return client.post(reverse("notifications:read", args=[note.pk]), {}, format="json")


def test_pre_activation_recipient_then_consumed_and_separate_new_invitation(setup):
    root, _ = setup
    target = person(root)
    c = session(target)
    row = propose(root, target)
    assert not feed(c)["notifications"]
    decide(AdminFactory(), row["approval"])
    note = Notification.objects.get(recipient=target)
    assert not g.appointments(target).exists()
    assert feed(c, "department")["unread_count"] == 0
    assert feed(c, "staff")["notifications"][0]["action_url"] == "/staff/invitations"
    assert [item["id"] for item in c.get(BASE+"invitations/").json()["data"]] == [str(row["id"])]
    other = session(person(root))
    assert read(other, note).status_code == 404
    assert other.get(BASE+"invitations/").status_code == 403
    assert c.get(BASE+"management/workspace/").status_code == 403
    assert read(c, note).status_code == 200
    activate(target, row)
    assert read(c, note).status_code == 404
    assert feed(c)["notifications"][0]["unavailable"]
    invite(root, target, role="academic_reviewer")
    data = feed(c)
    assert data["unread_count"] == 1
    assert [n["action_url"] for n in data["notifications"]] == ["/staff/invitations", ""]
    assert Notification.objects.filter(recipient=target).count() == 2


@pytest.mark.parametrize("loss", ["time", "withdraw", "identity", "approver", "archive"])
def test_no_replay_of_ineligible_invitations(setup, loss):
    root, _ = setup
    target = person(root)
    row = propose(root, target)
    approver = AdminFactory()
    decide(approver, row["approval"])
    c = session(target)
    note = Notification.objects.get(recipient=target)
    assert feed(c)["unread_count"] == 1
    post = g.StaffAppointment.objects.get(pk=row["id"])
    if loss == "time":
        post.invite_until = timezone.now() - timedelta(minutes=1)
        post.save()
    elif loss == "withdraw":
        g.withdraw(root, post.pk, post.version, "revoked", "Local test withdrawal")
    elif loss == "identity":
        attest(root, target, "revoked")
    elif loss == "archive":
        post.department.archived = True
        post.department.save()
    else:
        approver.is_active = False
        approver.save()
    assert feed(c)["unread_count"] == 0
    assert feed(c)["notifications"][0]["action_url"] == ""
    assert read(c, note).status_code == 404
    assert c.get(BASE+"invitations/").status_code == 403
    assert c.post(BASE+f"invitations/{post.pk}/review/", {}, format="json").status_code == 403
    note.refresh_from_db()
    assert not note.is_read and note.action_url == "/staff/invitations"


def test_delegation_withdrawal_invalidates_issuer_in_existing_session(setup):
    root, _ = setup
    leader, holder = person(root), person(root)
    lead = assignment(root, leader, "academic_director", pathway="general")
    grant = change(root, lead, "delegate", roles=["academic_author"],
                   ends_at=(timezone.now()+timedelta(days=1)).isoformat())
    decide(AdminFactory(), str(grant.pk))
    invite(leader, holder, path="general")
    c = session(holder)
    assert feed(c)["unread_count"] == 1
    decide(root, str(grant.pk), "revoke")
    assert feed(c)["unread_count"] == 0
    assert c.get(BASE+"invitations/").status_code == 403


def application_notice(user, application, kind=T.APPLICATION_RECEIVED):
    return Service.notify(user, kind, "Private application", "Confidential marker",
        payload={"application_id": str(application.pk), "job_id": str(application.job_id)},
        event_key=f"test:{application.pk}:{user.pk}")


def test_tenant_revocation_and_candidate_ownership(recruiting_org):
    recruiter, org, job = recruiting_org
    learner = UserFactory()
    application = JobApplication.objects.create(candidate=learner, job=job, organization=org)
    other = UserFactory(is_staff=True)
    assert application_notice(other, application) is None
    assert application_notice(other, application, T.APPLICATION_STAGE_CHANGED) is None
    item = application_notice(recruiter, application)
    assert item and application_notice(recruiter, application).pk == item.pk
    c = session(recruiter)
    assert feed(c, "recruitment")["notifications"][0]["action_url"].endswith("?org="+str(org.pk))
    assert not feed(c, "career")["notifications"]
    assert read(session(learner), item).status_code == 404
    application_notice(learner, application, T.APPLICATION_STAGE_CHANGED)
    assert feed(session(learner), "career")["unread_count"] == 1
    org.memberships.filter(user=recruiter).update(status="removed")
    assert not feed(c)["notifications"]
    assert read(c, item).status_code == 404
    assert not application_notice(recruiter, application)
    assert Notification.objects.filter(pk=item.pk, is_read=False).exists()


def test_retry_and_history_lose_access_with_recruiter_membership(recruiting_org):
    recruiter, org, job = recruiting_org
    application = JobApplication.objects.create(candidate=UserFactory(), job=job, organization=org,
                                                 assigned_recruiter=recruiter)
    from apps.jobs.models import Interview
    interview = Interview.objects.create(application=application, organization=org,
        scheduled_start=timezone.now()+timedelta(days=1), interview_type="online")
    note = Service.notify(recruiter, T.INTERVIEW_SCHEDULED, "Interview", "Restricted",
                          "/recruiter/applications/"+str(application.pk),
                          {"application_id": str(application.pk), "interview_id": str(interview.pk)})
    mail = EmailDelivery.objects.get(notification=note)
    assert EmailDeliveryService.create_for_notification(note).pk == mail.pk
    c = session(recruiter)
    assert len(c.get(URL+"delivery-history/").json()["data"]["deliveries"]) == 1
    org.memberships.filter(user=recruiter).update(status="removed")
    mail.status = "failed"
    mail.save()
    with patch("apps.notifications.models.send_mail") as send:
        assert EmailDeliveryService.send_email_delivery(mail.pk).status == "cancelled"
        send.assert_not_called()
    assert not c.get(URL+"delivery-history/").json()["data"]["deliveries"]
    assert feed(c)["unread_count"] == 0


def test_multi_role_context_preferences_and_duplicate_protection(setup):
    root, teacher = setup
    attest(root, teacher)
    invite(root, teacher)
    c = session(teacher)
    for _ in range(2):
        Service.welcome(teacher)
    assert feed(c)["unread_by_context"] == {"account": 1, "staff": 1, "all": 2}
    assert c.post(URL+"read-all/?context=account", {}, format="json").status_code == 200
    assert feed(c, "staff")["unread_count"] == 1
    assert c.get(URL+"?context=arbitrary").status_code == 400
    assert c.get(URL+"?page=0").status_code == 400
    assert c.get(URL+"?context=platform").json()["data"]["notifications"] == []


def test_preferences_and_inactive_recipient(recruiting_org):
    _, org, job = recruiting_org
    learner = UserFactory()
    application = JobApplication.objects.create(candidate=learner, job=job, organization=org)
    NotificationPreference.objects.create(user=learner, category="applications", in_app_enabled=False,
                                          email_enabled=False)
    note = application_notice(learner, application, T.APPLICATION_STAGE_CHANGED)
    assert not feed(session(learner))["notifications"]
    assert EmailDelivery.objects.get(notification=note).status == "cancelled"
    learner.is_active = False
    assert Service.welcome(learner) is None


def test_pagination_unknown_types_and_untrusted_urls(api_client):
    assert api_client.get(URL).status_code == 401
    user = UserFactory()
    c = session(user)
    for i in range(22):
        Notification.objects.create(recipient=user, notification_type=T.WELCOME, title=str(i),
                                    action_url="https://invalid.example.test/")
    Notification.objects.create(recipient=user, notification_type="unknown", title="Hidden")
    first, second = feed(c), feed(c, page=2)
    assert first["has_next"] and not second["has_next"]
    assert first["unread_count"] == second["unread_count"] == 22
    rows = first["notifications"] + second["notifications"]
    assert len({r["id"] for r in rows}) == 22
    assert all(r["action_url"] == "/tracks" for r in rows)


def test_assignment_and_organization_must_both_be_current():
    from apps.courses.models import AcademicReviewerProfile, ReviewAssignment
    from apps.courses.tests.factories import FreeCourseFactory
    from apps.organizations.models import Organization, OrganizationMembership
    reviewer = UserFactory(role="internal")
    c = session(reviewer)
    home, other = [Organization.objects.create(name=name, organization_type="university")
                   for name in ("Home", "Other")]
    membership = OrganizationMembership.objects.create(user=reviewer, organization=home, role="mentor")
    OrganizationMembership.objects.create(user=reviewer, organization=other, role="mentor")
    AcademicReviewerProfile.objects.create(user=reviewer, organization=home,
        reviewer_role="organization_academic_reviewer", subject_tags=["English"])
    course = FreeCourseFactory()
    review = ReviewAssignment.objects.create(course=course, target_type="course", target_id=course.pk,
        assigned_reviewer=reviewer, organization=home, subject="English")
    note = Service.notify(reviewer, T.ACADEMIC_REVIEW_ASSIGNED, "Assigned", "Reviewer only",
                          payload={"assignment_id": str(review.pk)})
    assert feed(c, "learning")["notifications"][0]["action_url"] == "/reviewer/queue"
    for key, value in [("organization", other), ("subject", "History"),
                       ("assigned_reviewer", UserFactory()), ("completed_at", timezone.now())]:
        ReviewAssignment.objects.filter(pk=review.pk).update(**{key: value})
        assert not feed(c)["notifications"]
        assert read(c, note).status_code == 404
        ReviewAssignment.objects.filter(pk=review.pk).update(**{key: getattr(review, key)})
    assert feed(c)["unread_count"] == 1
    membership.status = "removed"
    membership.save()
    assert not feed(c)["notifications"]
    assert read(c, note).status_code == 404


def test_instructor_course_ownership_cannot_follow_transferred_course():
    from apps.courses.tests.factories import FreeCourseFactory
    author = UserFactory(role="instructor")
    course = FreeCourseFactory(instructor=author)
    c = session(author)
    note = Service.notify(author, T.ACADEMIC_CHANGES_REQUESTED, "Changes", "Private review details",
                          payload={"course_id": str(course.pk)})
    assert feed(c, "learning")["unread_count"] == 1
    course.instructor = UserFactory(role="instructor")
    course.save()
    assert read(c, note).status_code == 404
    assert b"Private review details" not in c.get(URL).content


def test_organization_removal_not_restored_by_other_tenant(recruiting_org):
    from apps.organizations.models import Organization, OrganizationMembership
    recruiter, home, job = recruiting_org
    c = session(recruiter)
    app = JobApplication.objects.create(candidate=UserFactory(), organization=home, job=job)
    event = application_notice(recruiter, app)
    other = Organization.objects.create(name="Other", organization_type="company")
    OrganizationMembership.objects.create(user=recruiter, organization=other, role="recruiter")
    home.memberships.filter(user=recruiter).update(status="removed")
    assert read(c, event).status_code == 404
    assert feed(c, "recruitment")["unread_count"] == 0


def test_certificate_preference_suppression_and_revoked_link():
    from apps.certificates.models import Certificate
    from apps.courses.tests.factories import EnrollmentFactory
    from apps.notifications.models import EmailSuppression
    from tasks.email import send_certificate_email
    enrollment = EnrollmentFactory(status="completed")
    user = enrollment.user
    cert = Certificate.objects.create(enrollment=enrollment, course=enrollment.course,
                                      user=user, cert_number="QA-DEMO-NOTIFY")
    note = Service.certificate_issued(user, cert)
    c = session(user)
    assert feed(c)["unread_count"] == 1
    with patch("tasks.email.send_html_email") as sender:
        pref = NotificationPreference.objects.create(user=user, category="certificates", email_enabled=False)
        send_certificate_email.run(str(cert.pk))
        sender.assert_not_called()
        pref.email_enabled = True
        pref.save()
        send_certificate_email.run(str(cert.pk))
        sender.assert_called_once()
        EmailSuppression.objects.create(user=user, email=user.email, category="certificates", is_active=True)
        send_certificate_email.run(str(cert.pk))
        sender.assert_called_once()
        cert.is_revoked = True
        cert.save()
        assert read(c, note).status_code == 404
        assert not feed(c)["notifications"]


@pytest.mark.django_db(transaction=True)
def test_concurrent_event_replay_reserves_one_record_and_one_delivery(recruiting_org):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from django.db import connections
    _, home, job = recruiting_org
    user = UserFactory()
    app = JobApplication.objects.create(candidate=user, organization=home, job=job)
    gate = Barrier(2)

    def notify(_):
        try:
            gate.wait(timeout=15)
            return application_notice(user, app, T.APPLICATION_STAGE_CHANGED).pk
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert len(set(pool.map(notify, range(2)))) == 1
    assert Notification.objects.filter(recipient=user).count() == 1
    assert EmailDelivery.objects.filter(recipient=user).count() == 1
