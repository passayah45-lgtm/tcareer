"""Synthetic offline review decisions. No external reviewer is contacted."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from mentor_identity_review import Decision, PURPOSE, ReviewCase, WINDOW

NOW = 1800000000
MATCH = Decision("MATCH", "checked", NOW, True, True, True, True)


@pytest.fixture
def lab():
    owner, mentor = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    return ReviewCase(owner.public_key(), mentor.public_key(), NOW), owner, mentor


def submit(case, signer, decision, now=NOW):
    case.record(decision, signer.sign(case.statement(decision)), now)


def test_nomination_is_not_a_signature(lab):
    case, owner, _ = lab
    with pytest.raises(ValueError):
        ReviewCase(owner.public_key(), owner.public_key(), NOW)
    with pytest.raises(InvalidSignature):
        submit(case, owner, MATCH)
    assert case.status(NOW) == "OPEN" and not case.history


@pytest.mark.parametrize("decision", [
    Decision("DEFER", "conflict", NOW, False),
    Decision("DEFER", "incomplete", NOW, True),
    Decision("REJECT", "mismatch", NOW, True),
])
def test_applicant_cannot_override_negative_outcomes(lab, decision):
    case, owner, mentor = lab
    submit(case, mentor, decision)
    for signer in (owner, mentor):
        with pytest.raises(ValueError):
            submit(case, signer, MATCH)
    assert case.status(NOW + WINDOW) == decision.outcome
    assert len(case.history) == 1


@pytest.mark.parametrize("missing", [
    "independent", "id_validated", "person_matched", "founder_record_validated"
])
def test_match_requires_all_checks(lab, missing):
    case, _, mentor = lab
    with pytest.raises(ValueError):
        submit(case, mentor, replace(MATCH, **{missing: False}))
    assert not case.history


def test_wrong_case_tamper_expiry_and_clock(lab):
    case, owner, mentor = lab
    sig = mentor.sign(case.statement(MATCH))
    other = ReviewCase(owner.public_key(), mentor.public_key(), NOW)
    with pytest.raises(InvalidSignature):
        other.record(MATCH, sig, NOW)
    with pytest.raises(InvalidSignature):
        case.record(Decision("DEFER", "incomplete", NOW, True), sig, NOW)
    with pytest.raises(ValueError):
        case.record(MATCH, sig, NOW + WINDOW)
    with pytest.raises(ValueError):
        case.record(MATCH, sig, NOW)
    assert case.status(NOW + WINDOW) == "EXPIRED"


@pytest.mark.parametrize("scope", ["admin", "instructor", "academic", "payment", "github", "mfa"])
def test_no_cross_purpose_authority(lab, scope):
    case, _, mentor = lab
    with pytest.raises(InvalidSignature):
        case.record(MATCH, mentor.sign(case.statement(MATCH).replace(PURPOSE.encode(), scope.encode())), NOW)
    with pytest.raises(ValueError):
        submit(case, mentor, replace(MATCH, outcome=scope))
    assert not case.history


def test_replay_expiry_and_signed_withdrawal_preserve_history(lab):
    case, owner, mentor = lab
    submit(case, mentor, MATCH)
    assert case.status(NOW) == "IDENTITY_EVIDENCE_ONLY"
    with pytest.raises(ValueError):
        submit(case, mentor, MATCH)
    assert case.status(NOW + WINDOW) == "EXPIRED"
    withdrawal = Decision("WITHDRAW", "correction", NOW + WINDOW, True)
    with pytest.raises(InvalidSignature):
        submit(case, owner, withdrawal, NOW + WINDOW)
    submit(case, mentor, withdrawal, NOW + WINDOW)
    assert case.status(NOW + WINDOW) == "WITHDRAW"
    assert [entry[0] for entry in case.history] == [MATCH, withdrawal]
    for entry, signature, _ in case.history:
        mentor.public_key().verify(signature, case.statement(entry))


def test_concurrent_duplicate_receipt_is_rejected(lab):
    case, _, mentor = lab

    def attempt(_):
        try:
            submit(case, mentor, MATCH)
            return True
        except ValueError:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(attempt, range(2))) == [False, True]
    assert len(case.history) == 1
