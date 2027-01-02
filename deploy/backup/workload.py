"""One short-lived Roles Anywhere session; never cache credentials or run a listener."""
from datetime import datetime, timedelta, timezone
import json
import re
import subprocess

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import rsa

from vault import REGION, require

HELPER = "/opt/tcareer-vault/bin/aws_signing_helper"
RESOURCE_ID = r"[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}"


def renewal_due(creds):
    leaf = x509.load_pem_x509_certificate((creds / "certificate").read_bytes())
    return leaf.not_valid_after_utc <= datetime.now(timezone.utc) + timedelta(days=14)


def session(creds, owner, role):
    require(role in ("capture", "recovery") and re.fullmatch("[0-9]{12}", owner)
            and owner != "0"*12, "identity")
    name = "tcareer-backup-" + role
    prefix = f"arn:aws:rolesanywhere:{REGION}:{owner}:"
    anchor = (creds / "anchor").read_text().strip()
    profile = (creds / "profile").read_text().strip()
    require(re.fullmatch(prefix + "trust-anchor/" + RESOURCE_ID, anchor)
            and re.fullmatch(prefix + "profile/" + RESOURCE_ID, profile), "role scope")
    cert = creds / "certificate"
    leaf = x509.load_pem_x509_certificate(cert.read_bytes())
    ca = x509.load_pem_x509_certificate((creds / "ca").read_bytes())
    leaf.verify_directly_issued_by(ca)
    ca.verify_directly_issued_by(ca)
    now = datetime.now(timezone.utc)
    require(ca.subject == x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "tcareer-backup-ca-v1")])
            and ca.extensions.get_extension_for_class(x509.BasicConstraints).value.ca
            and ca.extensions.get_extension_for_class(x509.KeyUsage).value.key_cert_sign
            and ca.not_valid_before_utc <= now < ca.not_valid_after_utc, "authority")
    require(leaf.subject == x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, name)])
            and isinstance(leaf.public_key(), rsa.RSAPublicKey) and leaf.public_key().key_size == 3072
            and not leaf.extensions.get_extension_for_class(x509.BasicConstraints).value.ca
            and leaf.extensions.get_extension_for_class(x509.KeyUsage).value.digital_signature
            and isinstance(leaf.signature_hash_algorithm, hashes.SHA256)
            and leaf.not_valid_before_utc <= now
            and now + timedelta(minutes=15) < leaf.not_valid_after_utc <= ca.not_valid_after_utc
            and leaf.not_valid_after_utc - leaf.not_valid_before_utc <= timedelta(days=90, minutes=5),
            "workload certificate")
    result = subprocess.run([
        HELPER, "credential-process", "--region", REGION, "--session-duration", "900",
        "--trust-anchor-arn", anchor, "--profile-arn", profile,
        "--role-arn", f"arn:aws:iam::{owner}:role/{name}",
        "--certificate", str(cert), "--private-key", str(creds / "private-key"),
    ], env={"PATH": "/usr/bin:/bin", "LANG": "C", "AWS_EC2_METADATA_DISABLED": "true"},
        capture_output=True, check=True, timeout=25)
    data = json.loads(result.stdout)
    require(type(data["Version"]) is int and data["Version"] == 1 and
            all(isinstance(data[k], str) and data[k].strip() for k in
                ("AccessKeyId", "SecretAccessKey", "SessionToken")), "session")
    expires = datetime.fromisoformat(data["Expiration"].replace("Z", "+00:00"))
    require(300 <= (expires - datetime.now(timezone.utc)).total_seconds() <= 900, "expiry")
    return dict(aws_access_key_id=data["AccessKeyId"], aws_secret_access_key=data["SecretAccessKey"],
                aws_session_token=data["SessionToken"])
