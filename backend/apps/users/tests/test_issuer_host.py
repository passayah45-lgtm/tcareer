"""Issuer boundary tests. Generated evidence only; no contacts or live accounts."""
from contextlib import closing
import hashlib
import importlib
import json
import os
from pathlib import Path
import secrets
import socket
import sqlite3
import sys
import time
from copy import deepcopy

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, rsa


def synthetic_release():
    def image(digit):
        return dict(digest="sha256:" + digit * 64, hold_preserved=True, reset_denied=True,
                    stale_sessions_denied=True, spent_codes_denied=True, recovery_verified=True,
                    audit_verified=True, worker_guard_verified=True)

    return dict(running=image("1"), fallback=image("2"), switch_rehearsed=True, enforced=False)


@pytest.fixture
def custody(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[4] / "tools/security"))
    host = importlib.import_module("issuer_host")
    authority = importlib.import_module("enrollment_issuer")
    signer = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    public = signer.public_key().public_bytes(serialization.Encoding.DER,
                                               serialization.PublicFormat.SubjectPublicKeyInfo)
    keys = {k: ed25519.Ed25519PrivateKey.generate() for k in authority.FACTORS}
    uid = os.geteuid() if hasattr(os, "geteuid") else 1000
    release = synthetic_release()
    policy = dict(owner="synthetic", origin="https://tcareerjobs.com", binding=secrets.token_hex(32),
                  running=release["running"]["digest"], fallback=release["fallback"]["digest"],
                  issuer="test.invalid", web_uid=uid+1, broker_uid=uid+2,
                  signer_sha256=hashlib.sha256(public).hexdigest(),
                  observer_keys={k: v.public_key().public_bytes(
                      serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
                  ).decode() for k, v in keys.items()})
    folder = tmp_path.resolve()
    dbpath = folder / "control.sqlite3"
    with closing(sqlite3.connect(dbpath)) as db, db:
        db.executescript(authority.SCHEMA)
        db.execute("INSERT INTO custody VALUES (?,?,0,0)", (policy["owner"], policy["binding"]))
    files = {"scope.json": json.dumps(policy).encode(),
             "issuer.pem": signer.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                 serialization.NoEncryption())}
    if sys.platform == "linux" and uid:
        folder.chmod(0o700)
        dbpath.chmod(0o600)
        for name, raw in files.items():
            (folder / name).write_bytes(raw)
            (folder / name).chmod(0o400)
    else:
        # No POSIX file permissions on the Windows development runner.
        monkeypatch.setattr(host, "credential", lambda path, uid: files[path.name])
        monkeypatch.setattr(host, "private_ledger", lambda path, uid: path)
        uid = max(1, uid)
        policy.update(web_uid=uid+1, broker_uid=uid+2)
        files["scope.json"] = json.dumps(policy).encode()
    context = dict(sub=policy["owner"], binding=policy["binding"], origin=policy["origin"],
                   action="begin", version=0, sid=secrets.token_hex(16), nonce=secrets.token_urlsafe(32))

    def proofs(data, **changes):
        now = int(time.time())
        checks = {"vps": dict(release=release, external_next_version=data["version"]),
                  "contact": dict(recovery_bound=True, disputed=False)}
        for name, fields in changes.items():
            checks[name].update(fields)
        return {k: jwt.encode(dict(data, **checks.get(k, {}), verified=True, user_verified=True, phishing_resistant=True,
                                   iss=k, aud=authority.AUDIENCE+":evidence", auth_time=now,
                                   iat=now, exp=now+60), v, algorithm="EdDSA") for k, v in keys.items()}

    return host, (folder, dbpath, uid), policy, context, proofs


@pytest.mark.parametrize("fault", ["dispute", "unbound", "stale", "unsupported", "active", "digest"])
def test_signed_but_unsafe_observation(custody, fault):
    host, args, _, context, proofs = custody
    issuer, _, _ = host.load_issuer(*args)
    evidence = synthetic_release()
    changes = {"vps": {"release": evidence}}
    if fault == "dispute":
        changes["contact"] = {"disputed": True}
    if fault == "unbound":
        changes["contact"] = {"recovery_bound": False}
    if fault == "stale":
        changes["vps"]["external_next_version"] = 1
    if fault == "unsupported":
        del evidence["fallback"]["stale_sessions_denied"]
    if fault == "active":
        evidence["enforced"] = True
    if fault == "digest":
        evidence["running"]["digest"] = "sha256:" + "3" * 64
    with pytest.raises(ValueError):
        issuer.issue(context, proofs(context, **changes))
    with closing(sqlite3.connect(args[1])) as db:
        assert db.execute("SELECT next_version FROM custody").fetchone() == (0,)


