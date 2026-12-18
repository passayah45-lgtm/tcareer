"""No live credentials, provider calls, DNS writes or external messages."""
from concurrent.futures import ThreadPoolExecutor
import secrets
from threading import Barrier

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from django.core import mail
from django.db import connections
import pytest
from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.exceptions import InvalidToken

from apps.users.session_security import SessionRefreshToken, revoke_family
from apps.users.staff_access import identity
from apps.users.tests.factories import AdminFactory
from founder_bootstrap_review import ADDRESS, BootstrapReview, TARGETS
from founder_recovery_review import EnrollmentReview

pytestmark = pytest.mark.django_db


@pytest.fixture
def setup(settings, tmp_path):
    settings.CLASSROOM_LOCAL = True
    password = secrets.token_urlsafe()
    owner = AdminFactory(role="super_admin", email="owner@example.invalid",
                         password=password, is_email_verified=True)
    refresh = SessionRefreshToken.for_user(owner)
    keys = {name: Ed25519PrivateKey.generate() for name in TARGETS}
    args = [owner.pk, str(refresh.access_token), password,
            {name: k.public_key() for name, k in keys.items()}, tmp_path / "spent.sqlite"]
    return owner, refresh, keys, args


def signed(keys, review):
    return {name: key.sign(review.challenge(name)) for name, key in keys.items()}


def test_all_five_only_collect_evidence_once(setup):
    owner, _, keys, args = setup
    access = args[1]
    review = BootstrapReview(*args)
    proofs = signed(keys, review)
    review.send_challenge(access, proofs)
    assert len(mail.outbox) == 1 and mail.outbox[0].to == [ADDRESS]
    code = mail.outbox[0].body
    with pytest.raises(PermissionDenied):
        review.send_challenge(access, proofs)
    assert review.finish(access, proofs, code) is None
    assert review.events == ["primary_reauthenticated", "simulated_observers_checked",
                             "evidence_only_no_authority"]
    with pytest.raises(PermissionDenied):
        review.finish(access, proofs, code)
    with pytest.raises(PermissionDenied):
        BootstrapReview(*args)
    owner.refresh_from_db()
    assert identity(owner) is None and owner.email == "owner@example.invalid"
    # Infrastructure control cannot silently satisfy the existing attestation gate.
    with pytest.raises(PermissionDenied):
        EnrollmentReview(access, ADDRESS, args[2], 1800000000)
    assert len(mail.outbox) == 1


@pytest.mark.parametrize("source", list(TARGETS))
@pytest.mark.parametrize("error", ["missing", "other_run", "forged", "wrong_resource"])
def test_observer_proof_is_specific_and_required(setup, source, error):
    _, _, keys, args = setup
    review = BootstrapReview(*args)
    proofs = signed(keys, review)
    if error == "missing":
        del proofs[source]
    elif error == "other_run":
        proofs[source] = keys[source].sign(BootstrapReview(*args).challenge(source))
    elif error == "forged":
        proofs[source] = Ed25519PrivateKey.generate().sign(review.challenge(source))
    else:
        altered = review.challenge(source).replace(TARGETS[source][0].encode(), b"other")
        proofs[source] = keys[source].sign(altered)
    with pytest.raises(PermissionDenied):
        review.send_challenge(args[1], proofs)
    assert not mail.outbox


@pytest.mark.parametrize("change", ["owner", "password", "same_key", "hold", "pilot", "not_qa", "not_highest"])
def test_refuse_unsafe_start(setup, settings, change):
    owner, _, _, args = setup
    if change == "owner":
        args[0] = AdminFactory().pk
    elif change == "password":
        args[2] = "wrong"
    elif change == "same_key":
        args[3]["github"] = args[3]["dns"]
    elif change == "hold":
        settings.CORE_PRIVILEGE_HOLD = True
    elif change == "pilot":
        settings.FREE_PILOT = True
    elif change == "not_qa":
        settings.CLASSROOM_LOCAL = False
    else:
        owner.is_superuser = False
        owner.save(update_fields=["is_superuser"])
    with pytest.raises(PermissionDenied):
        BootstrapReview(*args)
    assert not mail.outbox


@pytest.mark.parametrize("change", ["logout", "session", "password", "timeout", "email", "proof", "lock", "hold"])
def test_recheck_at_consumption(setup, change, settings, monkeypatch):
    owner, refresh, keys, args = setup
    access = args[1]
    review = BootstrapReview(*args)
    proofs = signed(keys, review)
    review.send_challenge(access, proofs)
    code = mail.outbox[0].body
    if change == "logout":
        revoke_family(owner, str(refresh), None)
    elif change == "session":
        access = str(SessionRefreshToken.for_user(owner).access_token)
    elif change == "password":
        owner.set_password(secrets.token_urlsafe())
        owner.save(update_fields=["password"])
    elif change == "timeout":
        monkeypatch.setattr("founder_bootstrap_review.monotonic", lambda: review._started + 300)
    elif change == "email":
        other = BootstrapReview(*args)
        other.send_challenge(access, signed(keys, other))
        code = mail.outbox[-1].body
    elif change == "proof":
        proofs["dns"] = proofs["vps"]
    elif change == "hold":
        settings.CORE_PRIVILEGE_HOLD = True
    else:
        for _ in range(5):
            with pytest.raises(PermissionDenied):
                review.finish(access, proofs, "incorrect")
        assert review.events[-1] == "address_locked"
    with pytest.raises((PermissionDenied, InvalidToken)):
        review.finish(access, proofs, code)
    assert "evidence_only_no_authority" not in review.events


def test_failed_codes_share_budget_across_sessions_and_lock_expires(setup, monkeypatch):
    owner, _, keys, args = setup
    clock = 500
    monkeypatch.setattr("founder_bootstrap_review.monotonic", lambda: clock)
    for _ in range(5):
        args[1] = str(SessionRefreshToken.for_user(owner).access_token)
        review = BootstrapReview(*args)
        proofs = signed(keys, review)
        review.send_challenge(args[1], proofs)
        with pytest.raises(PermissionDenied):
            review.finish(args[1], proofs, "wrong")
    assert review.events[-1] == "address_locked"
    clock += 299
    with pytest.raises(PermissionDenied):
        BootstrapReview(*args)
    clock += 1
    with pytest.raises(PermissionDenied):
        review.finish(args[1], proofs, mail.outbox[-1].body)
    assert BootstrapReview(*args).events == ["primary_reauthenticated"]


@pytest.mark.django_db(transaction=True)
def test_two_concurrent_sessions_only_one_can_finish(setup):
    owner, _, keys, args = setup
    pending = []
    for _ in range(2):
        args[1] = str(SessionRefreshToken.for_user(owner).access_token)
        review = BootstrapReview(*args)
        proofs = signed(keys, review)
        review.send_challenge(args[1], proofs)
        pending.append((review, args[1], proofs, mail.outbox[-1].body))
    barrier = Barrier(2, timeout=10)

    def finish(item):
        attempt, access, proof, code = item
        try:
            barrier.wait()
            attempt.finish(access, proof, code)
            return True
        except PermissionDenied:
            return False
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(finish, pending)) == [False, True]
