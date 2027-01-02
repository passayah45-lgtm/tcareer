"""Local operator side of one attended first-use window. Never mount as HTTP."""
import secrets
import time
from threading import Lock

from apps.owner_reporting import first_use, proofs, runtime
from apps.owner_reporting.first_pair import require
from apps.owner_reporting.held_handoff import Review


class Window:
    """Created only after an operator decision. The monitor, not the worker, supplies freshness."""

    def __init__(self, target, observe):
        require(type(target) is first_use.Target and callable(observe))
        self._lock = Lock()
        self._observe = observe
        self._release = target.release
        self._target = target.reference
        self._config = target
        self._ticket = secrets.token_hex(32)
        self._binding = proofs.fingerprint("first-use-browser-v1", self._target, self._ticket)
        self._last_wall = int(time.time())
        self._last_mono = time.monotonic()
        self._last_check = 0
        self._closed = False
        self._finishing = False
        state = self._check()
        self._until = min(target.valid_until, state["checked"] + 600)
        self._deadline = self._last_mono + (self._until - self._last_wall)
        require(self._until > self._last_wall)

    def _check(self):
        require(not self._closed)
        try:
            state = self._observe()
            now, tick = int(time.time()), time.monotonic()
            require(type(state) is dict and set(state) == {"release", "target", "checked", "hold"})
            require(state["hold"] is False and state["release"] == self._release
                    and state["target"] == self._target and type(state["checked"]) is int)
            require(self._last_check <= state["checked"] <= now < state["checked"] + 30
                    and self._last_wall <= now and self._last_mono <= tick)
            self._last_wall, self._last_mono, self._last_check = now, tick, state["checked"]
            return state
        except Exception:
            self._stop()
            raise PermissionError("First-use monitor unavailable") from None

    def _live(self):
        self._check()
        if self._last_wall >= self._until or self._last_mono >= self._deadline:
            self._stop()
            raise PermissionError("First-use window ended")

    def claim(self):
        """One private transfer, never a URL, log line or web response."""
        with self._lock:
            self._live()
            require(self._ticket is not None)
            ticket, self._ticket = self._ticket, None
            return ticket

    def snapshot(self):
        with self._lock:
            self._live()
            require(self._ticket is None)
            return dict(purpose="first-use", target=self._target, binding=self._binding,
                        checked=self._last_check, until=self._until, hold=False)

    def finish(self, worker, review):
        """A separate operator review is required even for a disabled document."""
        return self._finish(worker, review, provision=False)

    def prepare_dormant(self, proxy, review):
        """Supervisor only. The remote registration process never gets a database login."""
        return self._finish(proxy, review, provision=True)

    def _finish(self, worker, review, *, provision):
        with self._lock:
            require(not self._finishing and not self._closed)
            self._finishing = True
        try:
            if provision:
                from first_use_channel import HeldProxy
                require(type(worker) is HeldProxy and worker.target == self._config)
            with self._lock:
                self._live()
                require(self._ticket is None and type(review) is Review
                        and (review.target, review.binding, review.until)
                        == (self._target, self._binding, self._until))
                require(type(review.pin) is str and len(review.pin) == 64)
            # Allow a concurrent revocation while the worker validates the handoff.
            result = worker.collect(review)
            require(type(result) is dict and set(result) == {
                "release", "hold", "enabled", "policy", "pin", "secret_key"})
            require(result["release"] == self._release and result["hold"] is True
                    and result["enabled"] is False and result["pin"] == review.pin)
            policy = runtime.policy_from(result["policy"], self._config.client_id.encode("ascii"))
            # Rebuild from the supervisor's target. Never retain a worker-chosen secret.
            held = first_use.held_inputs(self._config, policy, review.pin)
            with self._lock:
                self._live()
                if not provision:
                    self._stop()
                    return held
            # Keep the window revocable during database I/O, until the final check.
            from owner_seat_provision import _write_dormant
            return _write_dormant(self._config, held, review, window=self)
        finally:
            self.close()
            worker.close()

    def _stop(self):
        self._ticket = None
        self._closed = True

    def close(self):
        with self._lock:
            self._stop()
