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
