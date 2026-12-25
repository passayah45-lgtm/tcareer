# Restricted enrollment services

Not enabled. Do not start with test keys. These tools cannot reset passwords,
authorize administration, enroll a device directly or switch releases.

- The two systemd units are a matched, manually supervised socket and per-request
  service. No install target. Use a root-owned immutable copy of these scripts
  and the locked PyJWT and cryptography runtime outside the application checkout.
  Only the web client may connect to the socket. Check its host-mapped UID;
  a container's internal UID is not sufficient evidence. The issuer, web and
  independent evidence broker must use distinct, non-root host identities.
  Grant the issuer only access to the evidence socket and private ledger.
- The service manager supplies encrypted credentials as read-only files.
  scope.json pins owner, binding, origin, issuer, web_uid, broker_uid, running
  and fallback image digests, signer_sha256 (public key DER SPKI), and
  observer_keys (one pinned Ed25519 public PEM per evidence type). issuer.pem
  is the separately protected RSA signing key. Neither belongs in an image,
  a Git checkout, an app environment or the application backup. Never recreate
  a lost ledger, derive trust from the enrolling session or repin on failure.
- The private control.sqlite3 ledger must already exist in the issuer's
  0700 directory under /var/lib/tcareer-enrollment, owned by the service
  identity, mode 0600. Require an independently retained monotonic checkpoint.
  Divergence, dispute, loss of custody or any missing proof stops issuance.
- The broker at /run/tcareer-evidence/verify.sock must gather real verified
  observations about the exact request, not accept the application's claims.
  Each side exchanges one bounded newline-terminated JSON object. Return only
  the signed evidence required by enrollment_issuer.py. The contact proof
  requires an existing verified recovery binding. The VPS proof must reflect
  the external ledger and actual test results for both pinned images. No signer
  may convert configuration, elapsed time or a test run into identity approval.
- Before an enforced rollback run check_enforced_rollback.py under a separate
  trusted preflight identity with only the encrypted scope credential. Require
  a live VPS signature for the distinct rollback audience and nonce. Stop on
  nonzero exit. Keep the switch and route restoration disabled unless the
  measured images still match, sign-in with MFA works, password-only access
  fails, and recovery, audit and session revocation checks pass on both.
  The preflight never performs the switch. A pre-enrollment build is not a
  valid enforced fallback. Never roll back the independent ledger or old keys.

No live broker, authorized recovery decision, production observer keys or
enforcing image pair is supplied here. The enrollment service refuses an
already-enforced installation. Lost access must use the approved separate
recovery process; a missing proof must never become a reset or login.

## Credential changes while held

The existing authenticated password-change path locks the current account
before checking the old password. If a staging record exists it must be
resealed against the new password hash in the same transaction, with mandatory
audit. The same rule covers Django's automatic Super Admin login hash upgrades.
It does not advance the issuer ledger, transfer a challenge to a new
session, reissue codes, or authorize recovery. A missing policy, broken seal
or audit failure stops the change. Reauthenticate after a successful change.

Do not switch to a build that can mutate the password without preserving the
sealed state, even if its email-reset guard works. Once staging data exists,
require a compatible fallback and test the credential change in both directions.
Prohibit direct password writes outside the reviewed paths, including maintenance
scripts, before enabling enrollment. Never delete a row or restore a previous hash to
make an old build work. The authenticated change tests are not a lost-primary
rehearsal or evidence of independent notice delivery.
