# Installation reporting service: inactive candidate

The [production policy](../../../REPORTING_POLICY.md) is approved, not
activated. This app is absent from normal settings, routing,
worker schedules and the demo. The opt-in event feed is off by default. The local Django URL
configuration is tested in isolation only. Do not mount these commands
directly, enable a feature flag, or issue a seat from this document.

## Authority boundary

This design trusts current installation control for one purpose, not
independent personal identity. A compromise of common control remains a
risk. Never write staff approvals, use an existing Super Admin session,
replace the old account, lift an active hold or reuse backup credentials.

A separately approved, trusted provisioning process must establish the
installation and unique epoch, immutable GitHub numeric user and repository
IDs, dedicated OAuth client, dedicated VPS and inbox verification keys,
two independently enrolled T-Career credentials, exact approved Gmail
destination and policy expiry. None can come from the reporting request.
Use a protected server-side configuration; never log the Policy, Ceremony,
provider bodies, session secrets, verification responses or handoff tuple.
The database seat must already exist with the matching policy commitment.
The [dormant-seat helper](../../../tools/security/owner_seat_provision.py)
is for the separate supervisor, not the web or reporting process. It consumes
a finished first-use page and a separate review. It requires both monitored
snapshots, a held configuration and a dedicated provisioning login. It does
not publish approvals, install credentials, activate access or enable mail.

### Supervised first-use boundary

The protected supervisor uses [Window.prepare_dormant](../../../tools/security/first_use_window.py)
with a [HeldProxy](../../../tools/security/first_use_channel.py), never a web
worker object. Ordinary Window.finish remains non-writing. Only two public
registrations cross the private channel in the reply, alongside the
transaction identifiers. The supervisor verifies them against its own
target and reviewed commitment. Do not put a database credential, a
provisioning permit or the supervisor group in the registration process.

The [provision monitor](../../../tools/security/owner_provision_monitor.py)
must be authenticated with the launcher outside the pinned first-use bundle.
It cannot supply the original decision. An attended protected operator path
must provide a separate root-private decision at
`/run/tcareer-owner/prepare-seat.json` for the exact release, package, target,
browser binding, deadline, reviewed credential pin and purpose
`prepare-reporting-seat-v1`, with an integer UTC approval time. This is
neither a web request nor an approval derived from CI or site health.
Any change, withdrawal, expired monitor, disconnected supervisor or elapsed
30-second approval window ends publication. Polling never renews consent.
The launcher must also retire the source decision and the one-use channel.

Keep all three root-owned 0750 directories distinct. Only the registration
worker's group reads the first-use snapshot. Only the supervisor's group
reads the separate provision-window and provision snapshots. The supervisor
rechecks both snapshots and its revocable window before transaction exit.
Never give the two processes a shared group to work around a failed check.

Provision only in a new, isolated reporting database with visible empty
history, constrained revision-zero inserts and no update or deletion rights.
Retire the provisioning login and connection before enabling the separate
enrollment and reporting roles or filtering registration rows. If existing
row filtering or prior data prevents verification, stop; do not disable
the filters or reseed. A partial or uncertain result requires inspection.
The held result grants no access. Later enrollment requires separately
approved GitHub and VPS proofs and both credentials. Delivery still requires
a permitted source, verified receipt, category consent and a distinct
delivery decision. No production service or approval is installed here.

There is no signup, replacement or automatic reseed on missing state.
Rotation is not implicit: an updated configuration does not inherit a seat.

[Proof checks](proofs.py) use the dedicated GitHub OAuth authorization
code flow with state and PKCE, requesting no scopes. The backend checks
the authenticated user and the original public, active, non-fork repository
by ID. Only GitHub's fixed hosts are used; provider redirects are refused.
Reject extra scopes. After receiving a well-formed token the connector
requests revocation of that single token in a finally block, including
on identity failure. Missing confirmation (HTTP 204) blocks enrollment.
Do not infer successful revocation on timeout. Before live use, verify
the real provider and refresh-token lifecycle, egress and incident response.
Provider sign-in is not proof of a human review.
See [GitHub OAuth documentation](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/authorizing-oauth-apps).

