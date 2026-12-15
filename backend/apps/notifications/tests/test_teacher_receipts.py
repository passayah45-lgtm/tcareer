import pytest
from django.core import mail
from django.db import transaction
from django.utils import timezone
from rest_framework.test import APIClient

from apps.geo.models import Currency, Language
from apps.notifications.models import EmailDelivery, EmailDeliveryService, Notification, NotificationType
from apps.notifications.teacher_receipts import record_submission
from apps.profiles.models import LanguageTeachingOffer
from apps.users.tests.factories import UserFactory
from tasks.email import deliver_teacher_receipt, recover_teacher_receipts

pytestmark = pytest.mark.django_db(transaction=True)
ROUTE = "/api/v1/english/teaching-offer/"


@pytest.fixture
def review(setup):
    from apps.profiles.models import InstructorProfile
    teacher, owner, fields = setup
    saved = owner.put(ROUTE, fields, format="json")
    row = LanguageTeachingOffer.objects.get(pk=saved.data["id"])
    InstructorProfile.objects.filter(user=teacher).update(verification_status="verified")
    reviewer = APIClient()
    reviewer.force_authenticate(UserFactory(role="platform_admin"))
    mail.outbox.clear()
    return row, owner, reviewer, f"/api/v1/english/reviews/offers/{row.pk}/"


@pytest.mark.parametrize("decision,state", [("approve","approved"),("reject","rejected")])
def test_decision_rollback_privacy_idempotency_and_recovery(review, settings, decision, state):
    from apps.notifications.models import TEACHER_DECISIONS
    row, owner, reviewer, url = review
    data = {"revision":row.revision, "decision":decision}
    if decision == "reject":
        assert reviewer.post(url, data, format="json").status_code == 400
        assert reviewer.post(url, {**data, "reason":"private note"}, format="json").status_code == 400
        data["reason"] = "experience"
    assert owner.post(url, data, format="json").status_code == 403
    events = Notification.objects.filter(notification_type__in=TEACHER_DECISIONS)
    deliveries = EmailDelivery.objects.filter(template_key__in=TEACHER_DECISIONS)
    with pytest.raises(RuntimeError):
        with transaction.atomic():
            assert reviewer.post(url, data, format="json").status_code == 200
            assert events.count() == 1 and not deliveries.exists() and not mail.outbox
            raise RuntimeError("rollback")
    row.refresh_from_db()
    assert row.state == "draft" and not events.exists() and not mail.outbox
    settings.FRONTEND_URL = "http://untrusted.example.test"
    assert reviewer.post(url, data, format="json").status_code == 200
    row.refresh_from_db()
    assert row.state == state and events.count() == 1 and not deliveries.exists()
    settings.FRONTEND_URL = "https://preview.example.test"
    recover_teacher_receipts()
    recover_teacher_receipts()
    assert reviewer.post(url, data, format="json").status_code == 409
    assert reviewer.post(url, {**data,"revision":row.revision}, format="json").status_code == 409
    assert deliveries.get().status == "sent" and len(mail.outbox) == 1
    msg = mail.outbox[0]
    assert msg.to == [row.instructor.user.email] and "Hello Anne&Lee," in msg.body
    assert ('href="https://preview.example.test/instructor/language-teaching">Open Teacher Workspace</a>'
            in msg.alternatives[0][0])
    assert ("not public yet" if decision=="approve" else "English teaching background") in msg.body
    history_url = "/api/v1/notifications/delivery-history/"
    assert APIClient().get(history_url).status_code == 401
    assert reviewer.get(history_url).data["deliveries"] == []
    entry = owner.get(history_url).data["deliveries"][0]
    assert entry["message"]["action_url"] == "/instructor/language-teaching"
    assert all(key not in str(entry) for key in ("https://","request_id","english-decision","revision","reviewer","metadata","retry_count"))


@pytest.mark.parametrize("alternative", ["reject", "request_changes"])
def test_competing_decisions_have_one_winner(review, alternative):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from django.db import connections
    from apps.notifications.models import TEACHER_DECISIONS
    row, _, _, url = review
    gate = Barrier(2)
    def decide(action):
        try:
            client = APIClient()
            client.force_authenticate(UserFactory(role="platform_admin"))
            gate.wait(timeout=10)
            return client.post(url, {"revision":row.revision, "decision":action,
                                    **({"reason":"biography"} if action=="reject" else
                                       {"items":[{"area":"profile","instruction":"Clarify your lessons."}]} if action=="request_changes"
                                       else {})}, format="json").status_code
        finally:
            connections.close_all()
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(decide, ("approve",alternative))) == [200,409]
    assert Notification.objects.filter(notification_type__in=TEACHER_DECISIONS).count() == len(mail.outbox) == 1


