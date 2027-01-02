"""Private first-use service adapter. Only the WSGI callable is exposed to the gateway."""
from threading import Lock

from apps.owner_reporting.first_pair import require
from apps.owner_reporting.first_use_http import Page
from apps.owner_reporting.held_handoff import collect_held


class Worker:
    def __init__(self, target, ticket, assets, revoke):
        self._revoke = revoke
        try:
            self._page = Page(target, ticket, assets)
        except Exception:
            revoke()
            raise
        self._lock = Lock()
        self._finished = False

    def _active(self):
        reg = self._page.registration
        try:
            require(reg.observe() == reg.pair.binding)
        except Exception:
            reg.close()
            self._revoke()
            raise PermissionError("First-use window closed") from None

    def __call__(self, env, start_response):
        with self._lock:
            try:
                require(not self._finished)
                self._active()
                headers = []
                body = self._page(env, lambda code, fields: headers.append((code, fields)))
                (status, fields), = headers
                reg = self._page.registration
                if reg.closed:
                    self._revoke()
                else:
                    self._active()
                    if reg.step == 4:
                        self._finished = True
                start_response(status, fields)
                return body
            except PermissionError:
                start_response("403 Forbidden", [("Content-Type", "application/json"),
                                                 ("Cache-Control", "no-store"), ("Content-Length", "2"),
                                                 ("Referrer-Policy", "no-referrer"),
                                                 ("X-Content-Type-Options", "nosniff")])
                return [b"{}"]
            except Exception:
                self._page.registration.close()
                self._revoke()
                raise

    def pending_pin(self):
        """Private comparison only. No approval, policy, or ticket in the HTTP response."""
        with self._lock:
            require(self._finished)
            self._active()
            return self._page.registration.candidate.pin

    def awaiting_review(self):
        """Poll the live grant even when the browser is idle."""
        with self._lock:
            self._active()
            return self._finished

    def collect(self, review):
        """Only the private supervisor path can consume this held result."""
        with self._lock:
            try:
                require(self._finished)
                self._active()
                return collect_held(self._page, review)
            finally:
                self._page.registration.close()

    def close(self):
        with self._lock:
            self._page.registration.close()
            self._revoke()
