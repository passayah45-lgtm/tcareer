"""Synthetic only; never print a QR, factor, recovery code, or key."""
from concurrent.futures import ThreadPoolExecutor
import secrets

import pytest
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from founder_mfa_review import Candidate, generator

NOW = 1800000000


def enrolled():
    key = AESGCM.generate_key(bit_length=256)
    obj, qr = Candidate.enroll("review", key, NOW)
    assert qr.startswith(b"\x89PNG") and obj.state == "pending"
    secret = AESGCM(key).decrypt(obj.sealed[:12], obj.sealed[12:], b"tc-mfa-v1:review")
    token = generator(secret)
    codes = obj.check(key, token.generate(NOW).decode(), NOW)
    assert len(codes) == len(obj.backups) == 8
    assert not obj.check(key, token.generate(NOW).decode(), NOW)
    return obj, key, token, codes


def test_rfc6238_six_digits():
    assert generator(b"12345678901234567890").generate(59) == b"287082"


def test_encrypted_binding_and_expiry():
    key = secrets.token_bytes(32)
    obj, _ = Candidate.enroll("a", key, NOW)
    assert not obj.check(key, "123456", NOW+300)
    obj.identity = "b"
    with pytest.raises(InvalidTag):
        obj.check(key, "123456", NOW)


def test_parallel_replay():
    obj, key, token, _ = enrolled()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: obj.check(key, token.generate(NOW+30).decode(), NOW+30), range(2)))
    assert sorted(results) == [False, True]


def test_lock_recovery_revocation():
    obj, key, token, codes = enrolled()
    for _ in range(5):
        assert not obj.check(key, "bad", NOW+30)
    assert not obj.check(key, token.generate(NOW+60).decode(), NOW+60)
    assert not obj.recover(codes[0], NOW+60)
    assert obj.check(key, token.generate(NOW+360).decode(), NOW+360)
    assert obj.recover(codes[0], NOW+360) == "recovery_pending"
    assert not obj.recover(codes[0], NOW+360)
    assert not obj.check(key, token.generate(NOW+390).decode(), NOW+390)
    obj.revoke(NOW+420)
    assert not obj.sealed and not obj.backups
    assert not obj.check(key, token.generate(NOW+450).decode(), NOW+450)
    assert [a[1] for a in obj.alerts] == ["enrolled","challenge_locked","recovery_pending","revoked"]


def test_enrollment_interruption_does_not_activate_or_consume(monkeypatch):
    key = secrets.token_bytes(32)
    candidate, _ = Candidate.enroll("review", key, NOW)
    secret = AESGCM(key).decrypt(candidate.sealed[:12], candidate.sealed[12:], b"tc-mfa-v1:review")
    code = generator(secret).generate(NOW).decode()
    calls = 0

    def interrupted(salt, value):
        nonlocal calls
        calls += 1
        if calls == 3:
            raise MemoryError()
        return b"test-only"

    with monkeypatch.context() as patch:
        patch.setattr("founder_mfa_review.digest", interrupted)
        with pytest.raises(MemoryError):
            candidate.check(key, code, NOW)
    assert candidate.state == "pending" and not candidate.alerts
    assert candidate.used_step == -1 and not candidate.backups
    assert len(candidate.check(key, code, NOW)) == 8


def test_competing_recoveries_cannot_issue_access():
    obj, key, token, codes = enrolled()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda code: obj.recover(code, NOW+30), codes[:2]))
    assert results.count("recovery_pending") == 1 and results.count(False) == 1
    assert obj.state == "recovery_pending" and len(obj.backups) == 7
    assert str(results.index("recovery_pending")) not in obj.backups
    assert str(results.index(False)) in obj.backups
    assert not obj.check(key, token.generate(NOW+60).decode(), NOW+60)
    assert not obj.recover(codes[2], NOW+90)
    assert len([e for e in obj.events if e[1] == "recovery_pending"]) == 1


def test_interrupted_recovery_can_restart_with_an_unused_code_but_not_sign_in():
    obj, key, token, codes = enrolled()
    assert obj.recover(codes[0], NOW+30) == "recovery_pending"
    assert not obj.recover(codes[1], NOW+329)
    assert len(obj.backups) == 7
    later = NOW + 86400
    assert not obj.check(key, token.generate(later).decode(), later)
    assert not obj.recover(codes[0], later)
    assert obj.recover(codes[1], later) == "recovery_pending"
    assert len(obj.backups) == 6 and obj.state == "recovery_pending"


def test_wrong_key_and_expired_setup_fail_closed():
    key = secrets.token_bytes(32)
    candidate, _ = Candidate.enroll("review", key, NOW)
    with pytest.raises(InvalidTag):
        candidate.check(secrets.token_bytes(32), "123456", NOW)
    assert not candidate.check(key, "123456", NOW + 301)
    assert not candidate.recover("0-" + "0"*32, NOW + 301)
    assert candidate.state == "pending" and not candidate.backups
