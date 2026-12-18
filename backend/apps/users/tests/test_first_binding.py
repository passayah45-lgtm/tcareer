"""No network, web app, real credentials or account records."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from datetime import datetime
import importlib
import json
from pathlib import Path
import secrets
import sqlite3
from threading import Barrier
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def ref():
    return secrets.token_hex(32)


class Lab:
    def __init__(self, path, module):
        self.g = module
        self.path = path
        self.now = int(time.time())
        self.pins = module.Pins(
            subject=ref(), installation=ref(), repository=ref(), controller=ref(),
            historical_record=ref(), primary=ref(), alternate=ref(), credential_version=3,
            original_cutoff=self.now-100, release=ref(), fallback=ref(),
            policy=module.POLICY, origin="https://tcareerjobs.com",
        )
        self.signer = Ed25519PrivateKey.generate()
        self.keys = {name: Ed25519PrivateKey.generate() for name in module.OBSERVERS | {"witness"}}
        self.device, self.session, self.source = ref(), ref(), ref()
        self.roots = {"primary": ref(), "alternate": ref()}
        self.override, self.missing = {}, set()
        self.receipts = {}
        self.service = self.build()
        self.remote = path.with_name("witness.db")
        with closing(sqlite3.connect(self.remote)) as db, db:
            db.executescript(module.WITNESS_SCHEMA)
            db.execute("INSERT INTO watermark VALUES (?,0,?,0)",
                       (self.service.scope, module.digest(module.initial_state())))
        self.witness = module.Witness(self.remote, self.service.scope,
                                      self.signer.public_key(), self.keys["witness"])
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript(module.SCHEMA)
            db.execute("INSERT INTO ceremony VALUES (1,?,?)",
                       (self.service.scope, module.canonical(module.initial_state())))

    def build(self):
        return self.g.FirstBinding(self.pins, self.path, self.signer,
                                   {name: k.public_key() for name, k in self.keys.items()},
                                   self.collect, self.reserve)

    def query(self, sql):
        with closing(sqlite3.connect(self.path)) as db, db:
            return db.execute(sql).fetchall()

    def signed(self, name, context, values):
        claims = dict(iss=name, context=context, verified=True, disputed=False, revoked=False,
                      aud=self.g.AUD+(":reserve" if name == "witness" else ":evidence"),
                      auth_time=self.now, iat=self.now, exp=self.now+90)
        claims.update(values)
        claims.update(self.override.get(name, {}))
        return jwt.encode(claims, self.keys[name], algorithm="EdDSA")

    @property
    def seq(self):
        with closing(sqlite3.connect(self.remote)) as db:
            return db.execute("SELECT seq FROM watermark").fetchone()[0]

    def reserve(self, request, signature):
        return self.witness.reserve(request, signature)

    def collect(self, ctx):
        history = dict(identity_link=True, uninterrupted=True, independent_source=True,
                       anchored_at=self.pins.original_cutoff-1)
        reports = {
            "history": dict(history, original_account_match=True, protected_provenance=True),
            "dns": dict(challenge_matched=True),
            "github": dict(history, challenge_matched=True, repository_match=True),
            "vps": dict(history, challenge_matched=True, installation_match=True, guarded_release=True,
                        guarded_fallback=True, primary_loss_rehearsed=True, worker_guards=True, audit_ready=True),
            "account": dict(original_active=True, single_operator=True, held=True, admin_denied=True,
                            no_conflicting_history=True, reset_blocked=True, unbound=True,
                            custody_independent=True, policy_approved=True, rate_allowed=True,
                            fresh_password=True, challenges_revoked=True, reset_links_revoked=True,
                            restricted_session_ended=True, permissions_unchanged=True, cancel_authorized=True),
            "passkey": dict(user_verified=True, origin_verified=True, challenge_matched=True,
                            proof_only=True, credential=self.device),
        }
        for name in self.roots:
            reports[name] = dict(destination=getattr(self.pins, name), contact_verified=True,
                                 independent_recovery=True, recovery_root=self.roots[name],
                                 pre_established=True, delivered=True, notice=self.receipts.get("notice"),
                                 delivered_at=self.now)
        self.last = {name: self.signed(name, ctx, v) for name, v in reports.items() if name not in self.missing}
        return self.last.copy()

    def run(self, action):
        result = self.service.process(action, self.session, self.source)
        if result in ("notifying", "pending"):
            self.receipts = json.loads(self.query("SELECT state FROM ceremony")[0][0])
        return result

    def wait(self):
        assert self.run("start") == "notifying"
        self.now += 120
        self.override["primary"] = {"delivered_at": self.now-60}
        assert self.run("delivered") == "waiting"
        self.override.clear()
        self.now += self.g.WAIT
        self.session = ref()


@pytest.fixture
def lab(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[4] / "tools/security"))
    module = importlib.import_module("first_binding")
    path = (tmp_path / "synthetic.db").resolve()
    path.touch()
    fixture = Lab(path, module)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromtimestamp(fixture.now, tz)

    monkeypatch.setattr(jwt.api_jwt, "datetime", Clock)
    monkeypatch.setattr(time, "time", lambda: fixture.now)
    return fixture


def test_binding_needs_both_post_commit_notices_and_external_receipt(lab):
    lab.wait()
    assert lab.run("commit") == "pending"
    assert lab.query("SELECT reconciled FROM first_contact") == [(0,)]
    assert lab.query("SELECT count(*) FROM outbox") == [(4,)]
    lab.missing.add("alternate")
    assert lab.run("reconcile") == "deferred"
    assert lab.query("SELECT reconciled FROM first_contact") == [(0,)]
    lab.missing.clear()
    assert lab.run("reconcile") == "bound"
    assert lab.query("SELECT destination, reconciled FROM first_contact") == [(lab.pins.primary, 1)]
    assert lab.seq == 5
    assert lab.query("SELECT count(*) FROM decisions") == [(5,)]
    for operation in ("commit", "start", "reconcile"):
        with pytest.raises(lab.g.Frozen):
            lab.run(operation)
    assert lab.seq == 5


@pytest.mark.parametrize("name,field,value", [
    ("account", "held", False), ("account", "admin_denied", False),
    ("account", "original_active", False), ("account", "single_operator", False),
    ("account", "no_conflicting_history", False), ("account", "fresh_password", False),
    ("account", "custody_independent", False), ("account", "policy_approved", False),
    ("account", "unbound", False), ("account", "rate_allowed", False),
    ("history", "protected_provenance", False), ("history", "anchored_at", 9999999999),
    ("history", "identity_link", False), ("history", "original_account_match", False),
    ("github", "uninterrupted", False), ("github", "repository_match", False),
    ("vps", "guarded_fallback", False), ("vps", "primary_loss_rehearsed", False),
    ("vps", "worker_guards", False), ("dns", "challenge_matched", False),
    ("alternate", "pre_established", False), ("primary", "destination", "wrong"),
    ("alternate", "independent_recovery", False), ("primary", "disputed", True),
    ("passkey", "user_verified", 1), ("passkey", "origin_verified", False),
    ("passkey", "proof_only", False), ("account", "aud", "tcareer:held-enrollment:v1"),
    ("account", "context", {"scope": "different"}), ("account", "revoked", True),
])
def test_reject_unsafe_signed_claim(lab, name, field, value):
    lab.override[name] = {field: value}
    assert lab.run("start") == "frozen"
    assert not lab.query("SELECT * FROM first_contact")
    assert not lab.query("SELECT * FROM outbox")


@pytest.mark.parametrize("fault", ["too_early", "expired", "same_session", "changed_key",
                                   "revoked", "stale_auth", "changed_mail_route"])
def test_delayed_commit_rechecks(lab, fault):
    old = lab.session
    lab.wait()
    if fault == "too_early":
        lab.now -= 1  # 48 hours after the first notice is not enough.
    if fault == "expired":
        lab.now += lab.g.EXPIRY - lab.g.WAIT
    if fault == "same_session":
        lab.session = old
    if fault == "changed_key":
        lab.device = ref()
    if fault == "revoked":
        lab.override["account"] = {"revoked": True}
    if fault == "stale_auth":
        lab.override["account"] = {"auth_time": lab.now-1}
    if fault == "changed_mail_route":
        lab.roots["alternate"] = ref()
    assert lab.run("commit") == "frozen"
    assert not lab.query("SELECT * FROM first_contact")


def test_shared_mail_recovery_is_not_independence(lab):
    lab.roots["alternate"] = lab.roots["primary"]
    assert lab.run("start") == "frozen"


def test_missing_proofs_lock_only_ceremony(lab):
    lab.missing.add("history")
    assert [lab.run("start") for _ in range(5)] == ["deferred"]*4 + ["locked"]
    lab.missing.clear()
    with pytest.raises(lab.g.Frozen):
        lab.run("start")
    assert not lab.query("SELECT * FROM first_contact")


def test_cancel_is_final(lab):
    lab.wait()
    assert lab.run("cancel") == "cancelled"
    with pytest.raises(lab.g.Frozen):
        lab.run("commit")


def test_dispute_takes_priority_over_missing_proof(lab):
    lab.wait()
    lab.missing.add("github")
    lab.override["alternate"] = {"disputed": True}
    assert lab.run("commit") == "frozen"


def test_missing_notice_does_not_change_correlated_receipt(lab):
    assert lab.run("start") == "notifying"
    lab.missing.add("alternate")
    assert lab.run("delivered") == "deferred"
    lab.missing.clear()
    assert lab.run("delivered") == "waiting"


@pytest.mark.parametrize("operation", ["delivered", "reconcile"])
def test_delivery_failure_blocks_use(lab, operation):
    if operation == "delivered":
        assert lab.run("start") == "notifying"
    else:
        lab.wait()
        assert lab.run("commit") == "pending"
    lab.override["alternate"] = {"delivered": False}
    assert lab.run(operation) == "frozen"
    assert not lab.query("SELECT * FROM first_contact WHERE reconciled=1")


def test_evidence_replay_after_deferral(lab):
    lab.missing.add("history")
    assert lab.run("start") == "deferred"
    captured = lab.last.copy()
    lab.service.collect = lambda ctx: captured
    assert lab.run("start") == "frozen"


def test_policy_or_key_substitution(lab):
    original = lab.pins
    lab.pins = replace(original, policy=ref())
    with pytest.raises(lab.g.Frozen):
        lab.build()
    lab.pins = original
    lab.keys["history"] = lab.keys["github"]
    with pytest.raises(lab.g.Frozen):
        lab.build()
    lab.keys["history"] = Ed25519PrivateKey.generate()
    lab.service = lab.build()
    with pytest.raises(lab.g.Frozen):
        lab.run("start")


def test_concurrent_commits(lab):
    lab.wait()
    gate = Barrier(2)

    def submit():
        gate.wait()
        try:
            return lab.run("commit")
        except lab.g.Frozen:
            return "refused"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: submit(), range(2))) == ["pending", "refused"]
    assert lab.query("SELECT count(*) FROM first_contact") == [(1,)]
    assert lab.seq == 3


def test_restore_does_not_revive_case(lab):
    lab.wait()
    backup = lab.path.read_bytes()
    assert lab.run("commit") == "pending"
    lab.path.write_bytes(backup)
    with pytest.raises(lab.g.Frozen):
        lab.run("commit")
    assert not lab.query("SELECT * FROM first_contact")


def test_commit_failure_after_reservation_never_reissues(lab):
    lab.wait()
    lab.query("CREATE TRIGGER fail BEFORE INSERT ON first_contact BEGIN SELECT RAISE(ABORT,'failed'); END")
    with pytest.raises(lab.g.Frozen):
        lab.run("commit")
    assert lab.query("SELECT count(*) FROM decisions") == [(2,)]
    assert lab.query("SELECT count(*) FROM outbox") == [(2,)]
    lab.query("DROP TRIGGER fail")
    with pytest.raises(lab.g.Frozen):
        lab.run("commit")
    assert lab.seq == 3
    assert not lab.query("SELECT * FROM first_contact")


@pytest.mark.parametrize("fault", ["suspended", "lost_history", "bad_sequence", "corrupt_signature"])
def test_witness_rejects_uncertain_custody(lab, fault):
    lab.wait()
    statements = {
        "suspended": "UPDATE watermark SET suspended=1",
        "lost_history": "DELETE FROM reservations WHERE seq=1",
        "bad_sequence": "UPDATE watermark SET seq=1",
        "corrupt_signature": "UPDATE reservations SET signature=zeroblob(64) WHERE seq=2",
    }
    with closing(sqlite3.connect(lab.remote)) as db, db:
        db.execute(statements[fault])
    with pytest.raises(lab.g.Frozen):
        lab.run("commit")
    assert not lab.query("SELECT * FROM first_contact")


def test_witness_does_not_accept_request_selected_replacement_key(lab):
    lab.service.signer = Ed25519PrivateKey.generate()
    with pytest.raises(lab.g.Frozen):
        lab.run("start")
    assert lab.seq == 0
    assert not lab.query("SELECT * FROM decisions")


def test_lost_witness_reply_freezes_retries(lab):
    def drop(request, signature):
        lab.reserve(request, signature)
        raise ConnectionError()

    lab.service.reserve = drop
    with pytest.raises(lab.g.Frozen):
        lab.run("start")
    assert lab.seq == 1
    assert not lab.query("SELECT * FROM outbox")
    lab.service.reserve = lab.reserve
    with pytest.raises(lab.g.Frozen):
        lab.run("start")


def test_stale_signed_witness_reply_is_not_confirmation(lab):
    with closing(sqlite3.connect(lab.remote)) as db:
        assert not db.execute("SELECT * FROM reservations").fetchall()
    saved = []

    def replay(request, signature):
        if not saved:
            saved.append(lab.reserve(request, signature))
        return saved[0]

    lab.service.reserve = replay
    assert lab.run("start") == "notifying"
    with pytest.raises(lab.g.Frozen):
        lab.run("delivered")
    assert lab.seq == 1


def test_terminal_status_cannot_be_issued_on_missing_post_commit_guard(lab):
    lab.wait()
    assert lab.run("commit") == "pending"
    lab.override["account"] = {"permissions_unchanged": False}
    assert lab.run("reconcile") == "frozen"
    assert lab.query("SELECT reconciled FROM first_contact") == [(0,)]


@pytest.mark.parametrize("fault", ["decision", "destination", "notice"])
def test_incomplete_local_restore_denied_before_reconciliation(lab, fault):
    lab.wait()
    assert lab.run("commit") == "pending"
    if fault == "decision":
        lab.query("DELETE FROM decisions WHERE seq=2")
    elif fault == "destination":
        lab.query("UPDATE first_contact SET destination='substituted'")
    else:
        lab.query("DELETE FROM outbox WHERE seq=3")
    with pytest.raises(lab.g.Frozen):
        lab.run("reconcile")
    assert lab.seq == 3
    assert lab.query("SELECT reconciled FROM first_contact") == [(0,)]


def test_expired_proof_cannot_start_case(lab):
    lab.override["history"] = {"iat": lab.now - 130, "exp": lab.now - 10}
    assert lab.run("start") == "frozen"
    assert not lab.query("SELECT * FROM outbox")