## Ownership exchange

[Enrollment endpoints](enrollment.py) require the exact HTTPS origin, a
pre-existing secure server-side session, CSRF checks on POSTs, an explicit
admission gate on every step and a dedicated private cache. Admission is
not a query parameter, identity assertion or login. The gate must consult
protected current state, check the admitted operator and session, enforce
limits, and reject missing or stale evidence. The runtime consumes a
protected grant; no HTTP route can approve admissions.

The local [operator core](../../../tools/security/owner_admission.py)
opens a 120-second pairing window for one purpose only. It requires a
matching release and policy, a clear hold and a monitor observation less
than 30 seconds old. Missing or invalid observations close the window.
GET /owner/admission/csrf primes CSRF protection. POST
/owner/admission/request with an empty JSON object replaces the session
and returns a candidate digest and reference, not a usable session secret.
The operator must compare the full reference from the intended browser
through a trusted channel before approving that candidate. Never automate
approval by echoing a browser response. Enrollment and reporting require
separate grants, capped at five and thirty minutes from window creation.
Pairing never substitutes for a passkey. Tests simulate the monitor and
operator; there is no deployed authority publisher.

1. Start reserves a 120-second window and returns public credential options,
   the canonical transaction transcript and a reference. The PKCE verifier
   and browser binding secret stay on the server. A change in transcript
   format invalidates older ceremonies; never resume old sessions.
2. The [deployment confirmation library](../../../tools/security/owner_vps_confirmation.py)
   signs only a new enrollment against an operator-provided full reference,
   local policy pin and matching dedicated Ed25519 key. Its caller must
   check the actual installation, approved release and local pin provenance
   independently of the request and present the transaction for explicit
   comparison. The key stays outside web and worker hosts/processes in
   protected operator custody. This library does not read keys, inspect a
   server, grant shell access or prove where a test signature was made.
3. Submit two distinct user-verified assertions and the deployment
   confirmation. Both are checked before the browser may proceed to
   GitHub. The fixed callback validates state against the same browser
   session. A GET displays the reference for final confirmation and never
   changes a seat or signs in. Deny unexpected parameters. Exclude callback
   URLs, request bodies and credentials from gateway, APM and error logs.
4. The final CSRF-protected POST consumes the cached response and database
   challenge, verifies signatures again, exchanges the OAuth code, checks
   numeric owner and repository identity, then checks the deployment hold
   and current policy again. Enrollment does not establish a dashboard
   session, confirm Gmail or subscribe to any registrations.

The local tests use expiring memory cache entries. A real shared cache must
support atomic add/delete, bounded retention, protected transport and no
backups of transient OAuth codes. A lost response is not an enrollment
retry instruction: reconcile seat and audit state before a new ceremony.

## Attended signing boundary (not provisioned)

The [operator adapter](../../../tools/security/owner_vps_operator.py) belongs
only in a protected Linux operator context. Never package it with Django,
expose it as an HTTP endpoint or give application users access to its files.
It takes no arguments and requires a foreground private terminal. The
operator compares the full reference and release before confirming once.
Use isolated Python with trusted installed modules, a bounded service
lifetime, no terminal recording, no logging of IO and no network access.
No service, key, monitor or enrollment UI is installed by this checkout.

Required trusted inputs, independent of the browser and database:

- Root-only installation.json: host (domain-separated machine-id digest),
  approved 40-hex release, policy commitment, dedicated Ed25519 public_key
  in hex, and expires (Unix seconds). Machine binding detects mistakes,
  not VM cloning or root compromise.
- Root-only current.json: a separate protected release monitor must
  atomically supply release, policy, boolean hold and checked (Unix
  seconds) from actual running state. Never synthesize it from the pins.
  A hold, absent monitor, future time or age of 30 seconds fails closed.
- A dedicated 32-byte private signing seed provided only for this invocation
  by systemd LoadCredentialEncrypted as enrollment.key. Never reuse a host,
  backup, OAuth or mail secret. Nothing generates or provisions it here.

