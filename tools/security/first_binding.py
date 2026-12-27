"""G.2 first-contact verifier. No application grants, email transport or enrollment.

Run only in separately provisioned custody. The host supplies immutable pins,
trusted collectors and a remote atomic witness, never request-selected keys.
No production runner, trust roots, or database initialization on startup.
"""
import hashlib
import json
import re
import secrets
import sqlite3
import time
from contextlib import closing
from dataclasses import asdict, dataclass

import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


POLICY = "635f6d075a1708e78d0d09270bdf569abbbd97583c2e450438d5b139982b1284"
AUD = "tcareer:first-contact:g2"
OBSERVERS = {"history", "github", "vps", "dns", "account", "passkey", "primary", "alternate"}
WAIT, EXPIRY = 48 * 3600, 72 * 3600
STEPS = {"new": "start", "notifying": "delivered", "waiting": "commit", "pending": "reconcile"}
SCHEMA = """
CREATE TABLE ceremony (
    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
    pins TEXT NOT NULL, state TEXT NOT NULL
);
CREATE TABLE decisions (
    seq INTEGER PRIMARY KEY, at INTEGER NOT NULL, operation TEXT NOT NULL,
    outcome TEXT NOT NULL, digest TEXT UNIQUE NOT NULL, signature BLOB NOT NULL,
    witness_hash TEXT NOT NULL
);
CREATE TABLE outbox (
    seq INTEGER NOT NULL REFERENCES decisions(seq), destination TEXT NOT NULL,
    purpose TEXT NOT NULL, PRIMARY KEY(seq,destination)
);
CREATE TABLE first_contact (
    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
    destination TEXT NOT NULL, seq INTEGER NOT NULL REFERENCES decisions(seq),
    reconciled INTEGER NOT NULL CHECK(reconciled IN (0,1))
);
"""


class Frozen(Exception):
    """Stop without automatic retry. No proof or underlying exception is returned."""


class Incomplete(Exception):
    pass


def require(ok):
    if not ok:
        raise Frozen()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def opaque(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) is not None


CHANNELS = ("primary", "alternate")
# Independent observers report what they actually saw, not just a match flag.
# Do not pass the expected references to the collector in the challenge.
OBSERVED_FIELDS = {
    "history": ("subject", "installation", "repository", "controller", "historical_record"),
    "github": ("repository", "controller"),
    "vps": ("installation", "controller", "release", "fallback"),
    "account": ("subject", "installation", "credential_version", "login_mailbox"),
    "dns": ("origin",),
    "passkey": ("origin",),
}


@dataclass(frozen=True, repr=False)
class Notice:
    """Short-lived relay input, never a web response, login token or log record."""
    destination: str
    purpose: str
    decision: str
    delivery_ref: str

    @property
    def deduplication_key(self):
        return digest([AUD + ":notice", self.decision, self.destination])


def delivery_commitment(scope, destination, purpose, reference):
    require(opaque(reference))
    return digest([AUD + ":delivery", scope, destination, purpose, reference])


@dataclass(frozen=True)
class Pins:
    # Keyed references from independent custody; never raw addresses or session tokens.
    subject: str
    installation: str
    repository: str
    controller: str
    historical_record: str
    login_mailbox: str
    primary: str
    alternate: str
    credential_version: int
    original_cutoff: int
    release: str
    fallback: str
    policy: str
    origin: str

    def validate(self):
        refs = (self.subject, self.installation, self.repository, self.controller,
                self.historical_record, self.login_mailbox, self.primary, self.alternate, self.release, self.fallback)
        require(all(map(opaque, refs)) and len(set(refs)) == len(refs))
        require(self.policy == POLICY and self.origin == "https://tcareerjobs.com")
        require(type(self.credential_version) is int and self.credential_version >= 0)
        require(type(self.original_cutoff) is int and 0 < self.original_cutoff < time.time())


def initial_state():
    return dict(phase="new", seq=0, failures=0, previous="0"*64, at=0)


def signed_claim(token, key, name, audience, context, now):
    require(isinstance(token, str) and 0 < len(token) <= 16384)
    claim = jwt.decode(token, key, algorithms=["EdDSA"], issuer=name, audience=audience,
                       options={"strict_aud": True, "require": ["iat", "exp", "auth_time"]})
    issued, expires, auth = (claim[k] for k in ("iat", "exp", "auth_time"))
    require(all(type(n) is int for n in (issued, expires, auth)))
    require(now - 300 <= auth <= issued <= now < expires <= issued + 120)
    require(claim.get("verified") is True and canonical(claim.get("context")) == canonical(context))
    return claim


