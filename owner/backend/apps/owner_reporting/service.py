"""Internal owner commands. No staff role, Django login, email reset or public provisioning."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone as dt_timezone
import secrets
from time import monotonic
from zoneinfo import ZoneInfo

from cryptography.exceptions import InvalidSignature
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from .models import Decision, Registration, Seat
from .delivery import DeliveryApproval
from .proofs import (AUDIENCE, ROLES, active_policy, authorization_url, fingerprint,
                     passkey_options, require, server, verify_confirmation, verify_github)

IST = ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True, repr=False)
class Ceremony:
    """Short-lived, private server state. Never serialize to the browser or logs."""
    operation: str
    binding: str
    policy: str
    revision: int
    started: int
    nonce: str
    verifier: str

    @property
    def transcript(self):
        # The deployment operator can reconstruct the transaction without OAuth secrets.
        return dict(operation=self.operation, binding=self.binding, policy=self.policy,
                    revision=self.revision, started=self.started, nonce_hash=fingerprint(self.nonce),
                    verifier_hash=fingerprint(self.verifier))

    @property
    def challenge(self):
        return fingerprint(AUDIENCE, self.transcript)


def _seat(policy):
    seats = Seat.objects.select_for_update()
    if type(policy) is DeliveryApproval:
        # A notice worker can lock the seat, but must not read browser admission state.
        seats = seats.only("id", "policy", "activated", "suspended", "mailbox_until", "choices")
    seat = seats.filter(pk=1).first()
    require(seat and not seat.suspended and seat.policy == policy.pin)
    return seat


def _session(seat, handle):
    require(seat.activated and seat.expires and timezone.now() < seat.expires
            and isinstance(handle, str) and len(handle) == 64
            and secrets.compare_digest(seat.session, fingerprint(handle)))


def _allowed(seat, operation, handle):
    if operation == "enroll":
        require(not seat.activated and not handle)
    elif operation == "login":
        require(seat.activated and not handle)
    else:
        _session(seat, handle)
        if operation != "mailbox":
            require(operation in {f"{mode}:{role}" for role in ROLES for mode in ("on", "off")}
                    and seat.mailbox_until and timezone.now() < seat.mailbox_until)


@transaction.atomic
def begin(operation, browser_secret, *, handle=None):
    """Call only after server-side admission, CSRF and rate checks."""
    policy = active_policy()
    require(isinstance(browser_secret, str) and len(browser_secret) == 64)
    seat = _seat(policy)
    _allowed(seat, operation, handle)
    request = Ceremony(operation, fingerprint(browser_secret, handle), policy.pin, seat.revision,
                       int(timezone.now().timestamp()), secrets.token_hex(32), secrets.token_urlsafe(48))
    seat.pending = request.challenge
    seat.save(update_fields=["pending"])
    options, _ = passkey_options(policy, request.challenge)
    redirect = authorization_url(policy, request.nonce, request.verifier) if operation == "enroll" else None
    return request, options, redirect


def _current(seat, request):
    age = int(timezone.now().timestamp()) - request.started
    require(0 <= age < 120 and request.revision == seat.revision and request.policy == seat.policy)


def verify_passkeys(policy, request, responses):
    op = request.operation
    require(type(responses) is list and len(responses) == (2 if op == "enroll" else 1))
    _, auth = passkey_options(policy, request.challenge)
    try:
        keys = {server().authenticate_complete(auth, policy.devices, reply).credential_id
                for reply in responses}
        require(len(keys) == len(responses))
    except (InvalidSignature, TypeError, KeyError, ValueError, AttributeError, IndexError, OverflowError):
        raise PermissionDenied("Owner verification failed.") from None


def verify_local(policy, request, responses, signature):
    """Verify before leaving for GitHub, then again at final consumption."""
    verify_passkeys(policy, request, responses)
    op = request.operation
    try:
        if op == "enroll":
            verify_confirmation(policy.deployment_key, "deployment", request.challenge, signature)
        elif op == "mailbox":
            verify_confirmation(policy.receipt_key, "registration-only", request.challenge, signature)
    except (InvalidSignature, TypeError, KeyError, ValueError, AttributeError, IndexError, OverflowError):
        raise PermissionDenied("Owner verification failed.") from None


def complete(request, browser_secret, responses, *, handle=None, signature=None, state=None, code=None):
    """Must run outside ATOMIC_REQUESTS. Spend before checking remote evidence."""
    policy = active_policy()
    require(isinstance(request, Ceremony) and request.binding == fingerprint(browser_secret, handle))
    with transaction.atomic(durable=True):
        seat = _seat(policy)
        _current(seat, request)
        require(secrets.compare_digest(seat.pending, request.challenge))
        seat.pending = fingerprint("spent", request.challenge)
        seat.save(update_fields=["pending"])

    op = request.operation
    require(type(responses) is list and len(responses) == (2 if op == "enroll" else 1))
    verify_local(policy, request, responses, signature)
    if op == "enroll":
        verify_github(policy, request.nonce, request.verifier, state, code)

    with transaction.atomic(durable=True):
        seat = _seat(active_policy())
        _current(seat, request)
        require(seat.pending == fingerprint("spent", request.challenge))
        seat.pending = ""
        _allowed(seat, op, handle)
        now = timezone.now()
        new_session = None
        if op == "enroll":
            require(seat.revision == 0 and not seat.choices and not seat.session and not seat.mailbox_until)
            seat.activated = now
        elif op == "login":
            new_session = secrets.token_hex(32)
            seat.session = fingerprint(new_session)
            seat.expires = now + timedelta(minutes=30)
        elif op == "mailbox":
            seat.mailbox_until = now + timedelta(days=7)
            seat.choices = {}
        else:
            mode, role = op.split(":")
            if mode == "on":
                seat.choices[role] = {"since": now.isoformat(), "grant": request.challenge}
            else:
                seat.choices.pop(role, None)
        seat.revision += 1
        Decision.objects.create(policy=seat.policy, revision=seat.revision,
                                operation=op, transaction=request.challenge)
        seat.save()
        return new_session


@transaction.atomic
def dashboard(handle):
    seat = _seat(active_policy())
    _session(seat, handle)
    today = timezone.localdate(timezone=IST)
    first = max(today - timedelta(days=59), seat.activated.astimezone(IST).date())
    rows = (Registration.objects.filter(policy=seat.policy, day__range=(first, today))
            .values("day").annotate(total=Count("pk"), **{
                role: Count("pk", filter=Q(role=role)) for role in ROLES}).order_by("day"))
    # Keep quiet days on the time axis, without inventing history before activation.
    counts = {r["day"]: r for r in rows}
    days = []
    for offset in range((today - first).days + 1):
        day = first + timedelta(days=offset)
        row = counts.get(day, {})
        days.append(dict(date=day.isoformat(), total=row.get("total", 0),
                         **{role: row.get(role, 0) for role in ROLES}))
    verified = bool(seat.mailbox_until and timezone.now() < seat.mailbox_until)
    return dict(days=days, version=seat.revision, verified=verified,
                enabled={role: verified and role in seat.choices for role in ROLES})


@transaction.atomic
def logout(handle):
    seat = _seat(active_policy())
    _session(seat, handle)
    seat.session = seat.pending = ""
    seat.expires = None
    seat.revision += 1
    Decision.objects.create(policy=seat.policy, revision=seat.revision, operation="logout",
                            transaction=secrets.token_hex(32))
    seat.save()


def _consent(seat, role):
    if seat.mailbox_until and timezone.now() < seat.mailbox_until:
        return seat.choices.get(role)
    return None


def _event_policy():
    approval = getattr(settings, "OWNER_NOTICE_APPROVAL", None)
    if approval is None:
        return active_policy()
    require(type(approval) is DeliveryApproval
            and getattr(settings, "CORE_PRIVILEGE_HOLD", True) is False
            and getattr(settings, "OWNER_REPORTING_ENABLED", True) is False
            and getattr(settings, "OWNER_REGISTRATION_DELIVERY", False) is True)
    try:
        approval.current()
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        raise PermissionDenied("Delivery unavailable.") from None
    return approval


def _notice_grant(policy, consent):
    if isinstance(policy, DeliveryApproval):
        return fingerprint(AUDIENCE, "background", policy.binding, consent["grant"])
    return consent["grant"]


@transaction.atomic
def record_registration(event_digest, occurred, role, *, controlled):
    """Trusted internal source only. Use a stable keyed registration digest, never a user ID."""
    policy = _event_policy()
    seat = _seat(policy)
    require(seat.activated and role in ROLES and type(controlled) is bool
            and isinstance(event_digest, str) and len(event_digest) == 64
            and all(c in "0123456789abcdef" for c in event_digest))
    require(timezone.is_aware(occurred) and occurred <= timezone.now())
    if controlled or occurred <= seat.activated:
        return False
    consent = _consent(seat, role)
    eligible = (getattr(settings, "OWNER_REGISTRATION_DELIVERY", None) is True
                and consent and occurred > datetime.fromisoformat(consent["since"]))
    deadline = None
    if eligible and isinstance(policy, DeliveryApproval):
        cutoff = datetime.fromtimestamp(policy.since // 1_000_000, tz=dt_timezone.utc).replace(
            microsecond=policy.since % 1_000_000)
        eligible = occurred > cutoff and occurred > timezone.now() - timedelta(minutes=15)
        if eligible:
            deadline = occurred + timedelta(minutes=15)
    _, created = Registration.objects.get_or_create(event=event_digest, defaults=dict(
        day=occurred.astimezone(IST).date(), role=role, policy=policy.pin,
        consent=_notice_grant(policy, consent) if eligible else "", notice_deadline=deadline))
    return created


def _notice(event_digest, *, reserved):
    policy = _event_policy()
    seat = _seat(policy)
    require(seat.activated and getattr(settings, "OWNER_REGISTRATION_DELIVERY", None) is True)
    event = Registration.objects.select_for_update().filter(pk=event_digest, policy=seat.policy).first()
    require(event and event.reserved is reserved and event.consent and event.role in ROLES)
    consent = _consent(seat, event.role)
    require(consent and _notice_grant(policy, consent) == event.consent)
    if isinstance(policy, DeliveryApproval):
        require(event.notice_deadline and timezone.now() < event.notice_deadline)
    else:
        require(event.notice_deadline is None)
    label = "organisation" if event.role == "recruiter" else event.role
    return event, (policy.gmail, "New " + label + " registration")


@transaction.atomic(durable=True)
def reserve_notice(event_digest):
    """One handoff reservation only. Never retry ambiguous handoffs or return a login address."""
    event, notice = _notice(event_digest, reserved=False)
    event.reserved = True
    event.save(update_fields=["reserved"])
    return notice


@sensitive_variables()
def dispatch_notice(event_digest):
    """Internal only. True means accepted by the adapter, never proof of inbox delivery."""
    adapter = getattr(settings, "OWNER_REGISTRATION_HANDOFF", None)
    require(callable(adapter) and not transaction.get_connection().in_atomic_block)
    deadline = monotonic() + 5
    notice = reserve_notice(event_digest)
    # Commit the one-shot reservation even if we subsequently stop or the transport times out.
    with transaction.atomic(durable=True):
        _, current = _notice(event_digest, reserved=True)
        require(current == notice)
    require(getattr(settings, "OWNER_REGISTRATION_HANDOFF", None) is adapter
            and monotonic() < deadline)
    try:
        return adapter(*notice) is True
    except Exception:
        # Unknown delivery. Do not propagate provider details or enqueue another attempt.
        return False
