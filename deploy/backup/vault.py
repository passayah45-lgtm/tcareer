"""T-Career S3 pilot. No application, AWS credential or recovery key discovery."""
import base64
import hashlib
import hmac
import re
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone

BUCKET = "tcareer-backup-prod"
REGION = "ap-south-1"
LIMIT = 10_000_000_000
MIB = 1024**2
PHOTO = b"TC-PHOTO-1"


class Hold(RuntimeError):
    pass


def require(ok, reason):
    if not ok:
        raise Hold(reason)


def location(client, owner):
    require(re.fullmatch(r"[0-9]{12}", owner) and owner != "0" * 12, "owner")
    require(client.meta.region_name == REGION and
            client.meta.endpoint_url == f"https://s3.{REGION}.amazonaws.com", "endpoint")
    return {"Bucket": BUCKET, "ExpectedBucketOwner": owner}


def inventory(client, owner, receipts=()):
    expected = {r.key: r for r in receipts}
    require(len(expected) == len(receipts), "duplicate receipt")
    target = location(client, owner)
    require(client.get_bucket_versioning(**target).get("Status") == "Enabled", "versioning")
    block = client.get_public_access_block(**target)["PublicAccessBlockConfiguration"]
    require(all(block.get(k) is True for k in (
        "BlockPublicAcls", "IgnorePublicAcls", "BlockPublicPolicy", "RestrictPublicBuckets"
    )), "public access")
    rules = client.get_bucket_encryption(**target)["ServerSideEncryptionConfiguration"]["Rules"]
    require(len(rules) == 1 and rules[0]["ApplyServerSideEncryptionByDefault"]["SSEAlgorithm"]
            == "AES256", "default encryption")
    require(client.get_bucket_ownership_controls(**target)["OwnershipControls"]["Rules"]
            == [{"ObjectOwnership": "BucketOwnerEnforced"}], "ownership")
    pending = client.list_multipart_uploads(**target, MaxUploads=1)
    require(not pending.get("Uploads") and pending.get("IsTruncated") is False, "multipart")
    total, keys, complete = 0, set(), False
    # Never limit this to the current prefix or current versions.
    for page in client.get_paginator("list_object_versions").paginate(**target):
        require(not complete, "pagination")
        for v in page.get("Versions", []):
            require(type(v["Size"]) is int and v["Size"] >= 0, "size")
            total += v["Size"]
            if v["Key"] in expected:
                receipt = expected[v["Key"]]
                require(v["Key"] not in keys and v.get("IsLatest") is True
                        and v.get("VersionId") == receipt.version
                        and v["Size"] == receipt.size, "unexpected backup version")
            keys.add(v["Key"])
        for marker in page.get("DeleteMarkers", []):
            require(marker["Key"] not in expected, "backup delete marker")
            # S3 Standard bills the UTF-8 key length for every marker, even repeated keys.
            total += len(marker["Key"].encode("utf-8"))
            keys.add(marker["Key"])
        complete = page["IsTruncated"] is False
    require(complete, "incomplete inventory")
    require(expected.keys() <= keys, "missing backup version")
    return total, keys


@dataclass(frozen=True)
class Receipt:
    key: str
    version: str
    sha256: str
    size: int


def object_key(kind, stamp, now):
    require(kind in ("photos", "database") and re.fullmatch(r"[0-9]{8}T[0-9]{6}Z", stamp), "scope")
    created = datetime.strptime(stamp, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    require(0 <= (now - created).total_seconds() < 30 * 86400, "capture age")
    ext = "tcb" if kind == "photos" else "gpg"
    return f"encrypted/{kind}/v1/{stamp}.{ext}"


def check_version(version):
    require(isinstance(version, str) and version != "null" and
            re.fullmatch(r"[a-zA-Z0-9._~+/=-]{1,1024}", version), "version")


def checksum(data):
    return base64.b64encode(hashlib.sha256(data).digest()).decode("ascii")


def _store(client, owner, key, ciphertext, before_put):
    total, keys = inventory(client, owner)
    require(key not in keys, "previous version")
    require(total + len(ciphertext) <= LIMIT, "storage target")
    encoded = checksum(ciphertext)
    target = location(client, owner)
    # The process boundary serializes writes. Never automatically retry a timeout.
    if before_put is not None:
        before_put()
    response = client.put_object(**target, Key=key, Body=ciphertext,
                                 IfNoneMatch="*", ServerSideEncryption="AES256",
                                 StorageClass="STANDARD", ChecksumSHA256=encoded)
    version = response.get("VersionId")
    check_version(version)
    require(response.get("ChecksumSHA256") == encoded and
            response.get("ServerSideEncryption") == "AES256", "reconcile write")
    return Receipt(key, version, hashlib.sha256(ciphertext).hexdigest(), len(ciphertext))


def store_photo(client, owner, stamp, packet, producer_digest, now, *, before_put=None):
    key = object_key("photos", stamp, now)
    require(469 <= len(packet) <= 64 * MIB and packet.startswith(PHOTO), "photo envelope")
    require(hmac.compare_digest(hashlib.sha256(packet).hexdigest(), producer_digest), "producer")
    return _store(client, owner, key, packet, before_put)


def seal_database(checkpoint, public_home, fingerprint):
    require(0 < len(checkpoint) <= 32 * MIB, "database size")
    require(re.fullmatch("[A-F0-9]{40}", fingerprint), "pinned recipient")
    # Use a dedicated public-only GnuPG home, never the administrator's keyring.
    result = subprocess.run([
        "/usr/bin/gpg", "--no-options", "--homedir", str(public_home), "--no-tty",
        "--batch", "--no-auto-key-retrieve", "--disable-dirmngr", "--trust-model", "always",
        "--recipient", fingerprint, "--cipher-algo", "AES256", "--output", "-", "--encrypt",
    ], input=checkpoint, capture_output=True, check=True, timeout=60,
       env={"PATH": "/usr/bin:/bin", "LANG": "C"})
    sealed = result.stdout
    require(sealed != checkpoint and 128 < len(sealed) <= 33 * MIB and
            sealed[0] in (0x84, 0x85, 0x86, 0xc1), "database encryption")
    return sealed


def store_sealed_database(client, owner, stamp, sealed, producer_digest, now, *, before_put=None):
    key = object_key("database", stamp, now)
    require(128 < len(sealed) <= 33 * MIB and sealed[0] in (0x84, 0x85, 0x86, 0xc1)
            and hmac.compare_digest(hashlib.sha256(sealed).hexdigest(), producer_digest),
            "database encryption")
    return _store(client, owner, key, sealed, before_put)


def fetch(reader, owner, kind, stamp, receipt, now):
    """Only consume a separately retained receipt, never the current/latest object."""
    key = object_key(kind, stamp, now)
    check_version(receipt.version)
    require(receipt.key == key and 0 < receipt.size <= 64 * MIB, "receipt")
    response = reader.get_object(**location(reader, owner), Key=key, VersionId=receipt.version,
                                 ChecksumMode="ENABLED")
    stream = response["Body"]
    try:
        require(response["ContentLength"] == receipt.size and
                response.get("VersionId") == receipt.version and
                response.get("ServerSideEncryption") == "AES256", "version metadata")
        data = stream.read(receipt.size + 1)
        require(len(data) == receipt.size and checksum(data) == response.get("ChecksumSHA256")
                and hmac.compare_digest(hashlib.sha256(data).hexdigest(), receipt.sha256),
                "recovery integrity")
        return data
    finally:
        stream.close()