def flags(claim, *names):
    require(all(claim.get(name) is True for name in names))


def channel_commitments(pins, reports):
    # Mailbox, forwarding and recovery references share one keyed namespace.
    # Never route a notice through the original login mailbox or the other channel.
    seen = {pins.login_mailbox}
    paths = {}
    for name in CHANNELS:
        if name not in reports:
            continue
        row = reports[name]
        flags(row, "contact_verified", "independent_recovery", "dependencies_complete")
        if name == "alternate":
            flags(row, "pre_established")
        destination, root = getattr(pins, name), row.get("recovery_root")
        require(row.get("destination") == destination and opaque(root))
        deps = row.get("recovery_dependencies")
        require(type(deps) is list and 0 < len(deps) <= 32 and all(map(opaque, deps)))
        require(len(set(deps)) == len(deps) and root in deps)
        path = {destination, *deps}
        other = pins.alternate if name == "primary" else pins.primary
        require(other not in path and seen.isdisjoint(path))
        seen.update(path)
        paths[name] = digest([destination, root, sorted(deps)])
    return paths


# This schema belongs to a separate witness host and is never restored from
# the verifier's backup. Provision a pinned genesis row once, outside requests.
WITNESS_SCHEMA = """
CREATE TABLE watermark (
    scope TEXT PRIMARY KEY, seq INTEGER NOT NULL, head TEXT NOT NULL,
    suspended INTEGER NOT NULL CHECK(suspended IN (0,1))
);
CREATE TABLE reservations (
    scope TEXT NOT NULL, seq INTEGER NOT NULL, request TEXT NOT NULL,
    signature BLOB NOT NULL, receipt_hash TEXT UNIQUE NOT NULL,
    seal_id INTEGER UNIQUE NOT NULL CHECK(seal_id > 0),
    PRIMARY KEY(scope,seq)
);
"""


def fingerprint(request, signature):
    # The nonce and signature prevent contact or account guessing from the seal.
    return digest([AUD + ":checkpoint", request, signature.hex()])


class Witness:
    """Independent compare-and-reserve service. No recovery authority or access to mail."""

    def __init__(self, ledger, scope, verifier_key, signer, seals):
        require(ledger.is_absolute() and ledger.resolve() == ledger and ledger.is_file())
        require(opaque(scope) and isinstance(verifier_key, Ed25519PublicKey))
        require(isinstance(signer, Ed25519PrivateKey)
                and signer.public_key().public_bytes_raw() != verifier_key.public_bytes_raw())
        self.db = ledger.as_uri() + "?mode=rw"
        require(opaque(seals.identity))
        self.seals = seals
        self.scope, self.verifier_key, self.signer = scope, verifier_key, signer

    def reserve(self, request, signature):
        try:
            request = dict(request)
            require(set(request) == {"scope", "seq", "old", "new", "event", "nonce", "expires", "anchor"})
            require(request["anchor"] == self.seals.identity)
            require(request["scope"] == self.scope and type(request["seq"]) is int
                    and 1 <= request["seq"] < 2**63 and type(request["expires"]) is int)
            require(all(opaque(request[k]) for k in ("old", "new", "event", "nonce")))
            self.verifier_key.verify(signature, canonical([AUD+":decision", request]).encode())
            with closing(sqlite3.connect(self.db, uri=True, timeout=2)) as db, db:
                db.execute("PRAGMA synchronous=FULL")
                db.execute("BEGIN IMMEDIATE")
                now = int(time.time())
                require(now < request["expires"] <= now + 120)
                seq = request["seq"]
                # Detect a partially restored ledger even if the watermark survived.
                history = db.execute("SELECT count(*),min(seq),max(seq) FROM reservations "
                                     "WHERE scope=?", (self.scope,)).fetchone()
                require(history == ((0, None, None) if seq == 1 else (seq-1, 1, seq-1)))
                if seq == 1:
                    require(request["old"] == digest(initial_state()))
                    previous = None
                else:
                    prior, prior_signature, number = db.execute(
                        "SELECT request,signature,seal_id FROM reservations WHERE scope=? AND seq=?",
                        (self.scope, seq-1)).fetchone()
                    last = json.loads(prior)
                    self.verifier_key.verify(prior_signature, canonical([AUD+":decision", last]).encode())
                    require(last["scope"] == self.scope and last["seq"] == seq-1
                            and last["new"] == request["old"])
                    previous = number, fingerprint(last, prior_signature)
                updated = db.execute(
                    "UPDATE watermark SET seq=?,head=? WHERE scope=? AND seq=? AND head=? AND suspended=0",
                    (seq, request["new"], self.scope, seq-1, request["old"]))
                require(updated.rowcount == 1)
                # A crash after publication must leave the slot spent even if
                # both local databases roll back to their previous snapshots.
                seal_id = self.seals.reserve(seq, fingerprint(request, signature),
                                             previous, request["expires"])
                now = int(time.time())
                require(type(seal_id) is int and seal_id > 0 and now < request["expires"])
                ticket = jwt.encode(dict(iss="witness", aud=AUD+":reserve", context=request,
                                         seal_id=seal_id,
                                         verified=True, reserved=True, not_suspended=True, auth_time=now,
                                         iat=now, exp=min(request["expires"], now+60)),
                                    self.signer, algorithm="EdDSA")
                db.execute("INSERT INTO reservations VALUES (?,?,?,?,?,?)",
                           (self.scope, seq, canonical(request), signature, digest(ticket), seal_id))
            return ticket
        except Exception:
            raise Frozen("Witness unavailable or out of sequence.") from None