@pytest.mark.parametrize("suppressed",[True,False])
def test_decision_transport_failure_or_suppression_keeps_approval(review, monkeypatch, suppressed):
    from apps.notifications.models import EmailSuppression, TEACHER_DECISIONS
    row, _, reviewer, url = review
    if suppressed:
        EmailSuppression.objects.create(email=row.instructor.user.email, category="applications")
    def unavailable(**kwargs):
        raise OSError("private provider response")
    with monkeypatch.context() as patch:
        patch.setattr("apps.notifications.models.send_mail", unavailable)
        assert reviewer.post(url, {"revision":row.revision,"decision":"approve"}, format="json").status_code == 200
    row.refresh_from_db()
    delivery = EmailDelivery.objects.get(template_key__in=TEACHER_DECISIONS)
    assert row.state == "approved" and not mail.outbox
    assert delivery.status == ("cancelled" if suppressed else "retrying")
    EmailDelivery.objects.filter(pk=delivery.pk).update(updated_at=timezone.now()-timezone.timedelta(hours=1))
    recover_teacher_receipts()
    delivery.refresh_from_db()
    assert delivery.status == ("cancelled" if suppressed else "sent")
    assert len(mail.outbox) == (0 if suppressed else 1)


@pytest.mark.parametrize("document_only", [True, False])
def test_document_update_without_public_evidence(review, setup, document_only):
    row, owner, reviewer, url = review
    items=[{"area":"documents","instruction":"Replace the unreadable diploma through private verification."}]
    if not document_only:
        items.append({"area":"experience","instruction":"Specify your teaching experience."})
    assert reviewer.post(url,{"decision":"request_changes","items":items,"revision":row.revision},format="json").status_code==200
    current=owner.get(ROUTE).data
    assert current["corrections"]["deadline"] is None and current["corrections"]["document_only"] is document_only
    payload={**setup[2],"edit_token":current["edit_token"]}
    assert owner.put(ROUTE,payload,format="json").data["application_status"]=="updates_requested"
    result=owner.put(ROUTE,{**payload,"resubmit_corrections":True},format="json")
    if document_only:
        assert result.status_code==200 and result.data["application_status"]=="received"
    else:
        assert result.status_code==409