The adapter checks state before approval, before key access and before
returning the result. The backend still enforces single-use consumption.
Synthetic tests exercise the protocol, not Linux terminal isolation, systemd
custody or live release monitoring. Before deployment test those boundaries
in isolation and review whether the proposed operator host is sufficiently
separated from application control. Do not treat shared root as independent
evidence. GitHub registration alone grants no seat; keep device flow off,
with the exact callback https://tcareerjobs.com/owner/github/callback.

## GitHub credential boundary (not installed)

The [attended store](../../../tools/security/owner_github_store.py) is a
preparation artifact, not a deployment instruction. Do not generate a real
secret until the operator host, destination, recovery plan and separate
reporting service are approved. Never use the numeric application ID in
place of the public OAuth client ID. Check the exact registered callback,
app owner and client ID against trusted policy before entering anything.

The tool expects an existing systemd host key, a root-owned mode 0700
/etc/tcareer-owner and a private, non-recorded Linux terminal with isolated
Python. The two hidden entries must match. It seals client ID and secret
together via systemd-creds, checks the round trip in memory and creates
tcareer-owner.github.encrypted once with mode 0600. Failure is a hold:
inspect privately, never replace an existing file automatically. No
plaintext .env, command arguments, source files, screenshots or chat.
Host-bound encryption does not defend against host root compromise.
Rotation/revocation and recovery need their own approved workflow.

The [reader](github_storage.py) expects LoadCredentialEncrypted with ID
tcareer-owner.github in a dedicated non-root tcareer-owner-reporting.service,
not a shared web, scheduler or worker unit. It requires a read-only credential
mount and a single-link file. It accepts mode 0400 owned by the service
user or systemd's root-owned mode 0440 with the exact Linux access ACL
granting read only to root and the service UID. Confirm actual
systemd ownership, isolation, disabled debug/core dumps and HTTP error
redaction before live use. Plaintext Django settings are rejected. The local
[Linux drill](../../../tools/security/check_owner_github_store.py) uses
synthetic data, private mounts and a disposable key; it simulates the
service credential directory, not a running production unit.

The [reporting preparation library](../../../tools/security/owner_reporting_store.py)
uses the same no-overwrite storage with separate credential names. The
runtime package includes public policy material and a fresh Django key;
it is deliberately disabled with hold on, so it cannot start the service.
The issuer package binds a separate signing key to the policy, address
digest and expected public key. Only an isolated verifier may receive
this package. Never mount it in the reporting runtime or delivery worker.
There is no SMTP password, active configuration or enrollment in either
package. Storage drills use only temporary synthetic credentials.

### Sender preparation (local library only)

The separate `prepare_sender` helper prepares one credential from two
matching private entries. It has no command line, sign-in authority, listener
or send action. The same validation used by the SMTP adapter rejects a
sender equal to the destination, including a dotted spelling.

- `tcareer-owner.verification-smtp` is for the inbox verifier only. It is
  bound to the reviewed policy pin and cannot be used as a notice credential.
- `tcareer-owner.notice-smtp` is for the notice relay only. It requires a
  delivery decision with the same policy, destination and policy expiry.
  Its binding includes the release, activation window and decision ID.

Use the matching credential name at directory preflight. No plaintext
secret is accepted from settings, a browser or a queue. The credential
format permits 16-byte provider secrets only for these SMTP payloads.
Both seals use the pre-existing no-overwrite and readback checks. The
fixed filenames mean a new decision needs an explicit rotation workflow;
do not automatically replace a credential on expiry. The reporting and
worker processes must not have access to either of these files.
Preparing a sender is not an enablement decision, proof of provider
acceptance or proof of delivery. Both relay service launchers, private
mounts, approved rotation and operator-controlled provisioning still need
review and installation before live use.

### Relay startup (offline review)

The [launcher](../../../tools/security/owner_mail_launcher.py) accepts no flags.
Its non-root Linux account determines the allowed caller, credential directory
and socket. The reviewed service templates have no install target, automatic
restart, IP sockets or external network. They are intentionally incapable of
delivery to Gmail. Do not treat them as a deployment recipe.