class FirstBinding:
    def __init__(self, pins, ledger, signer, keys, collect, reserve, seals, *, handoff):
        pins.validate()
        require(callable(handoff))
        self.handoff = handoff
        require(ledger.is_absolute() and ledger.resolve() == ledger and ledger.is_file())
        require(isinstance(signer, Ed25519PrivateKey) and set(keys) == OBSERVERS | {"witness"})
        require(all(isinstance(k, Ed25519PublicKey) for k in keys.values()))
        public = {k: v.public_bytes_raw().hex() for k, v in keys.items()}
        public["decision"] = signer.public_key().public_bytes_raw().hex()
        require(len(set(public.values())) == len(public))
        require(opaque(seals.identity))
        self.seals = seals
        self.scope = digest(["observed-pins-v2", asdict(pins), public, seals.identity])
        self.pins, self.keys, self.signer = pins, dict(keys), signer
        self.collect, self.reserve = collect, reserve
        self.db = ledger.as_uri() + "?mode=rw"

    def _observe(self, ctx, state):
        raw = self.collect(ctx.copy())
        now = int(time.time())
        require(ctx["issued"] <= now < ctx["issued"] + 120)
        require(isinstance(raw, dict) and set(raw) <= OBSERVERS)
        reports = {name: signed_claim(token, self.keys[name], name, AUD+":evidence", ctx, now)
                   for name, token in raw.items()}
        # A dispute or revocation must not be masked by another missing observer.
        for name, row in reports.items():
            require(row["iat"] >= ctx["issued"])
            require(row.get("disputed") is False and row.get("revoked") is False)
            if name in OBSERVED_FIELDS:
                expected = {field: getattr(self.pins, field) for field in OBSERVED_FIELDS[name]}
                # Compare the exact signed subset, including JSON types. A
                # contradiction must not be hidden by another unavailable source.
                require(canonical(row.get("observed")) == canonical(expected))
        roots = channel_commitments(self.pins, reports)
        if "roots" in state:
            require(all(state["roots"][name] == value for name, value in roots.items()))
        if set(reports) != OBSERVERS:
            raise Incomplete()
        for name in ("history", "github", "vps"):
            row = reports[name]
            flags(row, "identity_link", "uninterrupted", "independent_source")
            stamp = row.get("anchored_at")
            require(type(stamp) is int and 0 < stamp < self.pins.original_cutoff)
        flags(reports["history"], "original_account_match", "protected_provenance")
        flags(reports["dns"], "challenge_matched")
        flags(reports["github"], "challenge_matched", "repository_match")
        flags(reports["vps"], "challenge_matched", "installation_match", "guarded_release",
              "guarded_fallback", "primary_loss_rehearsed", "worker_guards", "audit_ready")
        account = reports["account"]
        flags(account, "original_active", "single_operator", "held", "admin_denied",
              "no_conflicting_history", "reset_blocked", "unbound", "custody_independent",
              "policy_approved", "rate_allowed")
        if ctx["operation"] in ("start", "commit"):
            flags(account, "fresh_password")
            device = reports["passkey"]
            flags(device, "user_verified", "origin_verified", "challenge_matched", "proof_only")
            require(opaque(device.get("credential")))
            if ctx["operation"] == "commit":
                require(device["credential"] == state["device"])
                require(ctx["session"] != state["session"])
                require(min(account["auth_time"], device["auth_time"]) >= state["confirmed"] + WAIT)
        return reports, now

    def _advance(self, state, ctx, reports, now):
        action = ctx["operation"]
        result = state.copy()
        if action == "cancel":
            flags(reports["account"], "cancel_authorized")
            result.update(phase="cancelled")
        elif action == "start":
            result.update(phase="notifying", case=ctx["case"], device=reports["passkey"]["credential"],
                          roots=channel_commitments(self.pins, reports),
                          session=ctx["session"], requested=now)
        elif action == "commit":
            require(state["confirmed"] + WAIT <= now < state["confirmed"] + EXPIRY)
            result.update(phase="pending", committed=now)
        else:
            before = action == "delivered"
            threshold = state["requested" if before else "committed"]
            dates = []
            for name in CHANNELS:
                row = reports[name]
                flags(row, "delivered")
                require(row.get("notice") == state["notice"])
                require(state["delivery"][name] == delivery_commitment(
                    self.scope, row["destination"], "start" if before else "commit", row.get("delivery_ref")))
                when = row.get("delivered_at")
                require(type(when) is int and threshold <= when <= row["iat"] <= now)
                dates.append(when)
            if before:
                require(now < max(dates) + EXPIRY)
                result.update(phase="waiting", confirmed=max(dates))
            else:
                flags(reports["account"], "challenges_revoked", "reset_links_revoked",
                      "restricted_session_ended", "permissions_unchanged")
                result.update(phase="bound")
        return result

    def _record(self, db, old, new, ctx, outcome, deadline, evidence):
        # Reserve externally before local publication. A successful reservation
        # followed by local rollback leaves a version gap, never a reusable proof.
        seq = old["seq"] + 1
        now = int(time.time())
        require(old["at"] <= now < deadline)
        action = ctx["operation"]
        new.update(seq=seq, at=now)
        if outcome == "accepted" and action in ("start", "commit"):
            # Delivery evidence cannot predate the decision that queued the notice.
            new["requested" if action == "start" else "committed"] = now
            if action == "commit":
                new["initial_notice"] = [old["notice_seq"], old["notice"]]
        event = digest([AUD+":decision", ctx, evidence, outcome, new])
        new["previous"] = event
        if outcome == "accepted" and action in ("start", "commit"):
            new.update(notice=event, notice_seq=seq)
        request = dict(scope=self.scope, anchor=self.seals.identity, seq=seq, old=digest(old), new=digest(new),
                       event=event, nonce=secrets.token_hex(32), expires=deadline)
        signature = self.signer.sign(canonical([AUD+":decision", request]).encode())
        proof = self.reserve(request.copy(), signature)
        receipt = signed_claim(proof, self.keys["witness"], "witness", AUD+":reserve",
                               request, int(time.time()))
        flags(receipt, "reserved", "not_suspended")
        require(receipt["iat"] >= now and receipt["exp"] <= deadline)
        require(self.seals.confirm(seq, receipt["seal_id"], fingerprint(request, signature)) is True)
        db.execute("INSERT INTO decisions VALUES (?,?,?,?,?,?,?)",
                   (seq, now, action, outcome, event, signature, digest(proof)))
        db.execute("UPDATE ceremony SET state=? WHERE singleton=1", (canonical(new),))
        if outcome == "accepted" and action in ("start", "commit"):
            db.executemany("INSERT INTO outbox VALUES (?,?,?)", [
                (seq, target, action) for target in (self.pins.primary, self.pins.alternate)])
            if action == "commit":
                db.execute("INSERT INTO first_contact VALUES (1,?,?,0)", (self.pins.primary, seq))
        if outcome == "accepted" and action == "reconcile":
            changed = db.execute("UPDATE first_contact SET reconciled=1 WHERE singleton=1 "
                                 "AND seq=? AND destination=? AND reconciled=0",
                                 (old["notice_seq"], self.pins.primary))
            require(changed.rowcount == 1)
        require(now <= int(time.time()) < min(deadline, receipt["exp"]))

    def _check_projection(self, db, state):
        # A partial restore must not look like a new case or hide committed work.
        seq = state["seq"]
        require(type(seq) is int and seq >= 0)
        count, low, high = db.execute("SELECT count(*),min(seq),max(seq) FROM decisions").fetchone()
        require(count == seq and (seq == 0 or (low, high) == (1, seq)))
        if seq:
            latest, = db.execute("SELECT digest FROM decisions WHERE seq=?", (seq,)).fetchone()
            require(latest == state["previous"])
        refs = db.execute("SELECT destination,seq,reconciled FROM first_contact").fetchall()
        if state["phase"] == "pending":
            require(refs == [(self.pins.primary, state["notice_seq"], 0)])
        else:
            require(not refs)
        # Pending contacts still need the first pair. Reject extra rows too,
        # including notices erroneously attached to deferred decisions.
        expected = []
        if state["phase"] == "pending":
            first_seq, first_digest = state["initial_notice"]
            require(first_seq < state["notice_seq"])
            expected.append((first_seq, "start", state["requested"], first_digest))
            expected.append((state["notice_seq"], "commit", state["committed"], state["notice"]))
        elif state["phase"] != "new":
            expected.append((state["notice_seq"], "start", state["requested"], state["notice"]))
        decisions = db.execute(
            "SELECT seq,operation,at,digest FROM decisions WHERE outcome='accepted' "
            "AND operation IN ('start','commit') ORDER BY seq LIMIT 3").fetchall()
        require(decisions == expected)
        destinations = sorted((self.pins.primary, self.pins.alternate))
        rows = db.execute("SELECT seq,purpose,destination FROM outbox ORDER BY seq,destination LIMIT 5").fetchall()
        require(rows == [(number, purpose, target) for number, purpose, _, _ in expected for target in destinations])

    def _handoff(self, db, state, ctx, references, deadline):
        # The decision is already durable. Never reconstruct or resend a lost batch.
        db.execute("BEGIN IMMEDIATE")
        saved = db.execute("SELECT pins,state FROM ceremony WHERE singleton=1").fetchone()
        require(saved == (self.scope, canonical(state)))
        self._check_projection(db, state)
        now = int(time.time())
        require(state["at"] <= now < deadline)
        check = dict(ctx, operation="dispatch", purpose=ctx["operation"], notice=state["notice"],
                     head=digest(state), issued=now, nonce=secrets.token_hex(32))
        reports, checked = self._observe(check, state)
        flags(reports["account"], "dispatch_authorized", "current_unsuspended_head")
        expires = min(deadline, *(min(row["exp"], row["auth_time"] + 300) for row in reports.values()))
        require(checked <= int(time.time()) < expires)
        batch = tuple(Notice(getattr(self.pins, name), ctx["operation"], state["notice"],
                             references[name]) for name in CHANNELS)
        require(self.handoff(batch, expires) is True)
        require(checked <= int(time.time()) < expires)

    def process(self, action, session, source):
        """Trusted broker only. Results are states, never authorization receipts."""
        require(action in {*STEPS.values(), "cancel"} and opaque(session) and opaque(source))
        try:
            with closing(sqlite3.connect(self.db, uri=True, timeout=2)) as db, db:
                db.execute("PRAGMA synchronous=FULL")
                db.execute("PRAGMA foreign_keys=ON")
                db.execute("BEGIN IMMEDIATE")
                scope, data = db.execute("SELECT pins,state FROM ceremony WHERE singleton=1").fetchone()
                require(scope == self.scope)
                old = json.loads(data)
                require(old["phase"] in STEPS)
                self._check_projection(db, old)
                require(action == STEPS[old["phase"]] or action == "cancel")
                now = int(time.time())
                require(old["at"] <= now)
                ctx = dict(scope=scope, case=old.get("case") or secrets.token_hex(32),
                           operation=action, session=session, source=source, issued=now,
                           nonce=secrets.token_hex(32), seq=old["seq"]+1, previous=old["previous"])
                deadline, evidence = now + 120, None
                try:
                    if action == "commit":
                        require(now < old["confirmed"] + EXPIRY)
                    reports, checked = self._observe(ctx, old)
                    evidence = digest(reports)
                    if action == "commit":
                        deadline = min(deadline, old["confirmed"] + EXPIRY)
                    new = self._advance(old, ctx, reports, checked)
                    deadline = min(deadline, *(min(r["exp"], r["auth_time"]+300) for r in reports.values()))
                    outcome = "accepted"
                except Incomplete:
                    new = dict(old, failures=old["failures"]+1)
                    outcome = "deferred"
                    if new["failures"] >= 5:
                        new.update(phase="locked")
                except (Frozen, jwt.PyJWTError, TypeError, KeyError, ValueError):
                    new, outcome = dict(old, phase="frozen"), "rejected"
                    deadline = now + 120
                references = None
                if outcome == "accepted" and action in ("start", "commit"):
                    references = {name: secrets.token_hex(32) for name in CHANNELS}
                    require(len(set(references.values())) == len(CHANNELS))
                    new["delivery"] = {name: delivery_commitment(
                        self.scope, getattr(self.pins, name), action, references[name]) for name in CHANNELS}
                self._record(db, old, new, ctx, outcome, deadline, evidence)
                if references:
                    db.commit()
                    self._handoff(db, new, ctx, references, deadline)
                result = new["phase"] if outcome != "deferred" or new["phase"] == "locked" else "deferred"
            return result
        except Exception:
            raise Frozen("Custody reconciliation required.") from None
