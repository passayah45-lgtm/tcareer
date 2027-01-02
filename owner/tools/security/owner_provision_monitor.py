"""Trusted launcher companion, outside the web worker and the pinned first-use bundle.

Only relay a separately approved, root-private, short-lived decision. Never
accept an approval from the enrollment page, issue a login or enable delivery.
"""
import os
import re
import select
import time

from first_use_launcher import host, peer, require

SOURCE = "/run/tcareer-owner/prepare-seat.json"
WINDOW = "/run/tcareer-owner-provision-window"
PERMIT = "/run/tcareer-owner-provision"
PURPOSE = "prepare-reporting-seat-v1"


class ProvisionLease:
    """Intersect live first-use evidence with one immutable operator decision."""

    def __init__(self, window, read, *, release, package, pin):
        require(all(type(value) is str and re.fullmatch("[0-9a-f]{%d}" % size, value)
                    for value, size in ((release, 40), (package, 64), (pin, 64))))
        self.window, self.read = window, read
        self.release, self.package, self.pin = release, package, pin
        self.approval = read().copy()
        self.closed = False

    def close(self):
        self.closed = True
        self.window.close()

    def snapshot(self):
        try:
            require(not self.closed)
            grant = self.read()
            require(type(grant) is dict and grant == self.approval)
            state = self.window.snapshot()
            require(state["purpose"] == "first-use" and state["hold"] is False)
            approved = grant.get("approved")
            require(type(approved) is int and type(grant.get("until")) is int)
            expected = dict(purpose=PURPOSE, release=self.release, package=self.package,
                            target=state["target"], binding=state["binding"], pin=self.pin,
                            until=state["until"], approved=approved)
            require(grant == expected and self.read() == expected)
            now = int(time.time())
            require(approved <= now < min(approved + 30, state["until"]))
            # Never turn polling into a renewal of an operator decision.
            return dict(purpose=PURPOSE, release=self.release, target=state["target"],
                        binding=state["binding"], pin=self.pin, until=state["until"],
                        checked=min(approved, state["checked"]), hold=False)
        except BaseException:
            self.close()
            raise


def supervise(lifeline, *, pins, supervisor, worker_gid, decision, reviewed_pin, ready):
    """Root parent supplies the authenticated supervisor and reviewed commitment."""
    with lifeline:
        service = host(pins)
        require(type(supervisor) is tuple and len(supervisor) == 3
                and all(type(n) is int and n > 0 for n in supervisor)
                and supervisor[0] not in (1, os.getpid()) and peer(lifeline) == supervisor)
        require(type(worker_gid) is int and worker_gid > 0 and worker_gid not in supervisor[1:])
        require(type(decision) is dict and set(decision) == {
            "release", "target", "binding", "until", "valid_until"})
        grant = decision.copy()
        require(grant["release"] == pins.release)
        watcher = select.poll()
        watcher.register(lifeline, select.POLLIN | select.POLLRDHUP)

        def read():
            require(host(pins) is service and not watcher.poll(0))
            return service.document(service.protected_read(SOURCE))

        window = service.FirstUseLease(**grant, observe=service.checked_observer(grant),
                                       connected=lambda: not watcher.poll(0))
        permit = ProvisionLease(window, read, release=pins.release, package=pins.package, pin=reviewed_pin)
        from owner_publisher import _publish

        # Never give the worker the supervisor group or a provisioning credential.
        with _publish(WINDOW, supervisor[2], window) as mirror:
            with _publish(PERMIT, supervisor[2], permit) as publisher:
                require(ready() is True)
                while not watcher.poll(500):
                    mirror.refresh()
                    publisher.refresh()
