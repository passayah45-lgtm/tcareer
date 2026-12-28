# First-contact binding: G.2 review build

**Not a deployment or authorization.** This is a verifier library, not an
identity provider, an MFA issuer, a live password reset or a staff decision.
There is no web route, service installer, default trust anchor or application
token. A returned phase is not a receipt. Do not grant access on its basis.
No application server should import the verifier or have its signing key.

## Contract

- Provision the immutable reviewed policy digest, canonical origin, original
  request cutoff, credential version and keyed opaque references outside
  the request. Bind the original account UUID and creation instant, deployment,
  repository, controller, evidence history, both notification destinations and
  exact guarded release pair. Never use a raw address or unsalted address
  hash, a short account ID, a shared inbox or a current owner statement.
  Changing a pin or signer changes the scope and requires a new review.
- FirstBinding runs only at the protected decision service. Witness is a
  separate compare-and-reserve service with a separate key and history,
  unreachable for writes by the applicant or web service. Both must be
  protected against unilateral replacement. Two processes or databases on
  one operator's laptop or VPS do not meet this requirement. The SQLite
  schemas are for distinct, durable, pre-provisioned stores. No bootstrap
  or automatic recreation is provided. Production needs independent
  anti-rollback custody even for the witness itself. Both sides must now
  check an external release seal; there is no database-only fallback.
- Only a mutually authenticated, rate-limited broker may supply the action,
  keyed session and source handles. Require shared account/source/operation
  limits before invoking this library, including on transport errors.
  A bounded trusted collector must authenticate the current account, verify
  live WebAuthn challenge, origin, RP and user verification, obtain provider
  evidence and independently confirm both delivery paths. Observers sign
  the exact context under separate pinned Ed25519 keys after matching the
  pinned scope against their own data. Never sign browser claims. Session,
  proof-only passkey and notification challenges are not enrollment grants.
- Signed reports must establish every fact in _observe. The binding service
  verifies signatures and checks claims; it cannot establish the truth of
  a provider's assertions. Unsupported facts must be withheld, not inferred.
  Keep proofs transient. No collector, notification transport, production
  pins or verifier/witness hosting is included here.
- The `observed-pins-v2` scope requires a signed `observed` object from each
  non-mail observer with exactly the fields listed in `OBSERVED_FIELDS`.
  Derive these references from the observer's own authenticated source
  using the independently provisioned reference scheme. Never copy values
  from a request, feed expected answers to the collector, or sign guessed
  data. Never include a raw identity, email or document. If a source cannot
  attest its fields, omit that observer; a contradictory or malformed signed
  claim freezes the decision. Existing flags, signatures, independent channel
  checks and deadlines are still mandatory. Validate at dispatch as well as
  start, commit and reconciliation. Do not repin or convert an older ledger,
  or use these comparisons as proof of provider support or owner identity.
- Pin the original `login_mailbox` as an exclusion, not a delivery target.
  The account observer must independently match it. For each channel require
  signed `dependencies_complete: true` and `recovery_dependencies`: 1-32
  distinct opaque references including the recovery root and all direct and
  indirect forwarding, sign-in and recovery dependencies. Use the same keyed
  reference for the same underlying account across observers, including aliases.
  If completeness cannot be verified, withhold the report. No shared route,
  dependency on the other inbox or path through the login mailbox is allowed.
  Only commitments to those sets persist in ceremony state. No contact proof
  authorizes registration email, login changes or privilege release.
- The witness receives the signed request over an authenticated restricted
  channel and atomically checks the previous state digest and sequence.
  Missing response or a local write error after reservation requires custody
  reconciliation. Never rewind the witness, retry a lost decision or restore
  both stores from one snapshot. Never use a local row without a current
  independent check of the authoritative head and suspension state.

## Independent checkpoint experiment (not activated)

**Synthetic verification completed.** The private repository has separate
source and uploader test tags at the same commit. The operator confirmed
`UPLOAD_RECOVERY_OK` for the automated upload and separate reader download,
then confirmed revocation of the temporary tokens. Do not republish these
tags or use either as the production root. This did not test provider
deletion and tag reuse, establish signer custody or bind a recovery contact.

Goal: restoring both databases must not permit a second decision for an
already consumed sequence. The witness confirms the prior slot, signs its
response only after publishing the next immutable release and checking its
identity and asset digest. The decision service independently reads back
that release with a different, read-only client. It refuses to commit
without the exact match. The tag depends only on the non-reusable sequence,
not the case ID, challenge, key set, clock, or current local database.

1. A separate, owner-approved private repository named
   `tcareer-recovery-checkpoints` is required. No fork, public application
   repository, Actions, paid runner, webhook or general integration.
   Check private-repository feature availability without upgrading. Require
   immutable releases enabled. Use `check_private_setup` for the read-only
   settings check with separately confirmed numeric owner and repository IDs.
   Stop if any required check is unsupported or returns an error.
