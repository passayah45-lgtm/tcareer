"""Isolated registration mailbox proof. No CLI, mail transport or production keys."""
from contextlib import closing
from hashlib import sha256
import re
import secrets
import sqlite3
import time
from uuid import UUID

import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


ISSUER = "tcareer:registration-receipts:v1"
AUDIENCE = "https://tcareerjobs.com/platform/dashboard/registration-emails"
AUTHORITY = "tcareer:founder-authority:v1"
SCHEMA = """
CREATE TABLE mailbox_proof (
    grant_id TEXT PRIMARY KEY, commitment TEXT NOT NULL, created INTEGER NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('reserved', 'sent', 'spent'))
);
"""


class Denied(Exception):
    """A failed or uncertain verification must not be retried with the same grant."""


def require(ok):
    if not ok:
        raise Denied()


class RegistrationProof:
    """One pre-approved owner, recipient and grant pinned by protected host configuration."""

    def __init__(self, ledger, owner, email, grant, authority, signer, observe, send):
        require(ledger.is_absolute() and ledger.is_file() and ledger.resolve() == ledger)
        require(isinstance(owner, UUID) and isinstance(grant, UUID) and owner != grant)
        require(isinstance(email, str) and re.fullmatch(r"[a-z0-9]{6,30}@gmail\.com", email))
        require(isinstance(authority, Ed25519PublicKey) and isinstance(signer, Ed25519PrivateKey))
        require(authority.public_bytes_raw() != signer.public_key().public_bytes_raw())
        self.db = ledger.as_uri() + "?mode=rw"
        self.owner, self.email, self.grant = str(owner), email, str(grant)
        self.authority, self.signer = authority, signer
        self.observe, self.send = observe, send

    def _authorize(self, stage, session):
        # The external authority must derive owner and mailbox from its own
        # authenticated approval record. Never accept a recovery or login JWT.
        require(isinstance(session, str) and re.fullmatch("[0-9a-f]{64}", session))
        nonce = secrets.token_hex(32)
        issued = int(time.time())
        proof = self.observe(stage, session, nonce)
        require(isinstance(proof, str) and 0 < len(proof) <= 4096)
        row = jwt.decode(proof, self.authority, algorithms=["EdDSA"], issuer=AUTHORITY,
                         audience=ISSUER, options={"strict_aud": True, "require": ["iat", "exp"]})
        now = int(time.time())
        require(type(row["iat"]) is int and type(row["exp"]) is int)
        require(issued <= row["iat"] <= now < row["exp"] <= issued + 120)
        expected = dict(sub=self.owner, email=self.email, grant_id=self.grant, session=session,
                        stage=stage, nonce=nonce, purpose=AUDIENCE)
        require(all(row.get(k) == value for k, value in expected.items()))
        require(all(row.get(k) is True for k in (
            "authorized_founder", "fresh_mfa", "hold_clear", "registration_approved",
            "original_mailbox_excluded", "not_revoked", "rate_allowed",
        )))
        return row["exp"]

    def _commitment(self, session, code):
        # Code is a high-entropy one-use secret. No address, session or code in the ledger.
        data = (self.owner, self.grant, self.email, session, code,
                self.authority.public_bytes_raw().hex(), self.signer.public_key().public_bytes_raw().hex())
        return sha256("\0".join(data).encode("ascii")).hexdigest()

    def begin(self, session):
        """Reserve before handoff. A lost acknowledgement never triggers a resend."""
        try:
            expiry = self._authorize("begin", session)
            code = secrets.token_urlsafe(24)
            created = int(time.time())
            with closing(sqlite3.connect(self.db, uri=True, timeout=2)) as db:
                with db:
                    db.execute("INSERT INTO mailbox_proof VALUES (?,?,?,'reserved')",
                               (self.grant, self._commitment(session, code), created))
                # Approval can change while waiting for the reservation lock.
                # Never extend the original deadline or retry an uncertain handoff.
                require(created <= int(time.time()) < expiry)
                deadline = min(expiry, self._authorize("dispatch", session))
                require(created <= int(time.time()) < deadline)
                require(self.send(self.email, code, grant_id=self.grant, dispatch_by=deadline,
                                  expires_at=created + 600) is True)
                with db:
                    require(db.execute("UPDATE mailbox_proof SET state='sent' "
                                       "WHERE grant_id=? AND state='reserved'", (self.grant,)).rowcount == 1)
                    require(created <= int(time.time()) < deadline)
        except Exception:
            raise Denied() from None

    def confirm(self, session, code):
        """Consume once before signing, even on a wrong answer. The receipt is private."""
        try:
            expiry = self._authorize("confirm", session)
            with closing(sqlite3.connect(self.db, uri=True, timeout=2)) as db, db:
                row = db.execute("UPDATE mailbox_proof SET state='spent' WHERE grant_id=? AND state='sent' "
                                 "RETURNING commitment, created", (self.grant,)).fetchone()
            require(row and isinstance(code, str) and re.fullmatch("[A-Za-z0-9_-]{32}", code))
            require(secrets.compare_digest(row[0], self._commitment(session, code)))
            now = int(time.time())
            require(row[1] <= now < min(expiry, row[1] + 600))
            claims = dict(iss=ISSUER, aud=AUDIENCE, sub=self.owner, jti=self.grant, email=self.email,
                          iat=now, exp=now + 30 * 86400, mailbox_verified=True, registration_approved=True)
            return jwt.encode(claims, self.signer, algorithm="EdDSA")
        except Exception:
            raise Denied() from None
