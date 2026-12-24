# T-Career release boundary

Status: proposal for review, not an installed receiver. Do not provision secrets or enable
publication until repository protections and host isolation have been verified.
Do not run the obsolete bulk synchronization workflow. Retain the existing scoped
release safeguards until a controlled cutover.

1. A pull request runs CI plus disposable image builds for release workflow changes.
   Neither job should have production credentials. Review the source, dependency locks,
   Docker contexts, image contents and visibility before publication.
2. Restrict GitHub's production environment to the single selected branch main, require
   the owner for release acceptance and deny administrator bypass. This is an operator
   confirmation, not independent review. Preserve separate review and authorization
   policies; if they conflict, stop and keep the affected operation restricted.
   Both the environment rules and the run-specific approval record must be readable.
   Missing or ambiguous metadata must stop the release; do not add an admin token.
   Grant no deployment credential to a PR, untrusted ref, or fork. Review workflow changes
   as sensitive changes. Do not use a general VPS key or a self-hosted runner on production.
3. The founder dispatches verify for an exact green main push. Verify checks identities
   only. A separate release dispatch explicitly authorizes the same commit, and the
   production job waits for environment approvals. Do not rerun failed attempts.
4. Registry publishing requires explicit TCAREER_REGISTRY_ENABLED and the public OAuth
   client variable. Publish to approved private packages only. Review package access,
   billing, repository linkage and retention first. Do not upload production data.
5. Keep TCAREER_RECEIVER_VERIFIED unset and TCAREER_RESTRICTED_DEPLOY_KEY absent until
   the server requirements below pass an isolated rehearsal. The environment supplies
   TCAREER_RELEASE_HOST and the base64 Ed25519 key TCAREER_RELEASE_ED25519 verified
   independently from the VPS console. Do not discover or accept a new host key in CI.

## Receiver contract (not deployed)

Use an isolated non-root SSH principal with a forced command and forwarding, user RC,
PTY and shell disabled. No Docker socket access for that principal. Accept only
release-v1 plus one bounded JSON request on stdin, never shell text. Treat the request
as untrusted. An independently installed service must enforce these controls:

- Confirm workflow identity, approved run, exact current protected main push, CI results
  and image attestations (repository, signer workflow, ref, commit, immutable digests).
  Reject stale, repeated or concurrent requests under a durable host lock. Record the
  previous app and scheduler image IDs, DB ledger and capture/restore pins.
- Recheck existing backup freshness, successful independent encrypted copy and isolated
  recovery proof, schema, rollback safety and available capacity. Do not trust a
  caller's claims or store a recovery key in Actions. Stop for missing evidence.
- Require an explicit release plan for affected services, allowed migrations, backup
  compatibility and tested fallback. Never operate on the entire compose host.
  No destructive migration, permission change, real email, payment or payout activation.
- Before success, verify actual running digests, migration ledger, health, hold status,
  authentication, booking boundaries and post-switch encrypted photo capture. Return
  JSON matching check_receipt only from these observations, never by echoing input.
- On failure fence unsafe components, restore only a verified safe prior configuration,
  preserve data and notify operations. Record outcomes privately with a status-only
  owner view. On timeout reconcile the server ledger before a new dispatch.

Acceptance requires evidence of refusal of a stale receipt, changed pin, unapproved
run, wrong digest and invalid recovery proof, plus a successful isolated rollback and
an approved live switch without a laptop. Until then do not substitute this workflow
for the current release safeguards.

## Outbound alternative: observation only

`observe.py --head` reads the public protected main revision via outbound HTTPS.
`observe.py RUN_ID` additionally checks a completed dispatch against current main,
the exact CI jobs, environment restrictions and the run-specific owner decision.
This is an audit of a past event, **not** a release queue or an execution permit.
It uses no credentials, accepts no incoming connections, follows no redirects and
does not pull images, write files, launch a shell or call the SSH client. Run with
Python bytecode output disabled. It is not installed or scheduled on any host.

For a future pull-based release, use a separately reviewed non-root observer and
an independently maintained local verifier. Require a purpose-specific, attested
release request binding the workflow identity, environment, target, image digests,
commit, expiry and unique request ID. Require durable replay prevention and the
same local recovery, hold, rollback and live health checks as above. Do not turn
an observed workflow success into a command, run repository code on the VPS or
install an Actions runner on the shared host. Reject missing or rate-limited
evidence. No production access is granted by this observer.

Optional read-only evidence check: `observe.py --recovery RUN_ID` checks the
same completed run, then independently verifies a private, host-local OpenSSH
signature and SHA-256 bindings. It is not a pre-switch authorization.
The non-root observer must not control any file in /etc/tcareer-release.
An operator pins one dedicated recovery public key in recovery-signers
(principal recovery, namespace tcareer-restore-v1), never the release key.
Keep its private counterpart outside GitHub, S3 and the application host.
Only an independently verified recovery process may sign recovery.json
(sorted compact JSON, no newline; schema in test_restore_evidence). Place
recovery.json.sig alongside approved-plan.json, database.receipt and
photos.receipt. The plan must include the image digests and rollback scope;
receipts must identify exact object versions and ciphertext hashes. Keep all
files root-owned and private to the verifier. Never publish these files.
The check accepts database captures under one hour old and photo captures
under four hours old. It cannot prove the signer performed a restore. Retain
the actual isolated tests, live capture comparison and replay ledger.

For the combined booking and Google role release, compare the signed plan
with an independently collected, root-owned `observed-pins.json` in the same
directory. Both use compact sorted JSON without a newline. See
`test_signed_plan_must_match_observed_images_and_guarded_fallback` for the
exact shape. The collector must bind the previous checkout, backend and
frontend IDs, settings fingerprint, migration ledger and restore image to
the candidate commit and run. Resolve each attested registry manifest to
its Docker image ID independently; do not derive these observations from the
plan. Only the candidate backend ID can replace the photo capture pin.
The fallback keeps both new images with rehearsed prior settings or fences
the failing service. No migrations, extra services or hold changes are
supported. This compares evidence only; it does not collect pins, attest
images, restore data, authorize a switch or change a running service.
