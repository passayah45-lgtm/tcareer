# T-Career backup identities (not activated)

No production secrets, customer data, account-specific plans or private keys belong in
Git, Actions, artifacts, chat or the web application. Use the reviewed production
cryptography lock for the issuer. This CA authenticates workloads; it is NOT a
database or photo decryption key. Existing independent copies remain required.

## Offline ceremony

1. The founder controls a disconnected POSIX signing environment. Work outside
   the checkout in a new owner-only directory (0700, umask 077). Run
   `python3 -I -B /reviewed/authority.py init` once. Enter a unique random
   24-128 byte passphrase at the private prompts only. Retain two independently
   recoverable encrypted copies of ca.key and ca.pem, separate from the passphrase.
   Prove recovery and compare the CA fingerprint before provisioning. Never
   put the issuer key on Contabo, in AWS or on the recovery workload.
2. From the same private directory run `python3 -I -B /reviewed/authority.py plan ACCOUNT_ID`
   with the verified 12-digit account. The reviewed controls.json must be next
   to authority.py. Inspect disabled.json privately. It contains the public CA,
   two scoped policies, two roles, two disabled profiles and a disabled anchor.
   No S3 bucket policy, paid CA, access key, user or active trust is provisioned
   by generating it. Do not use the existing API or MediaConvert identities.
3. On the respective hosts, in separate new private volatile directories, use
   the following example for Capture. Recovery substitutes recovery for capture
   on an independently controlled recovery environment, never the VPS. Generate
   fresh keys for every renewal; never transfer private keys between hosts.

   ```sh
   umask 077
   openssl req -new -newkey rsa:3072 -noenc -keyout workload.key -out workload.csr -subj /CN=tcareer-backup-capture
   openssl pkey -in workload.key -pubout -outform DER | openssl dgst -sha256
   ```

   Protect the host key with systemd-creds using the credential name
   `private-key` and the encrypted location in tcareer-vault.service.
   Host-bound encryption without a TPM is not protection from host root.
   Only the public CSR goes to the offline signer. Confirm its public-key
   fingerprint via a separate trusted channel from the originating host.
4. Run `python3 -I -B /reviewed/authority.py issue Capture /private/workload.csr`
   (or Recovery). Compare the independently obtained fingerprint and verify the
   issued certificate matches the local key. Keep a private issuance log of
   role, serial, fingerprint and expiry. Do not sign an unverified request.

## Database queue (not installed)

The separate snapshot producer must obtain a successful read-only checkpoint
and validate its schema, table proofs, database image and target before passing
the in-memory parts to `seal_queue.enqueue(parts, stamp, public_home, fingerprint)`.
Use the UTC snapshot time, a dedicated protected public-only GnuPG home and
the independently verified encryption fingerprint. This is not the workload CA.
Do not give the uploader database access or the recovery key.

Provision the queue only after approval: `/var/lib/tcareer-sealed/database`,
root:tcareer-vault, 0750, root-controlled ancestors with traversal for the
reader. Publication is create-only, checksum before ciphertext. Stop on a
partial pair or orphan file; reconcile it privately, never overwrite or retry
blindly. The module does not create a directory, query a database or schedule
itself. A tested producer, retention, capacity and recovery drill remain required.

## Approval and cutover

- In the intended account, Mumbai only, use CloudFormation to inspect a
  create-only change set for disabled.json. Expect exactly seven resources.
  Stop for any collisions, replacement, extra resource, owner mismatch or
  unapproved change. Require separate approval before executing or enabling.
  Verify the S3 bucket restrictions separately; never overwrite an existing
  policy with controls.json. Do not enable a profile until review of effective
  permissions, alternative trust paths, billing alerts and revocation.
- Pin a verified official aws_signing_helper release and checksum, install it
  root-owned and immutable to the service user. Supply the account ID, exact
  anchor ARN, role-specific profile ARN and public certificates via the unit's
  root-managed paths. The capture service has no recovery profile or decryption
  key. No signing service, session cache, IMDS proxy or static AWS key.
- First use synthetic encrypted objects only. Prove cross-role, delete, overwrite,
  wrong-prefix and wrong-version denials without targeting existing objects.
  Verify independent signed receipt custody, exact-version database and non-empty
  photo restoration, teardown, alert delivery and rollback before scheduling.
  Do not enable deployments or retire existing downloads based on synthetic CI.

## Rotation and hold

Certificates last 90 days. Enable the separate public-certificate renewal timer
only with the approved rollout; it checks daily and warns in the final 14 days.
Track recovery certificate expiry separately and plan CA replacement before the
final 90 days of its five-year term. Repeat issuance with new keys, verify a
synthetic capture and recovery before retiring the previous pair. Replacement
alone does not invalidate an old certificate. For compromise, stop the affected
transfer, disable the affected profile and role access, revoke active sessions,
and disable the anchor if the CA is suspect. Require confirmed revocation or
replacement trust before resuming. Keep the existing independent backup path,
preserve receipts and copies, and reconcile ambiguous writes before any retry.
