"""Offline acceptance ledger. Never import into a payment, booking or payout route.

Authority handles stand in for trusted services in tests only. This is not a
provider authentication mechanism. No persistence of user or financial data.
"""
from dataclasses import dataclass
from fractions import Fraction
from threading import RLock

LIMITS = ((1200, 25), (3000, 22), (12000, 20), (24000, 18))
REVIEW = frozenset({"partial", "disputed", "refunded"})
OUTCOMES = REVIEW | {"completed", "cancelled", "no_show"}


def tier(minutes):
    if type(minutes) is not int or minutes < 0:
        raise ValueError("Whole qualifying minutes required")
    for limit, percent in LIMITS:
        if minutes <= limit:
            return percent, limit + 1 - minutes
    return 15, None


@dataclass(frozen=True)
class Purchase:
    order: str
    instructor: str
    learner: str
    language: str
    category: str
    revision: str
    currency: str
    total_minor: int
    scheduled_minutes: int
    # Booking IDs are fixed here for the fixture; not a reservation policy.
    lessons: tuple[str, ...]


@dataclass(frozen=True)
class Snapshot:
    purchase: Purchase
    minutes_at_purchase: int
    platform_percent: int

    def shares(self):
        # Exact, pre-fee quote only; no implicit rounding or pack allocation.
        commission = Fraction(self.purchase.total_minor * self.platform_percent, 100)
        return commission, self.purchase.total_minor - commission


@dataclass(frozen=True)
class Evidence:
    event: str
    lesson: str
    order: str
    instructor: str
    learner: str
    outcome: str
    commercially_confirmed: bool
    synthetic: bool = False
    extension_minutes: int = 0


@dataclass(frozen=True)
class Entry:
    sequence: int
    source: str
    record: Snapshot | Evidence
    disposition: str
    minutes: int


class ReviewLedger:
    """Append-only in-process fixture; the journal is the sole history."""
    def __init__(self, checkout, verifier, is_verified):
        if checkout is None or verifier is None or checkout is verifier:
            raise ValueError("Separate fixture authorities required")
        self._checkout, self._verifier = checkout, verifier
        self._verified = is_verified
        self._log = ()
        self._lock = RLock()

    @property
    def history(self):
        return self._log

    def progress(self, instructor):
        with self._lock:
            if not self._verified(instructor):
                raise PermissionError("Current verification required")
            evidence = [e for e in self._log if isinstance(e.record, Evidence)
                        and e.record.instructor == instructor]
            minutes = sum(e.minutes for e in evidence)
            if any(e.disposition == "review" for e in evidence):
                # Do not silently reverse delivered minutes or reprice past sales.
                return minutes, None, None
            return minutes, *tier(minutes)

    def freeze(self, authority, order):
        with self._lock:
            if authority is not self._checkout:
                raise PermissionError("Checkout required")
            if (not all(type(v) is str and v.strip() for v in
                        (order.order, order.instructor, order.learner, order.language, order.revision))
                    or order.instructor == order.learner or order.currency not in ("GNF", "USD")
                    or type(order.lessons) is not tuple or not order.lessons
                    or not all(type(v) is str and v.strip() for v in order.lessons)
                    or len(set(order.lessons)) != len(order.lessons)
                    or type(order.scheduled_minutes) is not int or order.scheduled_minutes <= 0
                    or type(order.total_minor) is not int or order.total_minor < 0
                    or order.category not in ("regular", "paid_trial", "free_trial")
                    or (order.category != "regular" and len(order.lessons) != 1)
                    or (order.category == "free_trial") != (order.total_minor == 0)):
                raise ValueError("Invalid frozen terms")
            for entry in self._log:
                if not isinstance(entry.record, Snapshot):
                    continue
                original = entry.record.purchase
                if original == order:
                    return entry.record
                if original.order == order.order or set(order.lessons).intersection(original.lessons):
                    raise ValueError("Cannot reuse a booking or revise a purchase")
            minutes, rate, _ = self.progress(order.instructor)
            if rate is None:
                raise ValueError("Qualification review pending")
            snapshot = Snapshot(order, minutes, {"paid_trial": 90, "free_trial": 0}.get(order.category, rate))
            self._log += (Entry(len(self._log)+1, "checkout", snapshot, "frozen", 0),)
            return snapshot

    def observe(self, authority, evidence):
        with self._lock:
            if authority is not self._verifier:
                raise PermissionError("Reconciled delivery evidence required")
            if (not isinstance(evidence.event, str) or not evidence.event.strip()
                    or evidence.outcome not in OUTCOMES
                    or type(evidence.commercially_confirmed) is not bool
                    or type(evidence.synthetic) is not bool
                    or type(evidence.extension_minutes) is not int or evidence.extension_minutes < 0):
                raise ValueError("Invalid evidence")
            order = next((e.record.purchase for e in self._log if isinstance(e.record, Snapshot)
                          and e.record.purchase.order == evidence.order), None)
            if (not order or evidence.lesson not in order.lessons or order.learner != evidence.learner
                    or order.instructor != evidence.instructor or not self._verified(order.instructor)):
                raise PermissionError("Delivery scope mismatch")
            previous = []
            for e in self._log:
                if not isinstance(e.record, Evidence):
                    continue
                if e.record.event == evidence.event:
                    if e.record != evidence:
                        raise ValueError("Conflicting event")
                    return e
                if e.record.lesson == evidence.lesson:
                    previous.append(e)
            minutes = 0
            if evidence.synthetic:
                result = "excluded"
            elif evidence.outcome in REVIEW or any(e.disposition == "review" for e in previous):
                result = "review"
            elif any(e.disposition in ("counted", "closed") for e in previous):
                last = next(e for e in previous if e.disposition in ("counted", "closed"))
                result = "duplicate" if last.record.outcome == evidence.outcome else "review"
            elif evidence.outcome != "completed" or order.category == "free_trial":
                result = "closed"
            elif not evidence.commercially_confirmed:
                result = "pending"
            else:
                minutes, result = order.scheduled_minutes, "counted"
            entry = Entry(len(self._log)+1, "delivery", evidence, result, minutes)
            self._log += (entry,)
            return entry