| Relay account | Socket group | Authorized peer | Encrypted input suffixes |
| --- | --- | --- | --- |
| tc_owner_inbox | tc_owner_runtime | tc_owner_runtime | inbox-policy, inbox, verification-smtp |
| tc_owner_notices | tc_owner_notice_readers | tc_owner_notice_worker | notices, notice-smtp |

Require distinct non-root UIDs, dedicated groups including private groups
named for the relay accounts, and no extra memberships. Only the authorized
peer and corresponding service may access each socket directory. Confirm
these assignments separately from the main application. Validate read-only
code ownership and credential mounts before startup. Do not give either
relay Django settings, GitHub credentials, database access or the other's key.

The inbox policy preparer always creates a disabled, held package. An approved
issuer additionally needs a current reporting window at startup; changing the
window invalidates the running process. The background relay instead uses
the approved notice decision and must not depend on a browser session.
When idle, each launcher rechecks authority every second. A lost or changed
grant stops the process; it cannot resume from a stale socket. The SMTP
adapter also checks authority at handoff. It cannot retract an in-flight
message. Exit 77 is a stop for inspection, not a reason to resend.

The offline check substitutes the local executable for systemd syntax
verification. A container rehearsal uses synthetic accounts, private
read-only mounts and no network, not the host's systemd manager. Live
supervision, provider access, consent and rotation require separate review.

### Credential preflight

The [one-shot unit](../../../tools/security/systemd/tcareer-owner-reporting.service)
is a local candidate for an attended readiness check. It has no install
target, network access, listener or automatic restart. Its isolated Python
entry point is a root-managed copy of github_storage.py. It compares the
encrypted credential's embedded client ID to a separately provisioned
public pin, /etc/tcareer-owner/github-client-id (20 ASCII bytes, no newline).
Never derive this pin from the secret file. Check it against the registered
OAuth app and approved policy. Keep the unit and script root-owned and
non-writable by the service. Exit 0 means local format and binding only;
77 or any other failure means stop. No credential is returned or retained
by the preflight after exit.

The [WSL systemd drill](../../../tools/security/check_owner_credential_service.py)
checks the unit and runs transient equivalents with random names, synthetic
LoadCredential inputs, the same sandbox and no real GitHub requests.
It does not initialize the WSL machine key. The encryption drill separately
uses a disposable key inside a private namespace. Neither establishes that
LoadCredentialEncrypted has run under the actual VPS manager. Check that
boundary before any enrollment. This preflight cannot serve web requests:
an approved dedicated reporting runtime must still be packaged and tested
with its own private credential mount, outbound GitHub access and admission
gates. Never forward a secret from this test to the shared web process.

## Dedicated runtime (local candidate)

[The WSGI factory](runtime.py) uses [a separate unit](../../../tools/security/systemd/tcareer-owner-runtime.service),
not the network-disabled preflight. No install target, forwarding rule, public
listener or automatic activation is supplied. It runs one synchronous Gunicorn
worker on a private Unix socket. Volatile OAuth state and rate counters are
per worker: do not scale, hot-reload or overlap workers. A restart loses these
controls; invalidate admissions and reconcile uncertain operations first.
Require separate persistent admission rate limits before release.

The runtime loads its own read-only systemd credentials: the bound GitHub
credential and independent client ID, plus encrypted tcareer-owner.runtime.
The latter contains the Django secret key, release commit, policy, enabled
decision and hold decision. Public keys and WebAuthn credentials use hex.
Only the dedicated runtime account should have peer access to its isolated
PostgreSQL database. Neither tables nor a seat are created at boot.

An independent trusted publisher must atomically refresh a root-owned
active.json in /run/tcareer-owner-authority, group tc_owner_runtime, mode
0640, based on actual current release, policy, hold, operation purpose,
server-side session binding and absolute expiry. The grant must be less
than 30 seconds old. The service cannot mint one. The session secret is
not a browser-supplied grant. A different grant during the GitHub exchange
blocks the final database decision. No production publisher, operator console,
public gateway, Gmail relay or delivery worker is installed here.

### Local process integration

