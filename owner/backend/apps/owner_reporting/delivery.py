"""The notice worker and relay share a pinned decision, never a browser grant."""
from dataclasses import dataclass
from hashlib import sha256
import json
import re
import time

from . import runtime

DIRECTORY = "/run/tcareer-owner-notice-authority"
PURPOSE = "registration-notices-v1"


@dataclass(frozen=True, repr=False)
class DeliveryApproval:
    # Provisioned from protected change control, not derived from an open dashboard.
    release: str
    pin: str
    gmail: str
    decision: str
    since: int  # UTC Unix microseconds. Inclusive cutoff for suppressed events.
    until: int
    policy_until: int  # Bound by the original policy, in Unix seconds.

    @classmethod
    def for_policy(cls, policy, *, release, decision, since, until):
        policy.validate()
        approval = cls(release, policy.pin, policy.gmail, decision, since, until, policy.valid_until)
        approval.validate()
        return approval

    @property
    def binding(self):
        data = [PURPOSE, self.release, self.pin, self.gmail, self.decision, self.since, self.until, self.policy_until]
        return sha256(json.dumps(data, separators=(",", ":")).encode("ascii")).hexdigest()

    def validate(self):
        runtime.check(re.fullmatch("[0-9a-f]{40}", self.release)
                      and re.fullmatch("[0-9a-f]{64}", self.pin)
                      and re.fullmatch("[0-9a-f]{64}", self.decision)
                      and re.fullmatch(r"[a-z0-9]{6,30}@gmail\.com", self.gmail))
        runtime.check(type(self.since) is int and type(self.until) is int
                      and type(self.policy_until) is int and self.until <= self.policy_until * 1_000_000
                      and 0 < self.since <= time.time_ns() // 1000 < self.until
                      and self.until - self.since <= 7 * 86400 * 1_000_000)

    def validate_snapshot(self, state):
        self.validate()
        runtime.check(type(state) is dict and set(state) == {
            "release", "policy", "purpose", "binding", "hold", "checked"})
        runtime.check(state["purpose"] == PURPOSE and state["binding"] == self.binding
                      and state["release"] == self.release and state["policy"] == self.pin
                      and state["hold"] is False and type(state["checked"]) is int
                      and self.since // 1_000_000 <= state["checked"]
                      and 0 <= int(time.time()) - state["checked"] < 30)

    def current(self):
        self.validate_snapshot(runtime.read_snapshot(DIRECTORY))
        return self.binding
