"""Production client only. The dedicated VPS receiver must independently enforce every gate."""
import base64
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from guard import REPO, require


def manifest(env):
    require(env["ENABLED"] == "true")
    return image_request(env["GITHUB_SHA"], env["GITHUB_RUN_ID"], env["BACKEND"], env["FRONTEND"])


def image_request(sha, run, backend, frontend):
    require(re.fullmatch("[a-f0-9]{40}", sha))
    require(re.fullmatch("[1-9][0-9]{0,19}", run))
    images = {}
    for role, digest in (("backend", backend), ("frontend", frontend)):
        require(re.fullmatch("sha256:[a-f0-9]{64}", digest))
        images[role] = f"ghcr.io/{REPO}-{role}@{digest}"
    require(backend != frontend)
    return {"schema": 1, "commit": sha, "run": run, "images": images}


def check_receipt(request, raw):
    require(0 < len(raw) <= 4096)
    receipt = json.loads(raw)
    require(receipt["request"] == request)
    for key in ("main_verified", "attestations_verified", "restore_verified", "capture_verified",
                "rollback_verified", "migrations_verified", "hold_on", "payments_held",
                "payouts_held", "health_verified", "identity_verified"):
        require(receipt[key] is True)
    require(receipt["status"] == "LIVE_OK")


def send(env):
    request = manifest(env)
    host = env["RELEASE_HOST"]
    pin = env["RELEASE_PIN"]
    require(re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}", host))
    require(re.fullmatch("[A-Za-z0-9+/]{68}", pin))
    require(base64.b64decode(pin, validate=True).startswith(b"\x00\x00\x00\x0bssh-ed25519\x00\x00\x00 "))
    require(env["RELEASE_KEY"].startswith("-----BEGIN OPENSSH PRIVATE KEY-----"))
    with TemporaryDirectory() as directory:
        key = Path(directory) / "key"
        key.touch(mode=0o600)
        key.write_text(env["RELEASE_KEY"].strip() + "\n")
        known = Path(directory) / "known_hosts"
        known.write_text(f"tcareer-release ssh-ed25519 {pin}\n")
        cmd = ["ssh", "-T", "-F", "/dev/null", "-i", str(key)]
        for option in ("BatchMode=yes", "IdentitiesOnly=yes", "StrictHostKeyChecking=yes",
                       "UpdateHostKeys=no", "HostKeyAlias=tcareer-release", "HostKeyAlgorithms=ssh-ed25519",
                       "ForwardAgent=no", "ClearAllForwardings=yes", "ConnectTimeout=15",
                       "GlobalKnownHostsFile=/dev/null", f"UserKnownHostsFile={known}"):
            cmd.extend(["-o", option])
        # No shell interpolation, root credentials, arbitrary commands, file sync or blind retries.
        result = subprocess.run(cmd + [f"tcareer-release@{host}", "release-v1"],
                                input=json.dumps(request).encode() + b"\n", capture_output=True,
                                timeout=1500, env={"PATH": os.defpath})
        require(result.returncode == 0)
        check_receipt(request, result.stdout)
    print("Verified production receipt:", request["commit"], request["images"])


if __name__ == "__main__":
    try:
        send(os.environ)
    except Exception:
        raise SystemExit("HOLD: no verified release. Inspect the server ledger before retrying.") from None