The [attended publisher](../../../tools/security/owner_publisher.py) takes an
exclusive directory lock and requires an empty, root-owned 0750 authority
directory with the configured reader group. It publishes a 0640 snapshot by
atomic replacement and removes it on close, rejection or observation failure.
Only an authenticated operator can be trusted to supply the full comparison.
The caller must supervise refresh from real monitor evidence. A crash leaves
at most the original freshness interval; reconcile leftover state privately,
never auto-adopt a grant.

The [runtime clients](private_mail.py) and
[isolated service handlers](../../../tools/security/owner_mail_service.py)
use separate Linux Unix sockets. Both sides check the peer UID before
accepting data. Each service owns a 0750 directory and a 0660 socket.
Requests are bounded to 512 bytes and one exchange per connection.
Only the reporting UID may contact the inbox verifier; only the worker UID
may request an alert by category. The address, subject and message body are
never selected by the caller. The inbox key stays in the verifier. The
runtime uses the verifier client even when its socket is absent: there is
no direct receipt fallback. The worker adapter is not installed on the web
process. Monitor and service identities must be protected independently.

Only inbox verification requires a current reporting session. Never
extend an owner session to obtain unattended delivery.

### Background registration notices (local only)

The [worker](background.py) has no browser routes or session backend in
its installed apps. Its [service definition](../../../tools/security/systemd/tcareer-owner-notice-worker.service)
has no install target, automatic restart or internet socket access.
It receives only the separate encrypted tcareer-owner.notices credential.
Preparation writes a disabled package. The worker never reads a GitHub
secret, inbox signing key or SMTP password.

A separate, externally reviewed [delivery decision](delivery.py) binds
the release, policy, fixed address, unique decision ID and UTC start and
expiry (microseconds). Derive it from the verified policy. Never reuse a
decision ID, including after a hold, restore or process failure. Cap the
decision at seven days and at policy expiry. The notice publisher requires
a separate observation of that exact decision, clear hold and checked
timestamp less than 30 seconds old. Its root-owned directory is
/run/tcareer-owner-notice-authority with a dedicated reader group for the
worker and notice relay only. Never copy a browser grant here. Revoke
both publishers when a deployment hold is imposed.

The worker scans at most 20 eligible events per pass and waits 30 seconds
between passes. Only new, non-controlled registrations after activation,
opt-in and delivery approval qualify. Eligibility ends 15 minutes from the
original event or earlier on consent, verification, policy or approval loss.
Migration 0002 leaves all preexisting deadlines null. A change in consent
or decision invalidates pending notices. A committed reservation is never
automatically retried. A timeout or relay refusal stops the worker and
requires reconciliation; an accepted handoff is not proof of delivery.

  The candidate includes a transactional feed and a Gmail SMTP adapter.
  No production integration is installed. The tests supply synthetic
  evidence and a private mail receiver only. Keep delivery disabled pending
protected review, provider checks, revocation and recovery rehearsal.

The isolated smoke test runs the command on an offline review image with
synthetic files, a temporary socket and no database access. It checks
unadmitted dashboard and admin denials. Separate database tests cover the
admitted paths with a simulated provider. Systemd syntax review substitutes
the local Python executable only. Before deployment, verify the pinned
venv, credential provenance, encrypted mounts, release publisher, database
permissions, socket ACLs and trusted TLS proxy. Only the trusted gateway may
set X-Forwarded-Proto. Suppress request and callback logging upstream.
Constrain outbound access separately; address families are not a host allowlist.

## Reporting API (isolated URL configuration only)

Enrollment refuses missing or malformed server-side GitHub secrets before
reserving a challenge. This is a configuration check, not a live exchange.
Never provide a secret via the browser, a URL, a test fixture or chat.

The reporting routes require a separate OWNER_REPORTING_ADMISSION
gate even after enrollment. A reporting session is not a staff login.
Use a dedicated server-side session and enforce rate limits at admission.

- POST /owner/reporting/start with operation login, mailbox, on:<role> or
  off:<role>. The response includes the passkey options and transaction reference.
- For login and preference changes, POST /owner/reporting/finish with
  the same operation and reference, a user-verified assertion and null
  receipt. Login rotates session and CSRF credentials. The reporting
  handle stays in the server-side session.
