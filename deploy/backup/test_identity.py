"""Disposable keys, no credential helper execution, no network and no AWS session."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import rsa

import authority
from vault import Hold
import workload

OWNER = "1" * 12
BASE = f"arn:aws:rolesanywhere:ap-south-1:{OWNER}:"
ANCHOR = BASE + "trust-anchor/00000000-0000-4000-8000-000000000001"
PROFILE = BASE + "profile/00000000-0000-4000-8000-000000000002"


class IdentityTests(unittest.TestCase):
    def test_private_input_recovery(self):
        from io import StringIO
        sample = "z" * 32
        with patch("authority.getpass.getpass", side_effect=[
                "short", sample, "x" * 32, sample, sample]), patch("sys.stdout", new=StringIO()) as output:
            self.assertEqual(authority.new_passphrase(), sample.encode())
        self.assertIn("Length not accepted", output.getvalue())
        self.assertIn("did not match", output.getvalue())
        self.assertNotIn(sample, output.getvalue())
        with patch("authority.getpass.getpass", side_effect=["", "x" * 129, "short"]), \
                patch("sys.stdout", new=StringIO()), self.assertRaisesRegex(SystemExit, "not confirmed"):
            authority.new_passphrase()
        for error in (EOFError, KeyboardInterrupt, authority.getpass.GetPassWarning):
            with patch("authority.getpass.getpass", side_effect=error), \
                    self.assertRaisesRegex(SystemExit, "private input interrupted"):
                authority.new_passphrase()

    @classmethod
    def setUpClass(cls):
        cls.now = datetime.now(timezone.utc)
        cls.root = rsa.generate_private_key(public_exponent=65537, key_size=4096)
        cls.ca = authority.certificate(cls.root, authority.CA, cls.root.public_key(), cls.now, root=True)
        cls.requests = {}
        for role, name in authority.NAMES.items():
            key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
            cls.requests[role] = (x509.CertificateSigningRequestBuilder()
                                  .subject_name(authority.subject(name)).sign(key, hashes.SHA256()))

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        (self.folder / "anchor").write_text(ANCHOR)
        (self.folder / "profile").write_text(PROFILE)
        (self.folder / "ca").write_bytes(self.ca.public_bytes(authority.PEM))
        self.install("Capture")

    def install(self, role, age=0):
        cert = authority.issue(self.root, self.ca, role, self.requests[role],
                               self.now + timedelta(days=age))
        (self.folder / "certificate").write_bytes(cert.public_bytes(authority.PEM))

    def test_inactive_stack_and_separate_permissions(self):
        plan = authority.template(OWNER, self.ca)
        self.assertNotIn("PRIVATE KEY", json.dumps(plan))
        resources = plan["Resources"]
        self.assertEqual(set(resources), {"Anchor", "CaptureRole", "RecoveryRole", "CaptureProfile",
                                          "RecoveryProfile", "Capture", "Recovery"})
        anchor = resources["Anchor"]["Properties"]
        self.assertIs(anchor["Enabled"], False)
        self.assertEqual(anchor["Source"]["SourceType"], "CERTIFICATE_BUNDLE")
        for role, name in authority.NAMES.items():
            props = resources[role + "Role"]["Properties"]
            self.assertEqual(props["ManagedPolicyArns"], [{"Ref": role}])
            self.assertEqual(props["PermissionsBoundary"], {"Ref": role})
            trust, = props["AssumeRolePolicyDocument"]["Statement"]
            self.assertEqual(trust["Principal"], {"Service": "rolesanywhere.amazonaws.com"})
            self.assertEqual(trust["Condition"]["ArnEquals"]["aws:SourceArn"],
                             {"Fn::GetAtt": ["Anchor", "TrustAnchorArn"]})
            tags = trust["Condition"]["StringEquals"]
            self.assertEqual(tags["aws:SourceAccount"], OWNER)
            self.assertEqual(tags["aws:PrincipalTag/x509Subject/CN"], name)
            self.assertEqual(tags["aws:PrincipalTag/x509Issuer/CN"], authority.CA)
            profile = resources[role + "Profile"]["Properties"]
            self.assertIs(profile["Enabled"], False)
            self.assertEqual(profile["DurationSeconds"], 900)
            self.assertEqual(profile["RoleArns"], [{"Fn::GetAtt": [role + "Role", "Arn"]}])

    def test_wrong_request_or_ca_lifetime(self):
        with self.assertRaises(ValueError):
            authority.issue(self.root, self.ca, "Capture", self.requests["Recovery"], self.now)
        with self.assertRaises(ValueError):
            self.install("Capture", 1800)

    @patch("workload.subprocess.run")
    def test_fail_before_helper(self, run):
        def reject():
            with self.assertRaises(Hold):
                workload.session(self.folder, OWNER, "capture")
            run.assert_not_called()

        for invalid in (PROFILE.replace(OWNER, "2"*12), PROFILE.replace("ap-south-1", "us-east-1"),
                        PROFILE + "/extra"):
            (self.folder / "profile").write_text(invalid)
            reject()
        (self.folder / "profile").write_text(PROFILE)
        self.install("Recovery")
        reject()
        self.install("Capture", 1)
        reject()
        with patch("workload.datetime") as clock:
            clock.now.return_value = self.now + timedelta(days=92)
            reject()

    @patch("workload.subprocess.run")
    def test_helper_contract(self, run):
        for role in ("Capture", "Recovery"):
            self.install(role)
            response = dict(Version=1, AccessKeyId="test", SecretAccessKey="test", SessionToken="test",
                            Expiration=(self.now + timedelta(seconds=890)).isoformat())
            run.return_value.stdout = json.dumps(response).encode()
            auth = workload.session(self.folder, OWNER, role.lower())
            self.assertIn("aws_session_token", auth)
            cmd = run.call_args.args[0]
            self.assertEqual(cmd[:2], [workload.HELPER, "credential-process"])
            self.assertEqual(cmd[cmd.index("--session-duration") + 1], "900")
            self.assertEqual(cmd[cmd.index("--role-arn") + 1],
                             f"arn:aws:iam::{OWNER}:role/{authority.NAMES[role]}")
            self.assertNotIn("--no-verify-ssl", cmd)
            for delta in ({"SessionToken": ""}, {"Version": True},
                          {"Expiration": self.now.isoformat()},
                          {"Expiration": (self.now + timedelta(hours=1)).isoformat()}):
                run.return_value.stdout = json.dumps({**response, **delta}).encode()
                with self.assertRaises(Hold):
                    workload.session(self.folder, OWNER, role.lower())

    def test_renewal_warning_uses_public_certificate_only(self):
        for path in ("anchor", "profile", "ca"):
            (self.folder / path).unlink()
        self.assertFalse(workload.renewal_due(self.folder))
        with patch("workload.datetime") as clock:
            clock.now.return_value = self.now + timedelta(days=76)
            self.assertTrue(workload.renewal_due(self.folder))