def test_request_changes_lifecycle_and_private_history(review, setup, monkeypatch):
    from django.contrib.auth.models import Permission
    from apps.profiles.models import TeachingOfferCorrection
    row, owner, reviewer, url = review
    teacher, _, fields = setup
    old_token = owner.get(ROUTE).data["edit_token"]
    instruction, note = "Specify the name of your teaching diploma.", "Internal comparison pending."
    deadline = (timezone.localdate()+timezone.timedelta(days=10)).isoformat()
    data = {"revision":row.revision, "decision":"request_changes", "deadline":deadline,
            "items":[{"area":"qualifications","instruction":instruction}], "confidential_note":note}
    assert APIClient().post(url, data, format="json").status_code == 401
    assert owner.post(url, data, format="json").status_code == 403
    teacher.user_permissions.add(Permission.objects.get(content_type__app_label="profiles",codename="review_english_offer"))
    owner.force_authenticate(type(teacher).objects.get(pk=teacher.pk))
    assert owner.post(url, data, format="json").status_code == 403
    for invalid in ({"items":[]},{"items":data["items"]*2},{"deadline":"2000-01-01"}):
        assert reviewer.post(url, {**data,**invalid}, format="json").status_code == 400
    with pytest.raises(RuntimeError):
        with transaction.atomic():
            assert reviewer.post(url, data, format="json").status_code == 200
            assert TeachingOfferCorrection.objects.count()==1 and not mail.outbox
            raise RuntimeError("rollback")
    corrections = Notification.objects.filter(notification_type=NotificationType.TEACHER_APPLICATION_UPDATES)
    assert not corrections.exists() and not TeachingOfferCorrection.objects.exists()
    with monkeypatch.context() as patch:
        def fail(**kwargs):
            raise OSError("private transport marker")
        patch.setattr("apps.notifications.models.send_mail", fail)
        assert reviewer.post(url, data, format="json").status_code == 200
    assert reviewer.post(url, data, format="json").status_code == 409
    row.refresh_from_db()
    assert row.state=="updates" and corrections.count()==1 and not mail.outbox
    delivery = EmailDelivery.objects.get(notification=corrections.get())
    assert delivery.status=="retrying"
    EmailDelivery.objects.filter(pk=delivery.pk).update(updated_at=timezone.now()-timezone.timedelta(hours=1))
    recover_teacher_receipts()
    recover_teacher_receipts()
    assert len(mail.outbox)==1 and mail.outbox[0].to==[teacher.email]
    assert mail.outbox[0].subject=="Updates needed for your T-Career teaching application"
    for value in [delivery.body,delivery.body_html,str(owner.get("/api/v1/notifications/delivery-history/").data),
                  str(owner.get("/api/v1/notifications/").data)]:
        assert instruction not in value and note not in value
    current=owner.get(ROUTE)
    assert current.data["application_status"]=="updates_requested" and note.encode() not in current.content
    assert current.data["corrections"]["items"]==[{"area":"Qualifications","instruction":instruction}]
    assert str(current.data["corrections"]["deadline"])==deadline
    assert not ({"revision","reviewer","confidential_note"} & current.data.keys())
    other=APIClient()
    other.force_authenticate(UserFactory(role="instructor"))
    assert not other.get(ROUTE,{"id":row.pk}).data
    assert other.get("/api/v1/notifications/delivery-history/").data["deliveries"]==[]
    assert APIClient().get(f"/api/v1/english/teachers/{row.pk}/").status_code==404
    assert reviewer.post(url,{"decision":"approve","revision":row.revision},format="json").status_code==409
    assert owner.post(ROUTE+"publish/",{"edit_token":current.data["edit_token"]},format="json").status_code==409
    assert owner.put(ROUTE,{**fields,"edit_token":old_token},format="json").status_code==409
    updates={**fields,"edit_token":current.data["edit_token"],"resubmit_corrections":True}
    assert owner.put(ROUTE,updates,format="json").status_code==409
    revised=owner.put(ROUTE,{**updates,"qualifications":"English teaching diploma"},format="json")
    assert revised.status_code==200 and revised.data["application_status"]=="received" and "corrections" not in revised.data
    assert TeachingOfferCorrection.objects.get(offer=row).confidential_note==note
    row.refresh_from_db()
    assert row.state=="draft" and row.reviewer_id is None and row.opted_in
    assert reviewer.post(url,{"decision":"approve","revision":row.revision},format="json").status_code==200
    approved = owner.get(ROUTE).data
    assert approved["application_status"]=="ready_to_publish"
    assert APIClient().get(f"/api/v1/english/teachers/{row.pk}/").status_code==404
    assert owner.post(ROUTE+"publish/", {"edit_token": approved["edit_token"]}, format="json").status_code == 200
    row.refresh_from_db()
    assert row.state == "published"
    public = APIClient().get(f"/api/v1/english/teachers/{row.pk}/")
    assert public.status_code == 200 and public.data["qualifications"] == "English teaching diploma"
    assert note.encode() not in public.content and instruction.encode() not in public.content
    results = APIClient().get("/api/v1/english/teachers/", {"q": fields["display_name"]}).json()
    assert str(row.pk) in [teacher["id"] for teacher in results["data"]]


@pytest.fixture
def setup(settings):
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    settings.FRONTEND_URL = "https://example.test"
    settings.CELERY_TASK_ALWAYS_EAGER = True
    settings.CELERY_BROKER_URL = "memory://"
    Language.objects.get_or_create(code="en", defaults={"name_en":"English","is_content_language":True})
    Currency.objects.get_or_create(code="USD", defaults={"name":"Dollar"})
    teacher = UserFactory(role="instructor", full_name="Anne&Lee Morgan")
    client = APIClient()
    client.force_authenticate(teacher)
    fields = dict(display_name="A & B", biography="English lessons", qualifications="Diploma",
                  experience_years=3, levels=["B1"], specializations=["business"], trial_minutes=25,
                  price="20", currency="USD", timezone="UTC", opted_in=True)
    return teacher, client, fields