- With OWNER_INBOX_VERIFIER configured, mailbox uses POST
  /owner/reporting/mailbox/send with reference and assertion, then POST
  /owner/reporting/mailbox/confirm with reference and the 16-hex-digit
  inbox code. Never accept a destination or browser-supplied receipt in
  this flow. The direct signed receipt path is disabled with this verifier.
  The first confirmation attempt consumes the pending proof. Verification
  does not subscribe any category.
- GET /owner/reporting/dashboard returns aggregate counts and preference
  state only. Enabled preferences do not imply a worker or delivery.
- POST /owner/reporting/logout with an empty JSON object invalidates
  the reporting handle, clears admission and rotates the CSRF credential.

The [local relay cores](../../../tools/security/owner_mail_relay.py) use
injected transports, not configured mail servers. The inbox verifier keeps
a single pending digest until the original two-minute deadline, with a
60-second cooldown and three issues per 15 minutes per process. This is
not durable or shared rate limiting. Only this issuer holds the signing
key; it must run outside the web process. The separate delivery adapter
accepts only the pinned Gmail destination and approved category subjects,
with no registrant data. Tests inject in-memory mail and synthetic keys.
Real use needs authenticated private service connections, persistent
limits, a trusted current-state source and separately reviewed delivery.

## Internal interface

- Run begin only after admission, server-side rate limits and CSRF checks.
  Keep the Ceremony and random browser binding in protected server-side
  state. Return only the public options and, when necessary, redirect URL.
  Display the exact action, installation, scope, devices and destination
  commitment for review. Do not put the session handle in a URL or JS.
- Complete must run outside request-wide database transactions. It first
  spends the one-use intent under lock, then verifies evidence outside the
  lock, then checks the current policy, hold, pending intent, session,
  revision and 120-second deadline again. A failure after spending requires
  a fresh intent. Audit and state updates commit together.
- Enrollment checks both pinned WebAuthn credentials, GitHub and a
  deployment confirmation for this challenge. Login is a separate action
  issuing a 30-minute reporting-only handle. Authenticator provenance and
  actual physical device separation are NOT established by two public keys.
- Mailbox confirmation additionally requires a separate registration-only
  signature for this exact challenge after successful inbox control proof.
  The candidate receipt lifetime is seven days, bounded by the policy.
  It resets opt-ins. Each category edit requires a fresh passkey assertion.
- A trusted registration adapter must exclude controlled accounts, use the
  original creation timestamp and supply a stable, domain-separated keyed
  event digest. Never pass raw user identifiers or request-controlled flags.
  Count only post-activation events. No automatic subscription, login
  fallback, historical backfill or suppression of security notices.
- dispatch_notice requires a trusted OWNER_REGISTRATION_HANDOFF adapter
  (installed only in local tests). It commits a one-shot reservation, then checks consent,
  suspension, policy, role and delivery state again, with a five-second
  deadline to start the handoff. The adapter receives only the pinned
  destination and category subject. It must bound its own execution time,
  never retry automatically and avoid sensitive logging. A post-check
  change cannot recall a message already in flight. True means adapter
  acceptance only; a timeout is ambiguous. No automatic resend. Production
  still needs reconciliation, monitoring and an approved worker.

## Unresolved gates

Live issuer custody, the admitted operator console, protected OAuth client
configuration and callback deployment, genuine WebAuthn registration, production browser
session integration, independent device evidence, mailbox
challenge relay deployment, registration feed activation, email worker
installation and loss recovery are not provided. Require an externally protected current epoch and suspension
check after restore: database locks and uniqueness do not prevent a whole
database rollback. Validate policy expiry, lifecycle and recovery, test
concurrency and fallback, review privacy/retention, protect credentials,
complete protected CI, then require separate live policy, release,
enrollment and delivery decisions. If controls cannot be met, stay off.

## Isolated checks

The packaged owner/ci/run.py runner uses only disposable PostgreSQL and
scratch settings. It tests both signup integrations and a separate two-app
version (sessions and owner reporting), including HTTP tests with enforced CSRF.
All GitHub calls are stubbed. No real credentials, network mail or changes
to the existing application database are required.
