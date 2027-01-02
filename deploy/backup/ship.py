"""One serialized VPS transfer per timer tick. Install with vault in a dedicated venv."""
import fcntl
import json
import os
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
import re
import stat
import subprocess
import sys

import boto3
from botocore.config import Config

import vault
import workload


def read_capture(path, limit):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), "rb") as source:
        st = os.fstat(source.fileno())
        vault.require(stat.S_ISREG(st.st_mode) and st.st_uid == 0 and st.st_nlink == 1
                      and stat.S_IMODE(st.st_mode) == 0o640 and 0 < st.st_size <= limit, "capture")
        data = source.read(limit + 1)
        vault.require(len(data) == st.st_size, "size changed")
        return data


def due(folder, kind, now):
    suffix, interval = {"photos": ("tcb", 4), "database": ("gpg", 24)}[kind]
    pattern = r"[0-9]{8}T[0-9]{6}Z\." + suffix
    names = sorted(p for p in folder.iterdir() if re.fullmatch(pattern, p.name))
    vault.require(names, "missing capture")
    path = names[-1]
    stamp = datetime.strptime(path.stem, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    vault.require(0 <= (now - stamp).total_seconds() < interval * 3600, "stale")
    return path


def save_new(path, data):
    with path.open("xb") as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    directory = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def transfer(s3, owner, folder, state, kind, now):
    path = due(folder, kind, now)
    digest = read_capture(path.with_suffix(".sha256"), 65).decode("ascii").strip()
    vault.require(re.fullmatch("[a-f0-9]{64}", digest), "digest")
    key = vault.object_key(kind, path.stem, now)
    saved = state / (path.name + ".json")
    if saved.exists():
        receipt = vault.Receipt(**json.loads(saved.read_bytes()))
        vault.check_version(receipt.version)
        vault.require(receipt.sha256 == digest and receipt.key == key, "receipt drift")
        return receipt
    source = read_capture(path, 64 * vault.MIB)
    writer = vault.store_photo if kind == "photos" else vault.store_sealed_database
    # Only an attempted write needs reconciliation. Failed reads can run again next tick.
    marker = state / (path.name + ".pending")
    receipt = writer(s3, owner, path.stem, source, digest, now,
                     before_put=lambda: save_new(marker, digest.encode("ascii")))
    save_new(saved, json.dumps(asdict(receipt)).encode("ascii"))
    marker.unlink()
    return receipt


def run():
    state = Path(os.environ["STATE_DIRECTORY"])
    creds = Path(os.environ["CREDENTIALS_DIRECTORY"])
    owner = (creds / "owner").read_text().strip()
    auth = workload.session(creds, owner, "capture")
    client = boto3.client("s3", **auth, region_name=vault.REGION,
                          endpoint_url=f"https://s3.{vault.REGION}.amazonaws.com",
                          config=Config(connect_timeout=6, read_timeout=40, proxies={},
                                        retries={"total_max_attempts": 1}))
    now = datetime.now(timezone.utc)
    with (state / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        vault.require(not any(state.glob("*.pending")), "reconciliation")
        # One queue per format; neither folder contains raw media or database dumps.
        photos = transfer(client, owner, Path("/var/lib/tcareer-photo-reader/snapshots"),
                          state, "photos", now)
        database = transfer(client, owner, Path("/var/lib/tcareer-sealed/database"),
                            state, "database", now)
        # Check both current versions even on ticks that reused saved receipts.
        used, _ = vault.inventory(client, owner, (photos, database))
        print(f"RETAINED_BYTES {used}")
        vault.require(used < vault.LIMIT * 9 // 10, "capacity warning")


def alert(*, renewal=False):
    # Never forward exception details, paths, object keys, logs or receipts.
    address = Path("/etc/tcareer-backup/recipient").read_text().strip()
    vault.require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._+-]*@[a-zA-Z0-9.-]+\.[A-Za-z]+",
                               address), "recipient")
    detail = ("Renew the backup capture certificate within 14 days." if renewal else
              "Transfer incomplete or storage at 90 percent. Check the private service status.")
    message = "Subject: T-Career backup requires review\n\n" + detail + "\n"
    subprocess.run(["/usr/sbin/sendmail", "-i", address], input=message.encode(),
                   capture_output=True, check=True, timeout=20)


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["alert"]:
            alert()
        elif sys.argv[1:] == ["renewal"]:
            if workload.renewal_due(Path(os.environ["CREDENTIALS_DIRECTORY"])):
                alert(renewal=True)
        else:
            vault.require(len(sys.argv) == 1, "arguments")
            run()
    except Exception:
        sys.exit("BACKUP_HOLD")
