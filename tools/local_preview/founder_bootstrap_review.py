"""Offline control-evidence rehearsal only. No staff decision, factor or session issuance."""
from contextlib import closing, contextmanager
from hashlib import sha256
import hmac
import json
import secrets
import sqlite3
from threading import Lock
from time import monotonic

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from django.conf import settings
from django.contrib.auth.hashers import check_password
from django.core.mail import EmailMessage
from django.core.mail.backends.locmem import EmailBackend
from django.db import connection
from rest_framework.exceptions import PermissionDenied

from apps.users.session_security import SessionAuthentication
from apps.users.staff_access import highest, identity

# Only test resources. The signatures are from simulated observers, not providers.
TARGETS = {
    "dns": ("_tc-founder.example.invalid", "authoritative-txt"),
    "github": ("example/tcareer", "repo:101", "owner:102", "viewer:103", "ADMIN"),
    "vps": ("contabo:104", "instance:105", "pinned-host:106", "server-control"),
}
ADDRESS = "admin@recovery.invalid"
WINDOW = 300


def require(condition):
    if not condition:
        raise PermissionDenied()


def check_observers(keys):
    require(set(keys) == set(TARGETS))
    require(all(isinstance(k, Ed25519PublicKey) for k in keys.values()))
    pins = {k.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
            for k in keys.values()}
    require(len(pins) == len(TARGETS))


def verify_observations(keys, proofs, challenge):
    require(isinstance(proofs, dict) and set(proofs) == set(TARGETS))
    for name, key in keys.items():
        signature = proofs[name]
        require(isinstance(signature, bytes) and len(signature) == 64)
        try:
            key.verify(signature, challenge(name))
        except InvalidSignature:
            raise PermissionDenied() from None


def local_subject(access, owner_id):
    db = connection.settings_dict
    require(getattr(settings, "CLASSROOM_LOCAL", False)
            and db["NAME"] == "test_tc_founder_regression_04" and db["HOST"] == "127.0.0.1"
            and not getattr(settings, "CORE_PRIVILEGE_HOLD", False)
            and not getattr(settings, "FREE_PILOT", False))
    auth = SessionAuthentication()
    token = auth.get_validated_token(access)
    user = auth.get_user(token)
    require(user.pk == owner_id and user.email == "owner@example.invalid"
            and highest(user) and user.role == "super_admin" and user.is_email_verified
            and token.get("sid") and identity(user) is None)
    binding = [str(user.pk), user.email, user.password, token["sid"], ADDRESS]
    return user, sha256(json.dumps(binding).encode()).digest()


class BootstrapReview:
    """One rehearsal per synthetic owner per disposable test ledger."""

    def __init__(self, owner_id, access, password, observer_keys, ledger):
        user, self._binding = local_subject(access, owner_id)
        require(check_password(password, user.password))
        self._keys = dict(observer_keys)
        check_observers(self._keys)
        self._owner = owner_id
        self._ledger = ledger
        self._lock = Lock()
        self._started = monotonic()
        self._nonce = {name: secrets.token_urlsafe(32) for name in TARGETS}
        self._mail_digest = None
        self.events = ["primary_reauthenticated"]
        with closing(sqlite3.connect(ledger)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS rehearsal (
                owner TEXT PRIMARY KEY, spent INTEGER DEFAULT 0,
                failures INTEGER DEFAULT 0, locked_until REAL DEFAULT 0)""")
            db.execute("INSERT INTO rehearsal(owner) VALUES (?) ON CONFLICT DO NOTHING", (str(owner_id),))
            self._available(db)

    def _available(self, db):
        row = db.execute("SELECT spent, failures, locked_until FROM rehearsal WHERE owner=?",
                         (str(self._owner),)).fetchone()
        require(row and not row[0] and monotonic() >= row[2])
        return row[1]

    @contextmanager
    def _slot(self):
        # Serialize final claims and wrong guesses across competing sessions.
        with closing(sqlite3.connect(self._ledger.as_uri() + "?mode=rw", uri=True)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            failures = self._available(db)
            require(0 <= monotonic() - self._started < WINDOW)
            yield db, failures

    def challenge(self, name):
        # The public challenge never contains a session, password hash or email code.
        return json.dumps(["tc-review-only:v1", name, TARGETS[name], self._nonce[name]]).encode()

    def _verify(self, access, proofs):
        require(0 <= monotonic() - self._started < WINDOW)
        _, binding = local_subject(access, self._owner)
        require(hmac.compare_digest(binding, self._binding))
        verify_observations(self._keys, proofs, self.challenge)

    def send_challenge(self, access, proofs):
        with self._lock:
            require(self._mail_digest is None)
            self._verify(access, proofs)
            code = secrets.token_urlsafe(24)
            message = EmailMessage("Synthetic recovery proof", code, "review@example.invalid",
                                   [ADDRESS], connection=EmailBackend())
            with self._slot():
                require(message.send() == 1)
            self._mail_digest = sha256(code.encode()).digest()
            self.events.append("simulated_observers_checked")

    def finish(self, access, proofs, code):
        with self._lock:
            require(self._mail_digest is not None)
            self._verify(access, proofs)
            valid = (isinstance(code, str) and len(code) == 32 and code.isascii()
                     and hmac.compare_digest(sha256(code.encode()).digest(), self._mail_digest))
            with self._slot() as (db, failures):
                if valid:
                    db.execute("UPDATE rehearsal SET spent=1 WHERE owner=?", (str(self._owner),))
                else:
                    blocked = failures + 1 >= 5
                    db.execute("UPDATE rehearsal SET failures=?, locked_until=? WHERE owner=?",
                               (0 if blocked else failures + 1, monotonic() + WINDOW if blocked else 0,
                                str(self._owner)))
            # Deny after commit so failed attempts survive the exception.
            if not valid:
                self.events.append("address_locked" if blocked else "address_denied")
                raise PermissionDenied()
            self._mail_digest = None
            self.events.append("evidence_only_no_authority")
