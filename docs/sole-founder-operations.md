# Sole-founder operations (H)

Approved direction for development, not a production grant. This separates
operating the service from being an independent reviewer. It does not
replace first binding, staff identity decisions, or release authorization.

| Boundary | Routine decision | Unchanged control |
| --- | --- | --- |
| G1 authority | Use the existing entitled account for each task. No second approval for normal use. | The founder roster is deny-only. Never infer authority from account ownership, email, a second login, or a GitHub role. |
| G2 identity | Once legitimately enrolled, use the bound account and current authenticated session. | Retain the privilege hold through initial proofing, recovery and fallback verification. No new production grant in this change. |
| G3 staffing | Prepare requests, inspect queues and withdraw authority under existing permissions. | Related logins cannot sign as independent staff, grant one another appointments, or approve their own requests. Revocation remains available under existing rules. |
| G4 management | The eligible founder can inspect business statistics and configure routine registration mail without a countersigner. | Match the verified delivery recipient. Never infer recipient approval from a recovery address. Do not permit alert preferences to suppress incident notices. |
| G5 departments | Keep the existing workspace, tenant and assignment checks for each role. | No general departmental, academic, financial or verification permissions follow from founder status. |
| Teaching | The separate instructor edits their own offers, prices and calendar. Eligible reviewers can act on unrelated applications. | No self-verification, invented qualifications, cross-login offer decisions or publication based on a related approval. No trial exemption or classroom activation. |

The server-side controlled account roster links the existing founder,
administration and instructor purposes, optionally including both test
accounts. It records a known conflict, not proof that everyone else is
independent. Do not put actual addresses, IDs, documents or secrets here.
Missing or ambiguous ownership history is a release blocker. The roster
does not provide historical identity proof or replace a controller registry.
Installations without any founder configuration retain legacy controls.
Configured invalid rosters stop affected decisions. Do not remove a roster
to resolve a conflict. Reconcile earlier decisions before activating a new
roster and deploy the same approved configuration across all services.

Release dependencies: retain the staff ordering correction, protected
reset and guarded fallback, separate enrollment, and independently protected
contact verification. A human approval is not a routine dashboard dependency;
neither a dashboard setting nor a successful CI run authorizes first access.
No self-issued activation, service-wide hold removal or email-only recovery.
Do not enable registration delivery until approved recipient binding,
controlled receipt, monitoring and a preference-aware rollback are verified.

## Separate registration inbox (inactive)

This route is only for registration notices. It does not bind a recovery
contact, establish identity, verify a login address or grant privileges.
Do not use a recovery receipt, cloud notification subscription or an existing
email-verified flag as proof of this inbox. Do not configure the inaccessible
login as a fallback. Incident notices continue to use their existing separate
account checks. Keep that route unset for an inaccessible account.

Before enabling, require the authorized founder to approve the exact mailbox
and purpose after a separate, controlled inbox challenge. Require a protected
issuer outside the application to attest both facts. No live issuer, signing
key, challenge sender, recipient or grant is provided by this change.

* Provision the reviewed Ed25519 public key as 64 lowercase hex characters in
  FOUNDER_REGISTRATION_VERIFY_KEY and a fresh canonical UUID in
  FOUNDER_REGISTRATION_GRANT_ID. Both default to empty (existing behavior).
  A partial configuration blocks registration mail. Never accept keys, proofs
  or addresses from a profile edit, preference request or task payload.
* Mount the grant as /run/secrets/tcareer-registration.jwt in a protected
  read-only directory on all services. Root-owned regular file, mode 0440,
  dedicated service group. No symlinks or hardlinks. Never log the file or
  store it in Git, CI, an image, the application database or a backup.
* Require an EdDSA JWT from tcareer:registration-receipts:v1 for the sole
  audience https://tcareerjobs.com/platform/dashboard/registration-emails.
  The subject is the exact Super Admin UUID, jti the pinned grant UUID, iat
  and exp integer UTC seconds at most 30 days apart. Require mailbox_verified
  and registration_approved as true booleans and email as the exact canonical
  lower-case Gmail address without dots or tags. Never reuse a grant UUID.
* Check the roster, active account, permissions, hold, time, signature and
  scope again on handoff. A new grant requires fresh audited role opt-ins.
  check_founder_alerts reports configuration and queue health, not receipt.
  Verify actual receipt separately. Never enable delivery just to run a test.
* Revoke by withdrawing the signed file across all workers and web processes
  while retaining the pins. Drain in-flight work; sent mail cannot be recalled.
  Do not clear both pins to revoke: that restores legacy account-mode behavior.
  Before rollback, suspend dispatch, reconcile pending and uncertain sends,
  verify a compatible fallback with the same restrictions, and preserve the
  preferences and outbox. Never replay uncertain deliveries automatically.

### Mailbox proof rehearsal only

`tools/security/registration_proof.py` exercises the issuer contract with
synthetic observers and transport. There is no endpoint, CLI, deployed
authority, key, relay or receipt installation. Do not import it in the app.
It cannot recover a founder account. Complete protected recovery and
enrollment first. A registration address that can recover the Outlook
account is not an independent second security channel.

Before any live integration, require all of the following:

* Protect the pinned owner, exact canonical address, new grant, authority
  public key and dedicated receipt signing key outside the app. Do not
  reuse any recovery, deployment, mailbox or backup keys. Provision one
  protected, durable, rollback-resistant ledger (SQLite 3.35+ for this
  rehearsal). Never recreate a lost ledger or start a second writer with
  a separate copy. Fail closed and reconcile ambiguous grants.
* A separate authenticated authority must resolve the account and current
  approval itself. Use a random 32-byte server-side session handle in hex.
  Sign the exact stage, session and fresh nonce only after checking the
  enrolled founder, fresh MFA, cleared hold, revocation, original mailbox
  exclusion and shared rate limits. Require explicit confirmation of the
  destination and registration-only purpose again at the second step.
  Never trust client-supplied claims or allow the issuer to approve itself.
* Require separate nonce-bound approvals for begin, dispatch (after durable
  reservation) and confirm. A bounded private relay must recheck authorization,
  deduplicate by grant_id and acknowledge before dispatch_by (UTC seconds).
  The earlier of the begin and dispatch deadlines wins. Late or uncertain
  acceptance leaves the grant reserved and unusable, even if mail arrived.
  Never put the grant ID in mail. Send only the challenge and expiry,
  never registration data. The code expires ten minutes from reservation.
  Use a protected same-session form, not URLs, chat or logs. One wrong
  attempt spends the grant; no automatic resend. Keep the returned receipt
  inside protected custody. A successful rehearsal is not proof of real
  mailbox control, delivery, or approval to enable registration alerts.