def test_activation_requires_enforcing_fallback(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[4] / "tools/security"))
    check = importlib.import_module("enrollment_issuer").check_release
    evidence = synthetic_release()
    pins = dict(running=evidence["running"]["digest"], fallback=evidence["fallback"]["digest"])
    with pytest.raises(ValueError):
        check(evidence, **pins, enforced=True)
    evidence["enforced"] = True
    for name in ("running", "fallback"):
        evidence[name].update(second_factor_enforced=True, password_only_denied=True, backup_sign_in_verified=True)
    check(evidence, **pins, enforced=True)
    for name in ("running", "fallback"):
        for field in evidence[name]:
            bad = deepcopy(evidence)
            del bad[name][field]
            with pytest.raises(ValueError):
                check(bad, **pins, enforced=True)


def test_issuer_refuses_missing_evidence_and_partial_restores(custody):
    host, args, _, context, proofs = custody
    issuer, _, _ = host.load_issuer(*args)
    with pytest.raises(ValueError):
        issuer.issue(context, {})
    assert issuer.issue(context, proofs(context))
    with closing(sqlite3.connect(args[1])) as db, db:
        db.execute("DELETE FROM issued")
    request = dict(context, version=1, nonce=secrets.token_urlsafe(32))
    with pytest.raises(ValueError):
        issuer.issue(request, proofs(request))
    with closing(sqlite3.connect(args[1])) as db:
        assert db.execute("SELECT next_version FROM custody").fetchone() == (1,)


@pytest.mark.parametrize("fault", ["signer", "shared_uid", "shared_key"])
def test_bad_trust_configuration(custody, monkeypatch, fault):
    host, args, policy, _, _ = custody
    if fault == "signer":
        policy["signer_sha256"] = "0" * 64
    elif fault == "shared_uid":
        policy["broker_uid"] = policy["web_uid"]
    else:
        policy["observer_keys"]["contact"] = policy["observer_keys"]["mfa"]
    read = host.credential
    monkeypatch.setattr(host, "credential",
                        lambda path, uid: json.dumps(policy).encode() if path.name == "scope.json" else read(path, uid))
    with pytest.raises(ValueError):
        host.load_issuer(*args)


@pytest.mark.skipif(sys.platform != "linux", reason="Linux peer credentials and DAC")
def test_socket_peer_and_secret_modes(custody):
    host, args, _, context, proofs = custody
    if os.geteuid() == 0:
        pytest.skip("issuer must not run as root")
    issuer, web, _ = host.load_issuer(*args)
    denied, peer = socket.socketpair()
    with peer:
        assert not issuer.serve_connection(denied, web_uid=web, observe=lambda _: pytest.fail("unexpected read"))
    left, right = socket.socketpair()
    with right:
        right.sendall(json.dumps(context).encode() + b"\n")
        assert issuer.serve_connection(left, web_uid=os.geteuid(), observe=proofs)
        assert right.recv(8192).endswith(b"\n")
    key = args[0] / "issuer.pem"
    key.chmod(0o644)
    with pytest.raises(ValueError):
        host.load_issuer(*args)


def test_signed_rollback_preflight_requires_live_proof(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[4] / "tools/security"))
    gate = importlib.import_module("check_enforced_rollback")
    signer = ed25519.Ed25519PrivateKey.generate()
    release = synthetic_release()
    release["enforced"] = True
    for name in ("running", "fallback"):
        release[name].update(second_factor_enforced=True, password_only_denied=True, backup_sign_in_verified=True)
    scope = dict(owner="synthetic", binding=secrets.token_hex(32), origin="https://tcareerjobs.com",
                 running=release["running"]["digest"], fallback=release["fallback"]["digest"],
                 broker_uid=42, observer_keys={"vps": signer.public_key().public_bytes(
                     serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()})
    cached = {}

    def observer(context, uid, **overrides):
        assert uid == 42
        now = int(time.time())
        data = dict(context, iss="vps", aud=gate.AUDIENCE, release=release,
                    current_version=10, external_next_version=10, verified=True, suspended=False,
                    iat=now, exp=now+50)
        data.update(overrides)
        cached["vps"] = jwt.encode(data, signer, algorithm="EdDSA")
        return cached

    gate.check(scope, observer)
    with pytest.raises(ValueError):
        gate.check(scope, lambda *_: cached)
    for changes in (dict(external_next_version=11), dict(suspended=True), dict(verified=False),
                    dict(fallback=scope["running"]), dict(release=synthetic_release())):
        with pytest.raises(ValueError):
            gate.check(scope, lambda ctx, uid: observer(ctx, uid, **changes))
    with pytest.raises(jwt.ExpiredSignatureError):
        gate.check(scope, lambda ctx, uid: observer(ctx, uid, exp=int(time.time())-1))
    with pytest.raises(jwt.InvalidAudienceError):
        gate.check(scope, lambda ctx, uid: observer(ctx, uid, aud="tcareer:held-enrollment:v1"))
