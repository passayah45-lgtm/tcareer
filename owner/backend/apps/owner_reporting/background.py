"""Bounded, one-shot registration delivery. No browser, provider secrets or task registration."""
import secrets
import time

from .delivery import DeliveryApproval
from .private_mail import NoticeClient
from . import github_storage, runtime


def read_approval():
    raw = github_storage._read("tcareer-owner.notices", 128, 2048,
                               location="/run/credentials/tcareer-owner-notice-worker.service")
    config = runtime.document(raw)
    runtime.check(set(config) == {"approval", "enabled"} and config["enabled"] is True)
    decision = DeliveryApproval(**config["approval"])
    decision.current()
    return decision


def options(approval, *, relay_uid=None):
    """For a dedicated non-web process, never overlay on an existing app."""
    if type(approval) is not DeliveryApproval:
        raise ValueError("Missing notice decision")
    approval.current()
    return dict(
        SECRET_KEY=secrets.token_hex(32), DEBUG=False, USE_TZ=True, ALLOWED_HOSTS=[],
        INSTALLED_APPS=["apps.owner_reporting"], MIDDLEWARE=[],
        DEFAULT_AUTO_FIELD="django.db.models.BigAutoField",
        DATABASES={"default": dict(ENGINE="django.db.backends.postgresql",
                                   NAME="tc_owner_reporting", USER="tc_owner_notice_worker",
                                   HOST="/run/postgresql", OPTIONS={"connect_timeout": 3}),
                   "registration_source": dict(ENGINE="django.db.backends.postgresql",
                                            NAME="tcareer", USER="tc_owner_event_reader",
                                            HOST="/run/postgresql", OPTIONS={"connect_timeout": 3})},
        EMAIL_BACKEND="django.core.mail.backends.dummy.EmailBackend", LOGGING_CONFIG=None,
        OWNER_REPORTING_ENABLED=False, CORE_PRIVILEGE_HOLD=False,
        OWNER_NOTICE_APPROVAL=approval, OWNER_REGISTRATION_DELIVERY=True,
        OWNER_REGISTRATION_HANDOFF=NoticeClient(approval, relay_uid),
    )


def run_batch(limit=20):
    from django.conf import settings
    from django.db import transaction
    from django.utils import timezone
    from . import service
    from .models import Registration
    from .proofs import ROLES, require

    require(type(limit) is int and 1 <= limit <= 20 and not transaction.get_connection().in_atomic_block)
    policy = service._event_policy()
    adapter = getattr(settings, "OWNER_REGISTRATION_HANDOFF", None)
    require(type(policy) is DeliveryApproval and type(adapter) is NoticeClient and adapter.approval == policy)
    # A concurrent worker can see the same candidate. Only the durable,
    # locked reservation may pass it to the relay. Stop on uncertain results.
    with transaction.atomic():
        seat = service._seat(policy)
        require(seat.activated)
        grants = [service._notice_grant(policy, consent) for role in ROLES
                  if (consent := service._consent(seat, role))]
        events = list(Registration.objects.filter(
            policy=policy.pin, reserved=False, consent__in=grants, notice_deadline__gt=timezone.now()
        ).order_by("notice_deadline", "event").values_list("event", flat=True)[:limit])
    accepted = 0
    for event in events:
        require(settings.OWNER_NOTICE_APPROVAL == policy and settings.OWNER_REGISTRATION_HANDOFF is adapter)
        if not service.dispatch_notice(event):
            raise RuntimeError("HOLD notice handoff uncertain. Reconcile before resuming.")
        accepted += 1
    return accepted


def serve():
    """Single supervised process. Fail closed on expiry, ambiguous handoff or lost authority."""
    import django
    from django.conf import settings
    from django.db import close_old_connections

    runtime.check(not settings.configured)
    approval = read_approval()
    settings.configure(**options(approval))
    django.setup()
    from .source import import_committed
    while True:
        close_old_connections()
        import_committed()
        run_batch()
        time.sleep(30)
