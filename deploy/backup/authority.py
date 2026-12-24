"""Offline operator tool. Never install the issuer or its key on a workload."""
import getpass
import hashlib
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import sys
import warnings

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa

CA = "tcareer-backup-ca-v1"
NAMES = {"Capture": "tcareer-backup-capture", "Recovery": "tcareer-backup-recovery"}
PEM = serialization.Encoding.PEM


def check(ok):
    if not ok:
        raise ValueError("issuer check failed")


def subject(name):
    return x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, name)])


def certificate(signer, name, public, now, *, root=False):
    lifetime = timedelta(days=1825 if root else 90)
    return (x509.CertificateBuilder()
            .subject_name(subject(name)).issuer_name(subject(CA)).public_key(public)
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + lifetime)
            .add_extension(x509.BasicConstraints(ca=root, path_length=0 if root else None), True)
            .add_extension(x509.KeyUsage(digital_signature=not root, content_commitment=False,
                                        key_encipherment=False, data_encipherment=False,
                                        key_agreement=False, key_cert_sign=root, crl_sign=root,
                                        encipher_only=False, decipher_only=False), True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(public), False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(signer.public_key()), False)
            .sign(signer, hashes.SHA256()))


def issue(signer, ca, role, csr, now):
    # Never copy arbitrary names or extensions from an incoming request.
    check(ca.subject == subject(CA) and ca.public_key() == signer.public_key())
    ca.verify_directly_issued_by(ca)
    check(ca.not_valid_before_utc <= now and ca.not_valid_after_utc > now + timedelta(days=90))
    check(csr.is_signature_valid and csr.subject == subject(NAMES[role]) and not len(csr.extensions))
    public = csr.public_key()
    check(isinstance(public, rsa.RSAPublicKey) and public.key_size == 3072
          and public.public_numbers().e == 65537 and public != ca.public_key())
    return certificate(signer, NAMES[role], public, now)


def template(owner, ca):
    check(re.fullmatch("[0-9]{12}", owner) and owner != "0"*12)
    ca.verify_directly_issued_by(ca)
    check(ca.subject == subject(CA) and ca.extensions.get_extension_for_class(
        x509.BasicConstraints).value == x509.BasicConstraints(ca=True, path_length=0))
    policies = json.loads(Path(__file__).with_name("controls.json").read_text())["Resources"]
    # The bucket policy is a separate review. Never replace a bucket or its policy here.
    resources = {"Anchor": {"Type": "AWS::RolesAnywhere::TrustAnchor", "Properties": {
        "Name": CA, "Enabled": False, "Source": {"SourceType": "CERTIFICATE_BUNDLE",
        "SourceData": {"X509CertificateData": ca.public_bytes(PEM).decode("ascii")}}}}}
    anchor = {"Fn::GetAtt": ["Anchor", "TrustAnchorArn"]}
    outputs = {"AnchorArn": {"Value": anchor}}
    for role, name in NAMES.items():
        resources[role] = policies[role]
        permission = {"Ref": role}
        trust = {"Effect": "Allow", "Principal": {"Service": "rolesanywhere.amazonaws.com"},
                 "Action": ["sts:AssumeRole", "sts:TagSession", "sts:SetSourceIdentity"],
                 "Condition": {"ArnEquals": {"aws:SourceArn": anchor}, "StringEquals": {
                     "aws:SourceAccount": owner, "aws:PrincipalTag/x509Subject/CN": name,
                     "aws:PrincipalTag/x509Issuer/CN": CA}}}
        resources[role + "Role"] = {"Type": "AWS::IAM::Role", "Properties": {
            "RoleName": name, "ManagedPolicyArns": [permission], "PermissionsBoundary": permission,
            "AssumeRolePolicyDocument": {"Version": "2012-10-17", "Statement": [trust]}}}
        resources[role + "Profile"] = {"Type": "AWS::RolesAnywhere::Profile", "Properties": {
            "Enabled": False, "Name": name, "DurationSeconds": 900,
            "RoleArns": [{"Fn::GetAtt": [role + "Role", "Arn"]}]}}
        outputs[role + "ProfileArn"] = {"Value": {"Fn::GetAtt": [role + "Profile", "ProfileArn"]}}
    return {"AWSTemplateFormatVersion": "2010-09-09", "Resources": resources, "Outputs": outputs}


def save(path, data):
    with path.open("xb") as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())


def new_passphrase():
    for _ in range(3):
        try:
            password = getpass.getpass("New offline CA passphrase (hidden): ").encode()
            if not 24 <= len(password) <= 128:
                print("Length not accepted. Use 32 random ASCII characters (24-128 bytes allowed).")
                continue
            if password != getpass.getpass("Repeat from your saved entry (hidden): ").encode():
                print("Entries did not match. Enter both again.")
                continue
            return password
        except (getpass.GetPassWarning, EOFError, OSError, UnicodeError, KeyboardInterrupt):
            sys.exit("HOLD: private input interrupted or unavailable. No key generated.")
    sys.exit("HOLD: passphrase not confirmed. No key generated.")


def main(args):
    check(os.name == "posix" and Path.cwd().stat().st_uid == os.geteuid()
          and Path.cwd().stat().st_mode & 0o777 == 0o700)
    os.umask(0o077)
    now = datetime.now(timezone.utc)
    if len(args) == 2 and args[0] == "plan":
        ca = x509.load_pem_x509_certificate(Path("ca.pem").read_bytes())
        save(Path("disabled.json"), json.dumps(template(args[1], ca), indent=2).encode())
        return
    check(sys.stdin.isatty() and sys.stderr.isatty())
    warnings.simplefilter("error", getpass.GetPassWarning)
    if args == ["init"]:
        check(not Path("ca.pem").exists() and not Path("ca.key").exists())
        password = new_passphrase()
        key = rsa.generate_private_key(public_exponent=65537, key_size=4096)
        ca = certificate(key, CA, key.public_key(), now, root=True)
        save(Path("ca.key"), key.private_bytes(PEM, serialization.PrivateFormat.PKCS8,
                                              serialization.BestAvailableEncryption(password)))
        save(Path("ca.pem"), ca.public_bytes(PEM))
    else:
        check(len(args) == 3 and args[0] == "issue" and args[1] in NAMES)
        request = Path(args[2])
        check(request.is_file() and not request.is_symlink() and request.stat().st_size <= 8192)
        csr = x509.load_pem_x509_csr(request.read_bytes())
        fingerprint = csr.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        check(input("Expected public-key SHA256 from the originating host: ") ==
              hashlib.sha256(fingerprint).hexdigest())
        ca = x509.load_pem_x509_certificate(Path("ca.pem").read_bytes())
        signer = serialization.load_pem_private_key(
            Path("ca.key").read_bytes(), getpass.getpass("Offline CA passphrase: ").encode())
        leaf = issue(signer, ca, args[1], csr, now)
        save(Path(f"{args[1]}-{leaf.serial_number:x}.pem"), leaf.public_bytes(PEM))


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except Exception:
        sys.exit("HOLD: inspect offline CA state before retrying.")
