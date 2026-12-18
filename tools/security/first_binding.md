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
  anti-rollback custody even for the witness itself.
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
- The witness receives the signed request over an authenticated restricted
  channel and atomically checks the previous state digest and sequence.
  Missing response or a local write error after reservation requires custody
  reconciliation. Never rewind the witness, retry a lost decision or restore
  both stores from one snapshot. Never use a local row without a current
  independent check of the authoritative head and suspension state.

## Order and failure handling

1. Start with fresh proof. A successful start queues two notice intents;
   it does not start the delay. A separate trusted delivery worker must
   check current intent, authorization and revocations, use the decision
   digest plus destination for deduplication, and resolve the destination
   from protected custody. Do not send mail to the old login address.
2. Confirm both actual deliveries for that exact decision. Wait at least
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
