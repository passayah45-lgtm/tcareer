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


class ReleaseFixture:
    """In-memory transport only. Simulate immutable tags that stay spent after deletion."""

    def __init__(self):
        self.api = importlib.import_module("release_seal")
        self.root = self.api.ReleasePin("synthetic/tcareer-recovery-checkpoints", 9001, 1001, True, "custody-root-v1",
                                       1, "a"*40, "manifest.json", ref())
        self.repo = dict(full_name=self.root.repository, id=9001, owner={"id": 1001},
                         private=True, visibility="private", fork=False, disabled=False, archived=False)
        asset = dict(name=self.root.asset_name, state="uploaded", digest="sha256:"+self.root.asset_digest)
        self.rows = {1: dict(id=1, tag_name=self.root.tag, draft=False, immutable=True,
                             published_at="2026-01-01T12:00:00Z", assets=[asset])}
        self.spent = {self.root.tag}
        self.ref_sha = self.root.commit
        self.enabled = True
        self.actions_enabled = False
        self.payloads = []
        self.writes = 0
        self.fail_after_publish = False
        self.number = 1

    def request(self, method, path, payload=None, *, upload=False):
        assert path.startswith(self.root.path)
        suffix = path[len(self.root.path):]
        if method == "GET":
            if not suffix:
                return self.repo
            if suffix == "/immutable-releases":
                return {"enabled": self.enabled}
            if suffix == "/actions/permissions":
                return {"enabled": self.actions_enabled}
            tag = suffix.split("/")[-1]
            if suffix == "/releases/" + tag and tag.isdigit():
                return self.rows[int(tag)]
            if suffix.startswith("/git/ref/tags/"):
                return {"ref": "refs/tags/"+tag, "object": {"type": "commit", "sha": self.ref_sha}}
            assert suffix.startswith("/releases/tags/")
            return next(r for r in self.rows.values() if r["tag_name"] == tag and not r["draft"])
        self.writes += 1
        if method == "POST" and suffix == "/releases":
            row = json.loads(payload)
            assert row["draft"] and row["target_commitish"] == self.root.commit
            self.number += 1
            row.update(id=self.number, assets=[])
            self.rows[self.number] = row
            return row
        row = self.rows[int(suffix.split("/")[2])]
        assert row["draft"]
        if upload:
            assert method == "POST" and suffix.endswith("/assets?name=checkpoint.sha256")
            self.payloads.append(payload)
            asset = dict(id=self.number, size=len(payload), name="checkpoint.sha256", state="uploaded",
                         digest="sha256:"+self.api.sha(payload))
            row["assets"].append(asset)
            return asset
        assert method == "PATCH" and json.loads(payload)["draft"] is False
        if row["tag_name"] in self.spent:
            raise RuntimeError("tag spent")
        self.spent.add(row["tag_name"])
        row.update(draft=False, immutable=self.enabled, published_at="2026-02-01T12:00:00Z")
        if self.fail_after_publish:
            raise TimeoutError()
        return row

    def store(self):
        return self.api.PrivateSeals(self, self.root)


