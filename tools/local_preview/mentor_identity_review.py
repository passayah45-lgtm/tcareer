"""Synthetic, evidence-only review. No live identities, signing keys, storage or access API."""
from dataclasses import dataclass
from hashlib import sha256
import json
import secrets
from threading import Lock

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

PURPOSE = "tc-lab:founder-identity-only:v1"
WINDOW = 24 * 60 * 60
REASONS = {
    "MATCH": {"checked"},
    "REJECT": {"mismatch", "unreliable_evidence"},
    "DEFER": {"incomplete", "conflict", "unavailable"},
    "WITHDRAW": {"correction", "conflict", "key_compromise"},
}


@dataclass(frozen=True)
class Decision:
    outcome: str
    reason: str
    issued: int
    independent: bool
    id_validated: bool = False
    person_matched: bool = False
    founder_record_validated: bool = False


class ReviewCase:
    """One simulated case; private reviewer key stays with the test signer."""

    def __init__(self, applicant_key, reviewer_key, opened):
        if not all(isinstance(k, Ed25519PublicKey) for k in (applicant_key, reviewer_key)):
            raise ValueError("Public test keys required")
        self._reviewer = reviewer_key
        self._opened = opened
        self._last_time = opened
        self._pins = tuple(sha256(k.public_bytes(Encoding.Raw, PublicFormat.Raw)).hexdigest()
                           for k in (applicant_key, reviewer_key))
        if self._pins[0] == self._pins[1]:
            raise ValueError("No self-review")
        self._case = secrets.token_hex(24)
        self._history = ()
        self._lock = Lock()

    @property
    def history(self):
        return self._history

    def statement(self, decision):
        return json.dumps([
            PURPOSE, self._case, self._pins, self._opened, self._opened + WINDOW,
            decision.outcome, decision.reason, decision.issued, decision.independent,
            decision.id_validated, decision.person_matched, decision.founder_record_validated,
        ], separators=(",", ":")).encode("ascii")

    def record(self, decision, signature, now):
        with self._lock:
            self._advance(now)
            if type(decision) is not Decision or decision.reason not in REASONS.get(decision.outcome, ()):
                raise ValueError("Unsupported decision")
            flags = (decision.independent, decision.id_validated, decision.person_matched,
                     decision.founder_record_validated)
            if any(type(flag) is not bool for flag in flags):
                raise ValueError("Invalid evidence flags")
            if type(decision.issued) is not int or not self._opened <= decision.issued <= now:
                raise ValueError("Invalid decision time")
            if decision.outcome == "WITHDRAW":
                if (not self._history or self._history[-1][0].outcome != "MATCH"
                        or decision.issued < self._history[-1][0].issued):
                    raise ValueError("No prior match")
            else:
                if self._history or now >= self._opened + WINDOW:
                    raise ValueError("Closed case")
                if not decision.independent and (decision.outcome, decision.reason) != ("DEFER", "conflict"):
                    raise ValueError("Recusal required")
                if decision.outcome == "MATCH" and not all(flags):
                    raise ValueError("Evidence incomplete")
            self._reviewer.verify(signature, self.statement(decision))
            self._history += ((decision, signature, now),)

    def _advance(self, now):
        if type(now) is not int or now < self._last_time:
            raise ValueError("Clock moved backwards")
        self._last_time = now

    def status(self, now):
        with self._lock:
            self._advance(now)
            last = self._history[-1][0].outcome if self._history else "OPEN"
            if last in {"WITHDRAW", "REJECT", "DEFER"}:
                return last
            if now >= self._opened + WINDOW:
                return "EXPIRED"
            return "IDENTITY_EVIDENCE_ONLY" if last == "MATCH" else "OPEN"
