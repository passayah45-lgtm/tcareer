"""Operator-side attended pairing. No HTTP endpoint, persistent grant or automatic approval."""
from hashlib import sha256
import re
import secrets
import time


def require(condition):
    if not condition:
        raise ValueError("Admission unavailable")


class Admission:
    """One window per authenticated operator decision. A stopped window cannot resume."""

    def __init__(self, *, release, policy, purpose, observe):
        require(re.fullmatch("[0-9a-f]{40}", release) and re.fullmatch("[0-9a-f]{64}", policy))
        require(purpose in ("enrollment", "reporting"))
        self.release, self.policy, self.observe = release, policy, observe
        self.purpose = "pair-" + purpose
        self.binding = secrets.token_hex(32)
        self.started = int(time.time())
        self.until = self.started + 120
        self.closed = False
        self.snapshot()

    def snapshot(self):
        # Input must be a fresh observation from the protected deployment monitor.
        # Copy its timestamp, never extend an old observation with the operator clock.
        try:
            state = self.observe()
            now = int(time.time())
            require(not self.closed and self.started <= now < self.until)
            require(type(state) is dict and set(state) == {"policy", "release", "checked", "hold"})
            require(state["policy"] == self.policy and state["release"] == self.release
                    and state["hold"] is False and type(state["checked"]) is int
                    and 0 <= now - state["checked"] < 30)
            return dict(state, purpose=self.purpose, binding=self.binding, until=self.until)
        except Exception:
            self.closed = True
            raise ValueError("Admission unavailable") from None

    def approve(self, candidate, *, operator_reference):
        observed = self.snapshot()
        require(self.purpose.startswith("pair-"))
        self.closed = True
        require(isinstance(candidate, str) and re.fullmatch("[0-9a-f]{64}", candidate))
        expected = sha256(f"tc-pair-v1:{self.purpose}:{self.policy}:{self.binding}:{candidate}".encode()).hexdigest()
        require(isinstance(operator_reference, str) and secrets.compare_digest(expected, operator_reference))
        self.purpose = self.purpose.removeprefix("pair-")
        self.binding = candidate
        self.until = min(self.started + (300 if self.purpose == "enrollment" else 1800),
                         observed["checked"] + 1800)
        self.closed = False
        return self.snapshot()

    def close(self):
        self.closed = True