2. Before a real ceremony, independently pin an immutable `custody-root-v1`
   software release: exact commit, numeric release ID and reviewed manifest
   asset SHA-256. Include the verifier build, policy and approved trust
   configuration commitments in the manifest. Do not put private material
   in that repository. Never use "latest", a release title or release notes.
   This is a new scope and schema. No migration of active or spent cases,
   resetting sequence numbers or choosing an alternative namespace.
3. Require separate credentials scoped to that repository only. The witness
   needs Contents write and Administration read for the settings checks.
   Verification uses Contents read only. No administration write or token
   in application settings, logs, CLI flags or chat. Credential provisioning,
   independent custody and release authorization are not supplied here.
4. The sole checkpoint file is a 64-byte hexadecimal digest over a signed,
   randomized decision. No identifiers, evidence, address, keys, full
   receipts or recovery codes. Release timestamps and sequence counts
   are visible to repository administrators. The witness has no delete,
   retry, overwrite or settings-management path. The private service must
   restrict outbound calls and monitor API quotas and delivery delays.
5. A timeout, duplicate tag, unpublished draft, failed read-back or a
   missing previous slot requires investigation. Freeze rather than infer
   that a missing release makes a sequence safe to reuse. Before activation
   verify real private publication, delete/reuse behavior on disposable
   non-production data, joint rollback and service interruption. Never
   delete a real checkpoint to test this. The fake transport tests alone
   do not establish provider behavior.

The security assumption is [GitHub's immutable tag and asset
protection](https://docs.github.com/en/code-security/concepts/supply-chain-security/immutable-releases).
An owner can still deny availability. Immutability does not establish
who approved the initial root, attest the operator, prevent arbitrary
program changes on a compromised host, or run independent signers.
Do not promote this experiment to a trust root on its own.

## Order and failure handling

1. Start with fresh proof. A successful start queues two notice intents;
   it does not start the delay. Start and commit seal separate random
   delivery-reference commitments for each destination. The verifier
   commits the decision before handing off either notice. It then locks
   and checks the saved projection and requests fresh signed observations
   for dispatch. The account observer must independently verify the exact
   unsuspended witness head and current authorization before attesting
   current_unsuspended_head and dispatch_authorized. Never infer these
   flags from the broker request or a local database.

   Provision handoff(batch, expires) only via trusted configuration. It
   must use a bounded, authenticated channel to a separate durable relay,
   check the deadline and return True only for acceptance of both intents.
   The relay must recheck current authorization and revocations before
   sending, deduplicate by Notice.deduplication_key and resolve the pinned
   opaque destinations inside custody. No raw addresses, delivery references
   or receipts in logs. Do not send mail to the old login address.
   The relay must allow each independent observer to correlate actual
   delivery with its own delivery_ref and exact notice decision. Queue
   acceptance and bare SMTP acceptance are not delivery evidence.

   This handoff is one-shot, not an outbox poller. A crash or uncertain
   reply requires custody reconciliation, never a restart of the same
   decision or a manual resend. Do not supply a no-op adapter. No live
   transport or external credentials are configured by this library.
2. Confirm both actual deliveries for that exact decision. Each receipt
   must fall between the recorded decision and its observer's signature.
   The pending state retains the original notice sequence and digest.
   Both original and post-commit pairs must match the full outbox, even
   after deferred attempts. Older pending states without this evidence
   or without the sealed delivery commitments stop for reconciliation;
   never synthesize a missing record. Wait at least
   48 hours from the later receipt. The window ends at 72 hours. No timer
   grants approval. Do not submit an early commit to poll status.
3. Commit with fresh proof in a different session. Only a pending contact
   reference, audit entry and post-commit notices are written together.
4. Reconcile only after both post-commit receipts, revocation of challenges
   and old reset links, restricted-session closure and unchanged permissions.
   Bound means contact continuity only. No login change, MFA activation,
   password reset, staff identity, permission grant or hold removal.
5. An authenticated dispute or revocation freezes the case; cancellation
   ends it. Unavailable evidence defers, with lock on five incomplete
   attempts. Freeze and investigate any missing ledger, transport uncertainty,
   stale receipt or storage mismatch. Do not reset the case by deleting rows.
   Continuous suspension handling is required outside individual requests.

## Before any live use

The local tests exercise synthetic signed sources and two temporary stores.
They do not establish real provenance, independently operated custody,
delivery, protected browser handling, live recovery or a release rollback.
Require all of those, formal review of the policy and release, and a tested
guard-preserving fallback for application and workers. Normal enrollment
must still require an already bound contact and independent fresh proof.
Do not expose the proof-only protocol as an alternative enrollment endpoint.
