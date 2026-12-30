# Owner reporting release candidate

This is source for protected review, not an activation procedure. No account,
policy, service, sender secret, schedule, production route or database grant is
provisioned by this directory. The application does not register this app.
Do not install the combined CI layout or use test settings on a server.

## Scope and data flow

- Main app: email registration and Google first-account creation already call
  notifications.founder.registration in a transaction. When the source pin
  is absent the established mail path is unchanged. Only a separately reviewed
  configuration can select the exclusive owner feed. An invalid pin, active
  hold, unresolved controlled roster, legacy separate destination, controlled
  or privileged signup, or missing transaction must not enqueue an owner event.
  Migration 0018 is additive. Never roll it back over recorded events.
- The feed stores a keyed account digest, role, timestamp, policy commitment
  and acknowledgement. It is pseudonymous, not anonymous. Approve retention,
  key stability, roster change handling and access controls before enabling it.
  A database failure while adding an event aborts that registration transaction.
- Dedicated worker: read matching rows and update only consumed using a
  dedicated PostgreSQL identity. No user-table access or SMTP secrets.
  Record in the owner store before source acknowledgement. Replays deduplicate
  on event digest. Locking and a committed reservation prevent automatic resend
  on uncertain SMTP outcomes. Review unresolved reservations manually.
- The worker needs a current, separate delivery decision, verified mailbox,
  active seat and category opt-in. No logged-in browser is needed. Only new
  eligible events qualify, for at most 15 minutes. Stop on revoked authority.
  The app hold must also revoke both external authority publications.
- Private mail services: only the verification service can sign an inbox
  receipt. Separate service credentials bind purpose, policy or decision,
  sender and SMTP secret to the relevant relay. Never put these in application
  settings, CI, source or chat. Fixed STARTTLS peer, one envelope recipient,
  fixed templates and no signup identity in the message. Provider acceptance
  is not confirmation of inbox delivery.
- The reporting seat cannot grant staff privileges or change course approvals,
  payments or existing accounts. See [authority and recovery](backend/apps/owner_reporting/README.md).

## Release gates

CI builds the protected dashboard with the existing frontend lockfile, checks
JavaScript syntax and produces a temporary asset manifest. It exercises the
real signup views in scratch PostgreSQL, simulated OAuth and two-device proofs,
a local TLS SMTP endpoint and the isolated owner tests. This is not proof of
two independent databases, a deployed browser session, Gmail acceptance or
external possession. No real secrets or production grants are needed.

Before live use, require protected review and green CI for the exact revision,
separate image and fallback verification, approved migrations and restore
rehearsal, real OS identities and least-privilege database grants, supervised
authority publication, private socket and network controls, and a protected
same-origin route for the UI and callback. Confirm hold and revocation behavior
across processes. Require separate release and activation decisions. Enroll
only with owner-controlled GitHub, VPS and two T-Career credentials; verify
the pinned inbox and opt-ins before a separately authorized delivery test.
On failure keep delivery off, preserve event history and investigate before
re-enabling. Never deploy the test receiver or treat a mock as ownership proof.