def test_receipt_only_after_commit_once_per_changed_submission(setup):
    teacher, client, fields = setup
    private = client.put(ROUTE, {**fields, "opted_in":False}, format="json").data
    deliveries = EmailDelivery.objects.filter(template_key=NotificationType.TEACHER_APPLICATION_RECEIVED)
    assert not deliveries.exists()
    with pytest.raises(RuntimeError):
        with transaction.atomic():
            r = client.put(ROUTE, {**fields, "edit_token":private["edit_token"]}, format="json")
            assert r.status_code == 200 and deliveries.count() == 1 and not mail.outbox
            raise RuntimeError("simulated rollback")
    assert not deliveries.exists() and not Notification.objects.filter(event_key__isnull=False).exists()
    assert not mail.outbox and client.get(ROUTE).data["application_status"] == "private"
    with transaction.atomic():
        response = client.put(ROUTE, {**fields, "edit_token":private["edit_token"]}, format="json")
        assert response.status_code == 200 and not mail.outbox
    assert deliveries.get().status == "sent" and len(mail.outbox) == 1
    msg = mail.outbox[0]
    assert msg.to == [teacher.email] and msg.subject == "T-Career received your English teaching application"
    assert msg.body == ("Hello Anne&Lee,\n\nWe have received your English teaching application. "
                        "Our team will review your information.\n\nYou can return to your T-Career Teacher Workspace "
                        "to review your application.\nhttps://example.test/instructor/language-teaching"
                        "\n\nThank you,\n\nThe T-Career Team")
    assert "Hello Anne&amp;Lee," in msg.alternatives[0][0] and not msg.attachments
    teacher.full_name = "Renamed Teacher"
    teacher.save(update_fields=["full_name"])
    history = client.get("/api/v1/notifications/delivery-history/")
    assert "no-store" in history["Cache-Control"]
    url = "https://example.test/instructor/language-teaching"
    assert history.data["deliveries"][0]["message"] == {
        "body": msg.body.replace("\n" + url, ""), "action_url": "/instructor/language-teaching"}
    row = LanguageTeachingOffer.objects.get(pk=response.data["id"])
    record_submission(row, teacher)
    deliver_teacher_receipt(str(deliveries.get().pk))
    assert client.put(ROUTE, {**fields, "edit_token":response.data["edit_token"]}, format="json").status_code == 200
    assert deliveries.count() == len(mail.outbox) == 1
    assert client.put(ROUTE, {**fields, "price":"21", "edit_token":response.data["edit_token"]}, format="json").status_code == 200
    assert deliveries.count() == len(mail.outbox) == 2


@pytest.mark.parametrize("base", ["http://localhost:3000", "http://example.test",
                                  "https://user@example.test", "mailto:info@example.test",
                                  "https://example.test/?next=external"])
def test_receipt_requires_trusted_production_origin(settings, base):
    from django.core.exceptions import ImproperlyConfigured
    from apps.notifications.teacher_receipts import workspace_email_url

    settings.DEBUG = False
    settings.DEPLOY_ENVIRONMENT = "production"
    settings.FRONTEND_URL = base
    with pytest.raises(ImproperlyConfigured):
        workspace_email_url()


def test_history_uses_snapshot_text_not_html_or_a_stored_redirect(setup):
    teacher, client, fields = setup
    assert client.put(ROUTE, fields, format="json").status_code == 200
    delivery = EmailDelivery.objects.get(recipient=teacher)
    old_url = "https://previous.example.test/instructor/language-teaching"
    delivery.body = f"Hello Alex,\n\nSign in to check your application: {old_url}\n\nT-Career Teaching Team"
    delivery.metadata["workspace_url"] = old_url
    delivery.body_html = '<a href="https://unrelated.example.test">Untrusted HTML</a>'
    delivery.save(update_fields=["body", "metadata", "body_html"])
    assert client.get("/api/v1/notifications/delivery-history/").data["deliveries"][0]["message"] == {
        "body": "Hello Alex,\n\nT-Career Teaching Team", "action_url": "/instructor/language-teaching"}


def test_dispatch_failure_recovery_transient_retry_and_privacy(setup, monkeypatch):
    teacher, client, fields = setup
    def offline(*args, **kwargs):
        raise OSError("private-provider-marker")
    monkeypatch.setattr(deliver_teacher_receipt, "apply_async", offline)
    submitted = client.put(ROUTE, fields, format="json")
    assert submitted.status_code == 200
    delivery = EmailDelivery.objects.get(recipient=teacher)
    assert delivery.metadata["request_id"] == submitted["X-Request-ID"]
    assert delivery.status == "pending" and not mail.outbox
    with monkeypatch.context() as patch:
        patch.setattr("apps.notifications.models.send_mail", offline)
        recover_teacher_receipts()
    delivery.refresh_from_db()
    assert delivery.status == "retrying" and delivery.retry_count == 1
    assert "private-provider-marker" not in delivery.last_error
    recover_teacher_receipts()
    assert not mail.outbox  # Do not compete with an active worker lease.
    EmailDelivery.objects.filter(pk=delivery.pk).update(updated_at=timezone.now()-timezone.timedelta(hours=1))
    recover_teacher_receipts()
    recover_teacher_receipts()
    delivery.refresh_from_db()
    assert delivery.status == "sent" and len(mail.outbox) == 1
    assert client.get(ROUTE).data["application_status"] == "received"
    Notification.objects.filter(pk=delivery.notification_id).update(payload={"internal_note":"private-marker"})
    EmailDelivery.objects.filter(pk=delivery.pk).update(last_error="private-marker")
    for endpoint in ("", "delivery-history/"):
        url = "/api/v1/notifications/"+endpoint
        result = client.get(url)
        assert result.status_code == 200
        for key in (b"private-marker", b"event_key", b"last_error", b"idempotency_key", b"retry_count"):
            assert key not in result.content
        outsider = APIClient()
        assert outsider.get(url).status_code == 401
        outsider.force_authenticate(UserFactory())
        if endpoint == "delivery-history/":
            assert outsider.get(url).data["deliveries"] == []
        assert b"Teaching application received" not in outsider.get(url).content
        assert str(delivery.pk).encode() not in outsider.get(url).content


