"""Local supervisor rehearsal only. No issuer, activation, persistent storage or HTTP route."""
from dataclasses import dataclass
import secrets
import time

from apps.owner_reporting import first_use, proofs, runtime
from apps.owner_reporting.first_pair import require


@dataclass(frozen=True, repr=False)
class Review:
    target: str
    binding: str
    until: int
    pin: str


def collect_held(page, review):
    """Consume a finished page once. Review must come separately from the supervisor."""
    reg = page.registration
    candidate = page.take_candidate()  # always closes, even on denial
    require(type(review) is Review and type(review.until) is int)
    require(secrets.compare_digest(reg.target.reference, review.target)
            and secrets.compare_digest(reg.binding, review.binding)
            and reg.pair.binding == bytes.fromhex(proofs.fingerprint(review.binding, review.until)))
    document = first_use.held_inputs(reg.target, candidate, review.pin)
    require(document["hold"] is True and document["enabled"] is False)

    # Re-read authority after preparation, without reopening the consumed browser.
    state = runtime.read_snapshot(first_use.AUTHORITY)
    now = int(time.time())
    require(type(state) is dict and type(state.get("checked")) is int
            and type(state.get("until")) is int and state.get("hold") is False)
    require(state == dict(purpose="first-use", target=review.target, binding=review.binding,
                          checked=state["checked"], until=review.until, hold=False)
            and 0 <= now - state["checked"] < 30
            and now < review.until <= min(reg.target.valid_until, state["checked"] + 600))
    return document
