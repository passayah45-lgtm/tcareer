# Amendment E: single-founder release authority

Approved by the sole founder on 2026-12-18. Applies to T-Career code releases
while there is a single operator. Reassess before adding an administrator or
financial operator. This amendment changes who can authorize a code release,
not who can use the application.

## Decision

The founder may authorize an exact code release without an additional human
code reviewer where GitHub and applicable obligations allow. This supersedes
earlier internal requirements for an independent code review, including the
recovery and enrollment changes. Record "owner authorization", never an
independent review. Accounts controlled by one person are one decision maker.
Automated checks are evidence, not people or approval votes.

Do not change repository protections or bypass a required review, restriction,
pending change request or production environment gate. This policy does not
authorize self-verification, privileged recovery decisions, staff appointments,
changes to holds, academic approval or financial operations. Keep each subject
separate. Missing authority means deny, even in an emergency.

## Required release record

1. Record the controller, acting account, authorized scope, PR, immutable head
   and current base, risk category and time. Identify the affected services,
   the trusted source of each result and the fallback. Keep private evidence
   outside Git and workflow logs. Never attach secrets or personal records.
2. Use a focused, current PR against protected main. Resolve discussions.
   Check the exact head for successful backend tests, backend lint, frontend
   install/build/lint/types and security scan from GitHub Actions, plus any
   additional required controls. Recheck on changes. No force push, direct
   push, self-approval, altered protection or administrative override.
3. For security-sensitive changes, require additional automated negative and
   failure-path testing against the change. Cover authorization boundaries,
   concurrency, interruption, replay, revocation, audit failure and continued
   denial under the privilege hold as applicable. Document residual risks.
   Green general CI alone is insufficient.
4. Before merging an authentication restriction, demonstrate the authorized
   recovery path for the affected accounts, including loss of primary access,
   and a compatible fallback preserving the restriction. Test rejection of
   stale links and queued work, session invalidation and independent notice.
   Before MFA enforcement, require verified ownership, two distinct working
   authentication methods, offline single-use codes, successful recovery and
   a guarded rollback. Never downgrade to a build that undoes enforcement.
5. Use the protected merge with the expected head. Verify the resulting tree,
   main checks and immutable build identities before a runtime release. Never
   deploy a draft, moving branch or unreviewed dependency. Documentation-only
   releases require no service restart or deployment.
6. Before a runtime change, verify a recoverable encrypted checkpoint, migration
   plan, compatible fallback images, workers and configuration in isolation.
   Limit the rollout to the approved services. Afterward record exact deployed
   revisions, migration integrity, health, sign-in, intended denials, audit
   delivery and task health. Stop on failure; preserve evidence, data,
   permissions, holds and spent credential history. Roll back only to a
   verified compatible configuration. Do not undo populated migrations or
   restore revoked access.

Record the outcome, evidence references, exceptions denied and outstanding
gates separately for merge, deployment, enrollment and enforcement. A pass
at one stage is not permission for the next. Split unrelated eligible releases
from restricted changes.