def test_transient_failures_stop_at_retry_limit(setup, monkeypatch, settings):
    teacher, client, fields = setup
    settings.EMAIL_DELIVERY_MAX_RETRIES = 2
    attempts = []

    def unavailable(**kwargs):
        attempts.append(True)
        raise OSError("fixture-only")

    monkeypatch.setattr("apps.notifications.models.send_mail", unavailable)
    assert client.put(ROUTE, fields, format="json").status_code == 200
    row = EmailDelivery.objects.get(recipient=teacher)
    assert row.status == "retrying"
    EmailDelivery.objects.filter(pk=row.pk).update(updated_at=timezone.now()-timezone.timedelta(hours=1))
    recover_teacher_receipts()
    recover_teacher_receipts()
    EmailDeliveryService.retry_failed()
    row.refresh_from_db()
    assert (row.status, row.retry_count, len(attempts)) == ("failed", 2, 2)
    assert not mail.outbox


def test_address_changed_before_dispatch_does_not_mail_previous_address(setup, monkeypatch):
    teacher, client, fields = setup
    monkeypatch.setattr(deliver_teacher_receipt, "apply_async", lambda **kwargs: None)
    assert client.put(ROUTE, fields, format="json").status_code == 200
    teacher.email = "changed@example.test"
    teacher.save(update_fields=["email"])
    recover_teacher_receipts()
    assert EmailDelivery.objects.get(recipient=teacher).status == "cancelled"
    assert not mail.outbox


def test_local_capture_and_concurrent_duplicate_events(setup, monkeypatch, settings):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from django.db import connections

    teacher, client, fields = setup
    settings.TEACHER_RECEIPT_LOCAL_CAPTURE = True
    def no_broker(**kwargs):
        pytest.fail("The local capture path must not contact a broker")
    monkeypatch.setattr(deliver_teacher_receipt, "apply_async", no_broker)
    # An existing submitted revision with no historical receipt.
    saved = client.put(ROUTE, {**fields, "opted_in": False}, format="json")
    assert saved.status_code == 200
    LanguageTeachingOffer.objects.filter(pk=saved.data["id"]).update(opted_in=True)
    gate = Barrier(2)
    def record(_):
        try:
            row = LanguageTeachingOffer.objects.get(pk=saved.data["id"])
            gate.wait(timeout=10)
            record_submission(row, teacher)
        finally:
            connections.close_all()
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(record, range(2)))
    assert Notification.objects.filter(event_key__isnull=False, recipient=teacher).count() == 1
    assert EmailDelivery.objects.get(recipient=teacher).status == "sent"
    assert len(mail.outbox) == 1


def test_worker_processes_committed_receipt_from_local_broker(setup, settings):
    from time import monotonic, sleep
    from celery.contrib.testing.worker import start_worker
    from tasks.celery import app

    teacher, client, fields = setup
    settings.CELERY_TASK_ALWAYS_EAGER = False
    settings.CELERY_RESULT_BACKEND = "cache+memory://"
    assert app.conf.broker_url == "memory://"
    recovery_names = {item["task"] for item in app.conf.beat_schedule.values()}
    assert recover_teacher_receipts.name in recovery_names
    with start_worker(app, pool="solo", perform_ping_check=False):
        with transaction.atomic():
            assert client.put(ROUTE, fields, format="json").status_code == 200
            assert EmailDelivery.objects.get(recipient=teacher).status == "pending"
            assert not mail.outbox
        deadline = monotonic()+8
        while monotonic() < deadline and not EmailDelivery.objects.filter(recipient=teacher, status="sent").exists():
            sleep(.1)
    assert EmailDelivery.objects.get(recipient=teacher).status == "sent"
    assert len(mail.outbox) == 1
