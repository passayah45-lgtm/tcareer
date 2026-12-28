# Founder contact and registration relay (review only)

No connection to production. No change to the hold, first binding, staff
authority, recovery channels, enrollment, application routing or mail settings.
Never run this code as an authority or infer delivery from an accepted handoff.

## Contracts

- Supply ContactRelay.handoff only to the first-contact verifier. Pin ordered
  opaque primary and alternate destinations and exclude the original login.
  Before dispatch the verifier must already have obtained fresh signed proofs of
  independent recovery, complete dependencies and an established alternate.
  The relay cannot establish those facts from addresses. Each notice retains
  the decision and the distinct delivery reference needed by its observer.
- Supply RegistrationRelay.send only to the registration proof issuer, for
  one independently approved address and one new grant. Require the enrolled
  founder, fresh application MFA, explicit registration-only purpose, separate
  authorization and recipient proof. A Microsoft passkey is not application MFA.
  This transport must render only the challenge and expiry, never internal
  identifiers or registration data. Do not use this relay for actual signup mail.
- Run in separate protected custody per purpose, not in the web app. Authenticate
  the sending service and enforce a strict bounded request format and shared
  rate limits outside this library. The Python objects are local trusted inputs;
  never deserialize arbitrary objects. Provide a pre-provisioned private ledger
  using SCHEMA, protected directory, independent rollback detection, one authoritative
  history and trusted time. File and column checks alone cannot prove continuity.
- authorize(slot, binding, deadline) must independently check the current
  unsuspended decision, revocation and precise intended message in trusted
  custody for each handoff. Compare the binding against an independently
  authenticated intent, not one supplied for approval by a caller. It is
  SHA-256 of the compact JSON array [slot, destination, purpose, decision,
  secret, expires, deadline] using the reference function. Never log it.
  The upstream adapter needs a private authenticated path for this commitment.
- transport(intent, deadline) must take one bounded attempt, recheck at
  final handoff, enforce timeouts internally, and acknowledge strictly before
  deadline. The library detects late returns but cannot interrupt a blocked
  provider or recall sent mail. Neither live adapter is installed. Do not
  persist message bodies, raw responses, exceptions or local variables.
- A reserved row may represent a successful external send. A partial pair,
  ambiguous response or any Stop requires custody reconciliation. No resend,
  ledger reset, automatic retry or manual promotion. Only separately verified
  actual receipt counts. Founder reconciliation and signed registration
  approvals remain separate. Neither contact recovery nor Gmail proof grants
  staff permissions or authorizes releasing the hold.

## Reproducible isolated checks

Use a clean reviewed checkout of the combined test ref 83ecdfa as a sibling
for the explicit joint checks. The two fixture modules use synthetic keys,
a simulated clock and disposable SQLite stores. The normal relay tests do
not import the draft branches. No email, network or production database.

```powershell
$ErrorActionPreference = 'Stop'
. ./tools/local_preview/Use-DevelopmentStorage.ps1
$env:PYTHONPATH=(Resolve-Path ../tc-founder-joint-check/backend).Path
python -B -m pytest -q -p no:cacheprovider -p no:django -o addopts= --noconftest --tb=short tools/security/joint_relay_check.py backend/apps/notifications/tests/test_notice_relay.py
```

Before any release: independently review the live broker and relay adapters,
issuer and witness custody, guarded primary and rollback images and restored
ledger continuity. Verify delivery through both independent channels and
honor the existing 48-72 hour decision window after both initial deliveries.
Test the real registration-only receipt separately, opt in by role, and
verify the worker schedule and inbox delivery without replaying uncertain mail.