class Lab:
    def __init__(self, path, module):
        self.g = module
        self.path = path
        self.now = int(time.time())
        self.pins = module.Pins(
            subject=ref(), installation=ref(), repository=ref(), controller=ref(),
            historical_record=ref(), login_mailbox=ref(), primary=ref(), alternate=ref(), credential_version=3,
            original_cutoff=self.now-100, release=ref(), fallback=ref(),
            policy=module.POLICY, origin="https://tcareerjobs.com",
        )
        self.signer = Ed25519PrivateKey.generate()
        self.keys = {name: Ed25519PrivateKey.generate() for name in module.OBSERVERS | {"witness"}}
        self.device, self.session, self.source = ref(), ref(), ref()
        pins = self.pins
        self.observed = {
            "history": dict(subject=pins.subject, installation=pins.installation, repository=pins.repository,
                            controller=pins.controller, historical_record=pins.historical_record),
            "github": dict(repository=pins.repository, controller=pins.controller),
            "vps": dict(installation=pins.installation, controller=pins.controller,
                        release=pins.release, fallback=pins.fallback),
            "account": dict(subject=pins.subject, installation=pins.installation,
                            credential_version=pins.credential_version, login_mailbox=pins.login_mailbox),
            "dns": dict(origin=pins.origin),
            "passkey": dict(origin=pins.origin),
        }
        self.roots = {"primary": ref(), "alternate": ref()}
        self.override, self.missing = {}, set()
        self.receipts = {}
        self.releases = ReleaseFixture()
        self.batches = []
        self.service = self.build()
        self.remote = path.with_name("witness.db")
        with closing(sqlite3.connect(self.remote)) as db, db:
            db.executescript(module.WITNESS_SCHEMA)
            db.execute("INSERT INTO watermark VALUES (?,0,?,0)",
                       (self.service.scope, module.digest(module.initial_state())))
        self.witness = module.Witness(self.remote, self.service.scope,
                                      self.signer.public_key(), self.keys["witness"], self.releases.store())
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript(module.SCHEMA)
            db.execute("INSERT INTO ceremony VALUES (1,?,?)",
                       (self.service.scope, module.canonical(module.initial_state())))

    def build(self):
        return self.g.FirstBinding(self.pins, self.path, self.signer,
                                   {name: k.public_key() for name, k in self.keys.items()},
                                   self.collect, self.reserve, self.releases.store(), handoff=self.relay)

    def relay(self, notices, expires):
        assert self.now < expires and len(notices) == 2
        self.batches.append(notices)
        return True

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
                            dispatch_authorized=True, current_unsuspended_head=True,
                            fresh_password=True, challenges_revoked=True, reset_links_revoked=True,
                            restricted_session_ended=True, permissions_unchanged=True, cancel_authorized=True),
            "passkey": dict(user_verified=True, origin_verified=True, challenge_matched=True,
                            proof_only=True, credential=self.device),
        }
        for name, observed in self.observed.items():
            reports[name]["observed"] = observed
        for name in self.roots:
            destination = getattr(self.pins, name)
            reference = next((n.delivery_ref for n in self.batches[-1] if n.destination == destination),
                             None) if self.batches else None
            reports[name] = dict(destination=destination, contact_verified=True, delivery_ref=reference,
                                 independent_recovery=True, recovery_root=self.roots[name],
                                 dependencies_complete=True, recovery_dependencies=[self.roots[name]],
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


def test_handoff_committed_pairs_only_and_no_plaintext_references(lab):
    def relay(notices, expires):
        seq = lab.seq
        assert lab.query("SELECT max(seq) FROM decisions") == [(seq,)]
        assert lab.query("SELECT count(*) FROM outbox") == [(2 if seq == 1 else 4,)]
        return lab.relay(notices, expires)

    lab.service.handoff = relay
    lab.wait()
    assert lab.run("commit") == "pending"
    assert len(lab.batches) == 2
    notices = [n for batch in lab.batches for n in batch]
    assert [n.purpose for n in notices] == ["start", "start", "commit", "commit"]
    assert len({n.deduplication_key for n in notices}) == 4
    assert len({n.delivery_ref for n in notices}) == 4
    for notice in notices:
        assert notice.delivery_ref not in repr(notice)
        assert all(notice.delivery_ref.encode() not in db.read_bytes() for db in (lab.path, lab.remote))
    assert lab.query("SELECT reconciled FROM first_contact") == [(0,)]
    assert lab.run("reconcile") == "bound"


@pytest.mark.parametrize("fault", ["missing", "suspended", "revoked", "changed_route", "expired"])
def test_recheck_before_relay(lab, fault):
    def collect(ctx):
        if ctx["operation"] == "dispatch":
            if fault == "missing":
                lab.missing.add("primary")
            if fault == "suspended":
                lab.override["account"] = {"current_unsuspended_head": False}
            if fault == "revoked":
                lab.override["account"] = {"revoked": True}
            if fault == "changed_route":
                lab.roots["alternate"] = ref()
            if fault == "expired":
                lab.now += 91
        return lab.collect(ctx)

    lab.service.collect = collect
    with pytest.raises(lab.g.Frozen):
        lab.run("start")
    assert not lab.batches
    assert lab.seq == 1
    with pytest.raises(lab.g.Frozen):
        lab.run("start")


@pytest.mark.parametrize("fault", ["lost_reply", "not_accepted"])
def test_relay_uncertainty_never_resends(lab, fault):
    def uncertain(notices, expires):
        lab.relay(notices, expires)
        if fault == "lost_reply":
            raise TimeoutError("private transport details")
        return False

    lab.service.handoff = uncertain
    with pytest.raises(lab.g.Frozen) as blocked:
        lab.run("start")
    assert "private transport" not in str(blocked.value)
    lab.service = lab.build()
    with pytest.raises(lab.g.Frozen):
        lab.run("start")
    assert len(lab.batches) == lab.seq == 1
    assert not lab.query("SELECT * FROM first_contact")


@pytest.mark.parametrize("fault", ["swapped", "missing", "prior", "unrelated"])
def test_signed_delivery_needs_exact_relay_reference(lab, fault):
    lab.wait()
    assert lab.run("commit") == "pending"
    wrong = {"swapped": lab.batches[1][1].delivery_ref, "missing": None,
             "prior": lab.batches[0][0].delivery_ref, "unrelated": ref()}
    lab.override["primary"] = {"delivery_ref": wrong[fault]}
    assert lab.run("reconcile") == "frozen"
    assert lab.query("SELECT reconciled FROM first_contact") == [(0,)]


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


@pytest.mark.parametrize("name,field", [
    ("history", "subject"), ("history", "historical_record"), ("history", "repository"),
    ("history", "installation"), ("history", "controller"),
    ("github", "repository"), ("github", "controller"),
    ("vps", "installation"), ("vps", "controller"), ("vps", "release"), ("vps", "fallback"),
    ("account", "subject"), ("account", "installation"), ("account", "credential_version"),
    ("account", "login_mailbox"),
    ("passkey", "origin"), ("dns", "origin"),
])
def test_signed_positive_flags_cannot_replace_matching_observations(lab, name, field):
    # Even when the other signatures are valid, and another source is offline.
    lab.missing.add("alternate")
    lab.observed[name][field] = ref()
    assert lab.run("start") == "frozen"
    assert not lab.batches and not lab.query("SELECT * FROM outbox")
    assert not lab.query("SELECT * FROM first_contact")


@pytest.mark.parametrize("fault", ["missing", "extra", "type", "different_release"])
def test_recheck_observed_scope_at_commit(lab, fault):
    lab.wait()
    if fault == "missing":
        del lab.observed["github"]["controller"]
    elif fault == "extra":
        lab.observed["history"]["unrequested"] = ref()
    elif fault == "type":
        lab.observed["account"]["credential_version"] = float(lab.pins.credential_version)
    else:
        lab.observed["vps"]["release"] = lab.pins.fallback
    assert lab.run("commit") == "frozen"
    assert len(lab.batches) == 1
    assert not lab.query("SELECT * FROM first_contact")


def test_drift_after_decision_stops_relay(lab):
    def collect(ctx):
        if ctx["operation"] == "dispatch":
            lab.observed["github"]["repository"] = ref()
        return lab.collect(ctx)

    lab.service.collect = collect
    with pytest.raises(lab.g.Frozen):
        lab.run("start")
    assert lab.seq == 1 and not lab.batches
    assert not lab.query("SELECT * FROM first_contact")


def test_shared_mail_recovery_is_not_independence(lab):
    lab.roots["alternate"] = lab.roots["primary"]
    assert lab.run("start") == "frozen"


@pytest.mark.parametrize("name", ["primary", "alternate"])
def test_no_notice_to_login_mailbox(lab, name):
    with pytest.raises(lab.g.Frozen):
        replace(lab.pins, **{name: lab.pins.login_mailbox}).validate()


@pytest.mark.parametrize("fault", ["old_login", "other_inbox", "shared", "duplicate", "unknown",
                                   "omitted_root", "oversize", "unconfirmed", "malformed"])
def test_indirect_mail_dependencies_block_before_notice(lab, fault):
    root, shared = lab.roots["primary"], ref()
    lab.override["alternate"] = {"recovery_dependencies": [lab.roots["alternate"], shared]}
    deps = {
        "old_login": [root, lab.pins.login_mailbox], "other_inbox": [root, lab.pins.alternate],
        "shared": [root, shared], "duplicate": [root, root], "unknown": None,
        "omitted_root": [ref()], "oversize": [root] + [ref() for _ in range(32)],
        "unconfirmed": [root], "malformed": [root, "not-a-reference"],
    }
    lab.override["primary"] = dict(recovery_dependencies=deps[fault],
                                   dependencies_complete=fault != "unconfirmed")
    assert lab.run("start") == "frozen"
    assert not lab.batches and not lab.query("SELECT * FROM outbox")


def test_route_change_during_wait_cannot_hide_behind_missing_proof(lab):
    lab.wait()
    lab.missing.add("alternate")
    lab.override["primary"] = {"recovery_dependencies": [lab.roots["primary"], ref()]}
    assert lab.run("commit") == "frozen"
    assert len(lab.batches) == 1 and not lab.query("SELECT * FROM first_contact")


def test_dependency_order_does_not_affect_receipts(lab):
    deps = [lab.roots["primary"], ref()]
    lab.override["primary"] = {"recovery_dependencies": deps}
    assert lab.run("start") == "notifying"
    deps.reverse()
    assert lab.run("delivered") == "waiting"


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
    assert len(lab.batches) == 2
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


@pytest.mark.parametrize("fault", [
    "DELETE FROM outbox WHERE seq=1",
    "UPDATE outbox SET purpose='commit' WHERE seq=1",
    "INSERT INTO outbox VALUES (2,'other','start')",
    "INSERT INTO outbox VALUES (3,'other','unused')",
    "UPDATE decisions SET digest='different' WHERE seq=1",
    "UPDATE decisions SET at=at-1 WHERE seq=1",
    "UPDATE decisions SET operation='delivered' WHERE seq=3",
])
def test_reconcile_requires_exact_notice_history(lab, fault):
    lab.wait()
    assert lab.run("commit") == "pending"
    lab.query(fault)
    with pytest.raises(lab.g.Frozen):
        lab.run("reconcile")
    assert lab.seq == 3
    assert lab.query("SELECT reconciled FROM first_contact") == [(0,)]


def test_deferred_start_and_commit_keep_the_actual_notice_sequences(lab):
    lab.missing.add("github")
    assert lab.run("start") == "deferred"
    lab.missing.clear()
    lab.wait()
    lab.missing.add("dns")
    assert lab.run("commit") == "deferred"
    lab.missing.clear()
    assert lab.run("commit") == "pending"
    assert lab.query("SELECT DISTINCT seq FROM outbox ORDER BY seq") == [(2,), (5,)]
    assert lab.run("reconcile") == "bound"


def test_receipt_cannot_postdate_its_own_signature(lab):
    assert lab.run("start") == "notifying"
    collect = lab.service.collect

    def delayed(ctx):
        reports = collect(ctx)
        lab.now += 10
        return reports

    lab.service.collect = delayed
    lab.override["alternate"] = {"delivered_at": lab.now + 5}
    assert lab.run("delivered") == "frozen"
    assert not lab.query("SELECT * FROM first_contact")


def test_expired_proof_cannot_start_case(lab):
    lab.override["history"] = {"iat": lab.now - 130, "exp": lab.now - 10}
    assert lab.run("start") == "frozen"
    assert not lab.query("SELECT * FROM outbox")


@pytest.mark.parametrize("fault", ["public", "renamed", "recreated", "transferred", "mutable",
                                   "tag", "asset", "extra_asset", "disabled", "draft", "wrong_release"])
def test_external_root_must_match_before_publication(lab, fault):
    api = lab.releases
    if fault == "public":
        api.repo["private"] = False
    if fault == "renamed":
        api.repo["full_name"] = "synthetic/replaced"
    if fault == "recreated":
        api.repo["id"] += 1
    if fault == "transferred":
        api.repo["owner"]["id"] += 1
    if fault == "mutable":
        api.rows[1]["immutable"] = False
    if fault == "tag":
        api.ref_sha = "b"*40
    if fault == "asset":
        api.rows[1]["assets"][0]["digest"] = "sha256:"+ref()
    if fault == "extra_asset":
        api.rows[1]["assets"].append({"name": "unexpected"})
    if fault == "disabled":
        api.enabled = False
    if fault == "draft":
        api.rows[1]["draft"] = True
    if fault == "wrong_release":
        api.rows[1]["id"] = 42
    with pytest.raises(lab.g.Frozen):
        lab.run("start")
    assert not api.writes and not lab.seq and not lab.query("SELECT * FROM outbox")


@pytest.mark.parametrize("fault", ["extra", "size"])
def test_invalid_published_checkpoint_stops_next_decision(lab, fault):
    lab.run("start")
    assets = lab.releases.rows[2]["assets"]
    if fault == "extra":
        assets.append({"name": "unexpected"})
    else:
        assets[0]["size"] = 65
    writes = lab.releases.writes
    with pytest.raises(lab.g.Frozen):
        lab.run("cancel")
    assert lab.releases.writes == writes and lab.seq == 1


@pytest.mark.parametrize("deleted", [True, False])
def test_joint_restore_cannot_reuse_spent_slot(lab, deleted):
    lab.wait()
    before = [p.read_bytes() for p in (lab.path, lab.remote)]
    assert lab.run("commit") == "pending"
    if deleted:
        del lab.releases.rows[4]
    for path, snapshot in zip((lab.path, lab.remote), before):
        path.write_bytes(snapshot)
    with pytest.raises(lab.g.Frozen):
        lab.run("commit")
    assert lab.seq == 2
    assert not lab.query("SELECT * FROM first_contact")


def test_denied_even_if_both_ledgers_fail_after_publish(lab):
    lab.releases.fail_after_publish = True
    with pytest.raises(lab.g.Frozen):
        lab.run("start")
    lab.releases.fail_after_publish = False
    with pytest.raises(lab.g.Frozen):
        lab.run("start")
    assert lab.seq == 0 and not lab.query("SELECT * FROM decisions")


def test_no_advance_past_lost_checkpoint(lab):
    lab.wait()
    del lab.releases.rows[3]
    with pytest.raises(lab.g.Frozen):
        lab.run("commit")
    assert lab.seq == 2


def test_verifier_independently_reads_back_seal(lab, monkeypatch):
    monkeypatch.setattr(lab.service.seals, "confirm", lambda *args: False)
    with pytest.raises(lab.g.Frozen):
        lab.run("start")
    assert lab.seq == 1 and not lab.query("SELECT * FROM decisions")
    assert not lab.batches


def test_only_randomized_digests_leave_the_witness(lab):
    lab.wait()
    assert lab.run("commit") == "pending"
    assert lab.run("reconcile") == "bound"
    assert len(set(lab.releases.payloads)) == 4
    for payload in lab.releases.payloads:
        assert lab.g.opaque(payload.decode("ascii"))
        assert payload.decode("ascii") not in vars(lab.pins).values()


def test_no_use_of_public_application_repository(lab):
    api = lab.releases.api
    for changed in (dict(private=False), dict(repository_id=1298468496), dict(repository="other/other")):
        with pytest.raises(api.SealUnavailable):
            api.PrivateSeals(lab.releases, replace(lab.releases.root, **changed))


def test_no_release_automation_on_private_ledger(lab):
    lab.releases.actions_enabled = True
    with pytest.raises(lab.g.Frozen):
        lab.run("start")
    assert not lab.releases.writes


def test_setup_check_never_writes(lab):
    api = lab.releases
    api.api.check_private_setup(api, api.root.repository, api.root.repository_id, api.root.owner_id)
    assert not api.writes


@pytest.mark.parametrize("fault", ["target", "extra", "wrong_bytes", "timeout", "changed_tag", "body"])
def test_draft_must_still_match_before_sealing(lab, monkeypatch, fault):
    api = lab.releases
    real = api.request

    def changed(method, path, *args, **kwargs):
        row = real(method, path, *args, **kwargs)
        if method == "GET" and path.endswith("/releases/2"):
            if fault == "timeout":
                raise TimeoutError()
            if fault == "target":
                return dict(row, target_commitish="b"*40)
            if fault == "changed_tag":
                return dict(row, tag_name="other")
            if fault == "body":
                return dict(row, body="unexpected")
            if fault == "extra":
                return dict(row, assets=row["assets"] + [{}])
            return dict(row, assets=[dict(row["assets"][0], digest="sha256:" + ref())])
        return row

    monkeypatch.setattr(api, "request", changed)
    with pytest.raises(lab.g.Frozen):
        lab.run("start")
    assert api.writes == 2 and api.rows[2]["draft"]
    assert not lab.query("SELECT * FROM decisions")
