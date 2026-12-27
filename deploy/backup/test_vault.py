"""Synthetic only. No AWS account, production connection or private receipts."""
import base64
import hashlib
import hmac
import io
import json
import os
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

import boto3
from botocore.validate import validate_parameters
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pillow_rs import operations as images

import seal_queue
import ship
import vault
from photo_recovery import verify_photos

OWNER = "1" * 12
STAMP = "20260101T010203Z"
NOW = datetime(2026, 1, 1, 2, tzinfo=timezone.utc)
PACKET = vault.PHOTO + os.urandom(500)
DIGEST = hashlib.sha256(PACKET).hexdigest()


def checkpoint(dump):
    parts = {"database.dump": dump, "image.txt": b"sha256:" + b"a" * 64 + b"\n",
             "records.json": b'{"proof":[1,"synthetic"]}'}
    parts["SHA256SUMS"] = b"".join((hashlib.sha256(body).hexdigest() + "  " + name + "\n").encode()
                                  for name, body in sorted(parts.items()))
    return parts


class VaultTest(unittest.TestCase):
    def setUp(self):
        self.s3 = s = Mock()
        self.pages = [{"Versions": [{"Size": 700, "Key": "previous", "IsLatest": False}],
                       "IsTruncated": True}, {"IsTruncated": False}]
        s.get_paginator.return_value.paginate.return_value = self.pages
        s.get_bucket_versioning.return_value = {"Status": "Enabled"}
        self.block = {k: True for k in (
            "BlockPublicAcls", "IgnorePublicAcls", "BlockPublicPolicy", "RestrictPublicBuckets")}
        s.get_public_access_block.return_value = {"PublicAccessBlockConfiguration": self.block}
        s.get_bucket_encryption.return_value = {"ServerSideEncryptionConfiguration": {
            "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}]}}
        s.get_bucket_ownership_controls.return_value = {
            "OwnershipControls": {"Rules": [{"ObjectOwnership": "BucketOwnerEnforced"}]}}
        s.list_multipart_uploads.return_value = {"IsTruncated": False}
        s.meta = boto3.client("s3", region_name=vault.REGION, aws_access_key_id="test",
                              aws_secret_access_key="test").meta
        s.put_object.side_effect = self.put
        self.reader = Mock(meta=s.meta)
        self.reader.get_object.side_effect = self.get

    def put(self, **kwargs):
        self.assertEqual(kwargs["IfNoneMatch"], "*")
        self.assertEqual(kwargs["StorageClass"], "STANDARD")
        self.assertEqual(kwargs["ServerSideEncryption"], "AES256")
        self.data = kwargs["Body"]
        return {"VersionId": "first", "ServerSideEncryption": "AES256",
                "ChecksumSHA256": vault.checksum(self.data)}

    def get(self, **kwargs):
        self.assertEqual(kwargs["VersionId"], "first")
        self.assertEqual(kwargs["ChecksumMode"], "ENABLED")
        self.stream = io.BytesIO(self.data)
        return {"VersionId": "first", "ServerSideEncryption": "AES256",
                "ChecksumSHA256": vault.checksum(self.data), "Body": self.stream,
                "ContentLength": len(self.data)}

    def photo(self, packet=PACKET, digest=DIGEST, now=NOW):
        return vault.store_photo(self.s3, OWNER, STAMP, packet, digest, now)

    def read(self, receipt, kind="photos"):
        return vault.fetch(self.reader, OWNER, kind, STAMP, receipt, NOW)

    def test_photo_and_sdk_contract(self):
        receipt = self.photo()
        self.assertEqual(self.read(receipt), PACKET)
        self.assertTrue(self.stream.closed)
        for client in (self.s3, self.reader):
            for method, _, kwargs in client.method_calls:
                if method == "get_paginator":
                    continue
                operation = client.meta.method_to_api_mapping[method]
                model = client.meta.service_model.operation_model(operation)
                validate_parameters(kwargs, model.input_shape)
                self.assertEqual(kwargs["ExpectedBucketOwner"], OWNER)
                self.assertEqual(kwargs["Bucket"], vault.BUCKET)
        self.s3.get_paginator.return_value.paginate.assert_called_once_with(
            Bucket=vault.BUCKET, ExpectedBucketOwner=OWNER)

    def test_isolated_photo_archive_recovery(self):
        private = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        key = os.urandom(32)
        owner = str(uuid4())
        ref = f"vps-learner-photos/{owner}/{uuid4().hex}.jpg"
        manifest = {owner: ref}
        out = io.BytesIO()
        images.frombytes("RGB", (8, 8), bytes(range(192))).save(out, "JPEG", quality=88)
        photo = out.getvalue()

        # Independent fixture following the deployed TC-PHOTO-1 producer format.
        def archive(data, aad=ref):
            nonce = os.urandom(12)
            blob = nonce + AESGCM(key).encrypt(nonce, data, aad.encode("ascii"))
            rows = [[owner, ref, base64.b64encode(blob).decode("ascii")]]
            stamp = int(datetime(2026, 1, 1, 1, 2, 3, tzinfo=timezone.utc).timestamp())
            raw = json.dumps([stamp, rows], separators=(",", ":")).encode()
            secret = os.urandom(32)
            wrapped = private.public_key().encrypt(secret, padding.OAEP(
                mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=b"TC-PHOTO-1"))
            header = b"TC-PHOTO-1" + wrapped + os.urandom(12)
            packet = header + AESGCM(secret).encrypt(header[-12:], raw, header)
            return packet + hmac.digest(key, packet, "sha256")

        packet = archive(photo)
        receipt = self.photo(packet, hashlib.sha256(packet).hexdigest())
        recovered = self.read(receipt)
        self.assertEqual(verify_photos(recovered, STAMP, private, key, manifest), 1)
        for args in (
            (recovered[:-1] + bytes([recovered[-1] ^ 1]), STAMP, key, manifest),
            (recovered, STAMP, os.urandom(32), manifest),
            (recovered, "20260101T010204Z", key, manifest),
            (recovered, STAMP, key, {}),
            (recovered, STAMP, key, {str(uuid4()): ref}),
            (archive(photo, "wrong-owner"), STAMP, key, manifest),
            (archive(b"not a JPEG"), STAMP, key, manifest),
        ):
            body, stamp, secret, expected = args
            with self.assertRaisesRegex(vault.Hold, "^photo recovery failed$"):
                verify_photos(body, stamp, private, secret, expected)

    def test_incomplete_or_oversized_history(self):
        self.pages[0]["Versions"][0]["Size"] = vault.LIMIT - len(PACKET) + 1
        with self.assertRaises(vault.Hold):
            self.photo()
        self.pages[0]["Versions"].clear()
        self.pages.pop()
        with self.assertRaises(vault.Hold):
            self.photo()
        self.s3.put_object.assert_not_called()

    def test_storage_target_counts_each_delete_marker_across_pages(self):
        key = "history/\u00e9"
        for page in self.pages:
            page["DeleteMarkers"] = [{"Key": key}]
        used, _ = vault.inventory(self.s3, OWNER)
        self.assertEqual(used, 700 + 2 * len(key.encode("utf-8")))
        with patch.object(vault, "LIMIT", used + len(PACKET) - 1):
            with self.assertRaisesRegex(vault.Hold, "storage target"):
                self.photo()
        self.s3.put_object.assert_not_called()
        with patch.object(vault, "LIMIT", used + len(PACKET)):
            self.assertEqual(self.photo().size, len(PACKET))

    def test_deleted_name_not_reused(self):
        self.pages[1]["DeleteMarkers"] = [{"Key": "encrypted/photos/v1/" + STAMP + ".tcb"}]
        with self.assertRaises(vault.Hold):
            self.photo()
        self.s3.put_object.assert_not_called()

    def test_configuration_drift(self):
        for attr, invalid in (
            ("get_bucket_versioning", {"Status": "Suspended"}),
            ("list_multipart_uploads", {"IsTruncated": False, "Uploads": [{}]}),
            ("get_bucket_ownership_controls", {"OwnershipControls": {"Rules": []}}),
            ("get_bucket_encryption", {"ServerSideEncryptionConfiguration": {"Rules": []}}),
        ):
            method = getattr(self.s3, attr)
            saved, method.return_value = method.return_value, invalid
            with self.assertRaises(vault.Hold):
                self.photo()
            method.return_value = saved
        for field in self.block:
            self.block[field] = False
            with self.assertRaises(vault.Hold):
                self.photo()
            self.block[field] = True
        self.s3.meta = Mock(endpoint_url="http://localhost", region_name=vault.REGION)
        with self.assertRaises(vault.Hold):
            self.photo()
        self.s3.put_object.assert_not_called()

    def test_plaintext_bad_receipt_and_expiry(self):
        for p, d, t in ((b"A" * 600, DIGEST, NOW), (PACKET, "0"*64, NOW),
                        (PACKET, DIGEST, NOW + timedelta(days=30))):
            with self.assertRaises(vault.Hold):
                self.photo(p, d, t)
        self.s3.put_object.assert_not_called()

    def test_ambiguous_put_is_not_retried(self):
        self.s3.put_object.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.photo()
        self.s3.put_object.assert_called_once()

    def test_version_and_corruption(self):
        receipt = self.photo()
        for bad in (replace(receipt, version="null"), replace(receipt, key="other")):
            with self.assertRaises(vault.Hold):
                self.read(bad)
        self.reader.get_object.assert_not_called()
        self.data = b"!" + self.data[1:]
        with self.assertRaises(vault.Hold):
            self.read(receipt)
        self.assertTrue(self.stream.closed)

    def test_policy_separation(self):
        resources = json.loads(Path(__file__).with_name("controls.json").read_text())["Resources"]
        self.assertEqual(set(resources), {"Capture", "Recovery", "Guard"})
        for role, allowed in {
            "Capture": {"s3:PutObject", "s3:GetBucketOwnershipControls", "s3:GetEncryptionConfiguration",
                        "s3:GetBucketPublicAccessBlock", "s3:GetBucketVersioning",
                        "s3:ListBucketVersions", "s3:ListBucketMultipartUploads"},
            "Recovery": {"s3:GetObjectVersion"},
        }.items():
            props = resources[role]["Properties"]
            self.assertEqual(set(props), {"Description", "PolicyDocument"})
            statements = props["PolicyDocument"]["Statement"]
            self.assertEqual({a for s in statements for a in s["Action"]}, allowed)
            for s in statements:
                self.assertEqual(s["Condition"]["StringEquals"]["s3:ResourceAccount"],
                                 {"Ref": "AWS::AccountId"})
        guard = resources["Guard"]["Properties"]
        self.assertEqual(guard["Bucket"], vault.BUCKET)
        self.assertTrue(all(s["Effect"] == "Deny" for s in guard["PolicyDocument"]["Statement"]))

    def test_stale_or_missing_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with self.assertRaises(vault.Hold):
                ship.due(folder, "photos", NOW)
            (folder / (STAMP + ".tcb")).touch()
            with self.assertRaises(vault.Hold):
                ship.due(folder, "photos", NOW + timedelta(hours=4))
            with self.assertRaises(vault.Hold):
                ship.read_capture(folder / (STAMP + ".tcb"), 60)

    def test_receipted_run_does_not_upload_twice(self):
        def capture(path, size):
            return PACKET if path.suffix == ".tcb" else DIGEST.encode()

        with tempfile.TemporaryDirectory() as tmp, patch.object(ship, "read_capture", capture):
            folder = Path(tmp)
            (folder / (STAMP + ".tcb")).touch()
            first = ship.transfer(self.s3, OWNER, folder, folder, "photos", NOW)
            self.assertEqual(ship.transfer(self.s3, OWNER, folder, folder, "photos", NOW), first)
            self.assertEqual(first.version, "first")
            self.s3.put_object.assert_called_once()
            self.assertFalse(any(folder.glob("*.pending")))

    def test_current_receipts_must_match_remote_inventory(self):
        photo = self.photo()
        database = replace(photo, key=vault.object_key("database", STAMP, NOW), version="db")
        receipts = (photo, database)
        current = {"Key": photo.key, "VersionId": photo.version, "IsLatest": True,
                   "Size": photo.size}
        self.pages[0]["Versions"] = [dict(current, Key=database.key, VersionId="db")]
        self.pages[1]["Versions"] = [current]
        self.assertEqual(vault.inventory(self.s3, OWNER, receipts)[0], 2 * photo.size)
        for versions in ([], [dict(current, Size=1)], [dict(current, VersionId="other")],
                         [dict(current, IsLatest=False)], [current, current]):
            self.pages[1]["Versions"] = versions
            with self.assertRaises(vault.Hold):
                vault.inventory(self.s3, OWNER, receipts)
        self.pages[1]["Versions"] = [current]
        self.pages[1]["DeleteMarkers"] = [{"Key": database.key}]
        with self.assertRaises(vault.Hold):
            vault.inventory(self.s3, OWNER, receipts)
        self.s3.get_object.assert_not_called()
        self.s3.put_object.assert_called_once()

    def test_read_timeout_does_not_strand_next_tick(self):
        for kind, suffix, data in (("photos", "tcb", PACKET), ("database", "gpg", b"\xc1" * 256)):
            digest = hashlib.sha256(data).hexdigest().encode()
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp, patch.object(
                    ship, "read_capture", side_effect=[digest, data] * 2):
                folder = Path(tmp)
                path = folder / f"{STAMP}.{suffix}"
                path.touch()
                marker = folder / (path.name + ".pending")
                self.s3.put_object.reset_mock()
                self.s3.get_bucket_versioning.side_effect = TimeoutError
                with self.assertRaises(TimeoutError):
                    ship.transfer(self.s3, OWNER, folder, folder, kind, NOW)
                self.s3.put_object.assert_not_called()
                self.assertFalse(marker.exists())
                self.s3.get_bucket_versioning.side_effect = None

                def guarded_put(**kwargs):
                    self.assertEqual(marker.read_bytes(), digest)
                    return self.put(**kwargs)

                self.s3.put_object.side_effect = guarded_put
                ship.transfer(self.s3, OWNER, folder, folder, kind, NOW + timedelta(minutes=15))
                self.s3.put_object.assert_called_once()
                self.assertFalse(marker.exists())

    def test_timeout_requires_reconciliation(self):
        self.s3.put_object.side_effect = TimeoutError
        with tempfile.TemporaryDirectory() as tmp, patch.object(
                ship, "read_capture", side_effect=[DIGEST.encode(), PACKET] * 2):
            folder = Path(tmp)
            (folder / (STAMP + ".tcb")).touch()
            with self.assertRaises(TimeoutError):
                ship.transfer(self.s3, OWNER, folder, folder, "photos", NOW)
            with self.assertRaises(FileExistsError):
                ship.transfer(self.s3, OWNER, folder, folder, "photos", NOW)
            self.s3.put_object.assert_called_once()

    def test_cost_alerts_no_actions(self):
        budgets = json.loads(Path(__file__).with_name("budget.json").read_text())["Resources"]
        self.assertEqual(set(budgets), {"S3Budget"})
        props = budgets["S3Budget"]["Properties"]
        self.assertEqual(props["Budget"]["BudgetLimit"], {"Amount": 0.25, "Unit": "USD"})
        self.assertEqual([n["Notification"]["Threshold"] for n in
                          props["NotificationsWithSubscribers"]], [80, 100])
        with patch.object(Path, "read_text", return_value="owner@example.invalid"), \
                patch.object(subprocess, "run") as send:
            ship.alert()
            self.assertEqual(send.call_args.args[0][-1], "owner@example.invalid")
            self.assertNotIn(b"encrypted/", send.call_args.kwargs["input"])

    def test_checkpoint_scope_and_integrity(self):
        parts = checkpoint(b"PGDMPexample")
        for invalid in (dict(parts, unexpected=b"other"), checkpoint(b"plain SQL"),
                        {**parts, "records.json": b"changed"}, {**parts, "SHA256SUMS": b""}):
            with self.assertRaises(vault.Hold):
                seal_queue.pack(invalid)

    def test_database_folder_must_be_private_and_root_owned(self):
        for uid, gid, mode in [(1, 42, 0o40750), (0, 1, 0o40750), (0, 42, 0o40770),
                               (0, 42, 0o40755), (0, 42, 0o100750)]:
            with self.assertRaises(vault.Hold):
                seal_queue._check_directory(Mock(st_uid=uid, st_gid=gid, st_mode=mode), 42)
        seal_queue._check_directory(Mock(st_uid=0, st_gid=42, st_mode=0o40750), 42)

    def test_queue_publication_refusals(self):
        parts = checkpoint(b"PGDMPexample")
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            directory = os.open(folder, os.O_DIRECTORY | os.O_RDONLY)
            self.addCleanup(os.close, directory)
            args = (folder, directory, os.getgid(), parts, STAMP, folder, "A" * 40)
            with patch.object(vault, "seal_database", side_effect=ValueError), self.assertRaises(ValueError):
                seal_queue._seal(*args)
            self.assertEqual(list(folder.iterdir()), [])
            with patch.object(vault, "seal_database", return_value=b"\xc1" * 256), \
                    patch.object(seal_queue.os, "fsync", side_effect=[None, OSError]), \
                    self.assertRaises(OSError):
                seal_queue._seal(*args)
            self.assertEqual(list(folder.iterdir()), [folder / (STAMP + ".sha256")])
            with self.assertRaises(vault.Hold):
                ship.due(folder, "database", NOW)
            with self.assertRaises(vault.Hold):
                seal_queue._seal(*args)
            with self.assertRaises(FileExistsError):
                seal_queue._publish(folder / (STAMP + ".sha256"), b"other", os.getgid())

    @unittest.skipUnless(os.getenv("TC_SYNTHETIC_PG") == "yes", "requires disposable pg_virtualenv")
    def test_disposable_database(self):
        def run(*cmd, data=None):
            return subprocess.run(cmd, input=data, capture_output=True, check=True, timeout=60).stdout

        run("createdb", "pilot_source")
        run("createdb", "pilot_isolated")
        run("psql", "-X", "-v", "ON_ERROR_STOP=1", "pilot_source", "-c",
            "CREATE TABLE proof (v int PRIMARY KEY); INSERT INTO proof VALUES (314159)")
        dump = run("pg_dump", "-Fc", "pilot_source")
        with tempfile.TemporaryDirectory() as private, tempfile.TemporaryDirectory() as public:
            gpg = ["/usr/bin/gpg", "--no-options", "--homedir", private, "--batch"]
            run(*gpg, "--pinentry-mode", "loopback", "--passphrase", "", "--quick-gen-key",
                "Synthetic", "rsa3072", "encr", "1d")
            fpr = next(line.split(":")[9] for line in run(
                *gpg, "--with-colons", "--list-keys").decode().splitlines() if line.startswith("fpr:"))
            run("gpg", "--homedir", public, "--batch", "--import", data=run(*gpg, "--export", fpr))
            parts = checkpoint(dump)
            with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as state:
                folder = Path(tmp)
                directory = os.open(folder, os.O_DIRECTORY | os.O_RDONLY)
                try:
                    args = (folder, directory, os.getgid(), parts, STAMP, public, fpr)
                    seal_queue._seal(*args)
                    with self.assertRaises(vault.Hold):
                        seal_queue._seal(*args)
                finally:
                    os.close(directory)
                self.assertEqual({f.suffix for f in folder.iterdir()}, {".gpg", ".sha256"})
                for f in folder.iterdir():
                    self.assertEqual(f.stat().st_mode & 0o777, 0o640)
                    self.assertNotIn(b"PGDMP", f.read_bytes())
                # The CI process owns its temporary files, not the production root user.
                with patch.object(ship, "read_capture", side_effect=lambda path, limit: path.read_bytes()):
                    receipt = ship.transfer(self.s3, OWNER, folder, Path(state), "database", NOW)
            restored = run(*gpg, "--decrypt", data=self.read(receipt, "database"))
            with tarfile.open(fileobj=io.BytesIO(restored), mode="r:") as archive:
                recovered = {m.name: archive.extractfile(m).read() for m in archive}
            self.assertEqual(recovered, parts)
            restored = recovered["database.dump"]
            run("pg_restore", "--exit-on-error", "--no-owner", "-d", "pilot_isolated", data=restored)
            self.assertEqual(run("psql", "-XAt", "pilot_isolated", "-c",
                                 "SELECT v FROM proof").strip(), b"314159")
