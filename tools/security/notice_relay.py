"""Private one-shot handoff for first-contact notices OR registration challenges.

Trusted host adapters only. No app route, SMTP, issuer, retry loop or ledger bootstrap.
Use separate custody, authorization and transport for the two purposes.
"""
from contextlib import closing
from dataclasses import dataclass
from hashlib import sha256
import json
import re
import sqlite3
import time
from uuid import UUID


SCHEMA = """
CREATE TABLE notice_attempt (
    slot TEXT PRIMARY KEY NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('reserved','accepted'))
);
"""


class Stop(Exception):
    """Withhold success. Reconcile in custody, never retry on uncertainty."""


def require(condition):
    if not condition:
        raise Stop()


def opaque(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value)


def reference(*parts):
    return sha256(json.dumps(parts, separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True, repr=False)
class Intent:
    slot: str
    destination: str
    purpose: str
    decision: str
    secret: str
    expires: int


class _Relay:
    def __init__(self, ledger, authorize, transport):
        require(ledger.is_absolute() and ledger.is_file() and ledger.resolve() == ledger)
        require(ledger.stat().st_nlink == 1)
        self.db = ledger.as_uri() + "?mode=rw"
        self.authorize = authorize
        self.transport = transport

    def _dispatch(self, intents, deadline):
        start = time.time()
        require(type(deadline) is int and start < deadline <= start + 120)
        limit = time.monotonic() + (deadline - start)

        def current():
            require(start <= time.time() < deadline and time.monotonic() < limit)

        # Spend the entire batch in one transaction before the first external call.
        # A partial handoff leaves both slots spent, including after a restart.
        with closing(sqlite3.connect(self.db, uri=True, timeout=1)) as db:
            db.execute("PRAGMA synchronous=FULL")
            with db:
                db.execute("BEGIN IMMEDIATE")
                # A damaged or replaced table must not silently lose deduplication.
                columns = db.execute("PRAGMA table_info(notice_attempt)").fetchall()
                require([(c[1], c[2], c[3], c[5]) for c in columns] ==
                        [("slot", "TEXT", 1, 1), ("state", "TEXT", 1, 0)])
                db.executemany("INSERT INTO notice_attempt(slot,state) VALUES (?,'reserved')",
                               [(item.slot,) for item in intents])
                current()
            for item in intents:
                current()
                binding = reference(item.slot, item.destination, item.purpose, item.decision,
                                    item.secret, item.expires, deadline)
                require(self.authorize(item.slot, binding, deadline) is True)
                current()
                require(self.transport(item, deadline) is True)
                current()
                with db:
                    changed = db.execute("UPDATE notice_attempt SET state='accepted' "
                                         "WHERE slot=? AND state='reserved'", (item.slot,))
                    require(changed.rowcount == 1)
                    current()
        current()
        return True


class ContactRelay(_Relay):
    """FirstBinding.handoff contract. Destinations are keyed references, not addresses."""

    def __init__(self, ledger, authorize, transport, *, primary, alternate, login_mailbox):
        super().__init__(ledger, authorize, transport)
        require(all(opaque(value) for value in (primary, alternate, login_mailbox)))
        require(len({primary, alternate, login_mailbox}) == 3)
        self.channels = primary, alternate

    def handoff(self, batch, expires):
        try:
            require(type(batch) is tuple and len(batch) == 2)
            intents = tuple(Intent(n.deduplication_key, n.destination, n.purpose, n.decision,
                                   n.delivery_ref, expires) for n in batch)
            first, second = intents
            require((first.destination, second.destination) == self.channels)
            require(first.purpose == second.purpose and first.purpose in ("start", "commit"))
            require(opaque(first.decision) and first.decision == second.decision)
            require(first.secret != second.secret)
            for item in intents:
                require(opaque(item.secret))
                require(item.slot == reference("tcareer:first-contact:g2:notice", item.decision, item.destination))
            return self._dispatch(intents, expires)
        except Exception:
            pass
        raise Stop()


class RegistrationRelay(_Relay):
    """RegistrationProof.send contract. The grant is not part of the outgoing challenge."""

    def __init__(self, ledger, authorize, transport, *, email, grant):
        super().__init__(ledger, authorize, transport)
        require(type(email) is str and re.fullmatch(r"[a-z0-9]{6,30}@gmail\.com", email))
        require(isinstance(grant, UUID))
        self.email, self.grant = email, str(grant)

    def send(self, address, code, *, grant_id, dispatch_by, expires_at):
        try:
            require(address == self.email and grant_id == self.grant)
            require(type(code) is str and re.fullmatch("[A-Za-z0-9_-]{32}", code))
            require(type(expires_at) is int and type(dispatch_by) is int)
            require(expires_at - 600 <= time.time() < dispatch_by < expires_at)
            slot = reference("tcareer:registration-challenge:v1", self.grant)
            intent = Intent(slot, self.email, "registration", "", code, expires_at)
            return self._dispatch((intent,), dispatch_by)
        except Exception:
            pass
        raise Stop()
