"""Host-local signed restore evidence. Never a replacement for live receiver checks."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import re
import stat
import subprocess
import time

from guard import REPO, require
from request_release import image_request

ROOT = Path("/etc/tcareer-release")
NAMESPACE = "tcareer-restore-v1"


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _check_plan(raw, observed, commit, run):
    """Compare signed intent with separate, host-observed pins. No migration support."""
    pins = json.loads(observed)
    require(type(pins) is dict and _canonical(pins) == observed)
    fields = {"previous_backend", "previous_frontend", "restore_image",
              "backend_manifest", "frontend_manifest", "backend_id", "frontend_id",
              "previous_settings", "migration_ledger"}
    require(set(pins) == fields | {"baseline", "commit", "run"})
    require(pins["commit"] == commit and pins["run"] == run)
    require(type(pins["baseline"]) is str and re.fullmatch("[0-9a-f]{40}", pins["baseline"])
            and pins["baseline"] not in (commit, "0"*40))
    for field in fields:
        digest = pins[field]
        require(type(digest) is str and re.fullmatch("sha256:[0-9a-f]{64}", digest)
                and digest != "sha256:" + "0"*64)
    require(len({pins[k] for k in fields}) == len(fields))

    # Registry manifests identify attested artifacts. The capture job instead
    # pins the local Docker image ID resolved from the pulled backend.
    request = image_request(commit, run, pins["backend_manifest"], pins["frontend_manifest"])
    services = {role: pins["backend_id"] for role in ("web", "celery_worker", "celery_beat")}
    services["frontend"] = pins["frontend_id"]
    expected = dict(scope="tcareer-app-only-v1", request=request, pins=pins,
                    services=services, migrations=[], restore_image=pins["restore_image"],
                    capture_image=pins["backend_id"], hold_on=True, payments_held=True,
                    payouts_held=True, explicit_google_role=True, trial_guard=True,
                    fallback=dict(services=services, settings=pins["previous_settings"],
                                  on_failure="fence"))
    # Exact bytes also exclude duplicate keys, integer booleans and extra operations.
    require(raw == _canonical(expected))


def _trusted(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_nlink == 1)
    require(not info.st_mode & 0o022 and 0 < info.st_size <= 8192)
    return path


def _verify(raw, signature, signers):
    verified = subprocess.run(
        ["/usr/bin/ssh-keygen", "-Y", "verify", "-f", str(signers), "-I", "recovery",
         "-n", NAMESPACE, "-s", str(signature)], input=raw, capture_output=True,
        timeout=5, env={"LANG": "C", "PATH": "/usr/bin:/bin"})
    require(verified.returncode == 0)


def _validate(raw, commit, run, plan_hash, now):
    data = json.loads(raw)
    # Canonical encoding also rejects duplicate keys and ambiguous timestamps.
    require(_canonical(data) == raw)
    flags = {"isolated_database", "isolated_media", "independent_storage",
             "indexes_valid", "ledger_match", "rollback_rehearsed", "teardown_complete"}
    require(set(data) == flags | {"scope", "repository", "commit", "run", "plan_sha256",
                                  "database", "photos", "completed_at"})
    require(all(data[k] is True for k in flags))
    require(data["scope"] == NAMESPACE and data["repository"] == REPO)
    require(data["commit"] == commit and data["run"] == run and data["plan_sha256"] == plan_hash)
    end = data["completed_at"]
    require(type(end) is int and 0 <= now - end < 3600)
    for kind, ttl in (("database", 3600), ("photos", 14400)):
        proof = data[kind]
        require(set(proof) == {"captured_at", "receipt_sha256"})
        captured = proof["captured_at"]
        require(type(captured) is int and captured <= end and 0 <= now - captured < ttl)
        digest = proof["receipt_sha256"]
        require(isinstance(digest, str) and re.fullmatch("[0-9a-f]{64}", digest) and digest != "0"*64)
    require(data["database"]["receipt_sha256"] != data["photos"]["receipt_sha256"])
    return data


def _check_receipt(raw, kind, proof):
    """Bind the signed capture time and digest to the exact vault.Receipt format."""
    require(hashlib.sha256(raw).hexdigest() == proof["receipt_sha256"])
    receipt = json.loads(raw)
    fields = ["key", "version", "sha256", "size"]
    require(type(receipt) is dict and list(receipt) == fields)
    require(json.dumps(receipt, allow_nan=False).encode() == raw)
    stamp = datetime.fromtimestamp(proof["captured_at"], timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    suffix, minimum, maximum = {
        "photos": ("tcb", 469, 64 * 1024**2),
        "database": ("gpg", 129, 33 * 1024**2),
    }[kind]
    require(receipt["key"] == f"encrypted/{kind}/v1/{stamp}.{suffix}")
    version = receipt["version"]
    require(type(version) is str and version != "null"
            and re.fullmatch(r"[a-zA-Z0-9._~+/=-]{1,1024}", version))
    digest = receipt["sha256"]
    require(type(digest) is str and re.fullmatch("[0-9a-f]{64}", digest) and digest != "0"*64)
    require(type(receipt["size"]) is int and minimum <= receipt["size"] <= maximum)
    return digest


def check_recovery(commit, run):
    # No caller-supplied path or issuer. The operator provisions these independently.
    for parent in (ROOT.parent, ROOT):
        info = parent.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022)
    plan = _trusted(ROOT / "approved-plan.json").read_bytes()
    raw = _trusted(ROOT / "recovery.json").read_bytes()
    _verify(raw, _trusted(ROOT / "recovery.json.sig"), _trusted(ROOT / "recovery-signers"))
    data = _validate(raw, commit, run, hashlib.sha256(plan).hexdigest(), time.time())
    _check_plan(plan, _trusted(ROOT / "observed-pins.json").read_bytes(), commit, run)
    digests = set()
    for kind in ("database", "photos"):
        receipt = _trusted(ROOT / (kind + ".receipt")).read_bytes()
        digests.add(_check_receipt(receipt, kind, data[kind]))
    require(len(digests) == 2)
