# Private Founder Control Center connections

Review candidate only. Nothing here installs, enables or starts services. No secrets,
production data, certificates, grants or approval files belong in this directory.

## Connection boundaries

- `candidate.render()` builds the connection delta from the existing gateway and
  service templates. Review the output together with the source release; it is
  not a standalone deployment. Do not enable the original review listener.
- `candidate.render_enrollment()` is an uninstalled first-use profile. It
  requires both dashboard and enrollment prerequisites, a current enrollment
  grant and the dedicated `tc_owner_enroll` identity. Its single synchronous
  worker reads the separate enrollment document, GitHub secret and public
  client ID. The gateway excludes reporting routes. No mail service is
  authorized by this profile. Restrict provider egress separately.
  Before changing profiles, revoke the enrollment grant, stop the worker,
  gateway and listener, verify the old credential mounts are gone, and
  check approval directory ownership for the next identity.
- `candidate.render_reporting()` is a separate, uninstalled post-enrollment
  profile. It requires the stored credential pair and a fresh reporting
  authorization. The reporting process gets only the runtime document and
  public client ID. It uses Unix sockets, rejects enrollment and OAuth routes
  at the gateway, and does not grant alert delivery. It is not a bootstrap
  path. Do not combine the two profiles or reuse an enrollment document.
- The private gateway serves the dashboard at `/owner/center` over TLS on
  `/run/tcareer-private-center/https.sock`. Only the dedicated connector group
  gets access to that socket. The gateway gets separate group access to the
  reporting socket. No public nginx includes, TCP listener or main-app fallback.
- `owner_socket_link.py` is a Linux stream endpoint, not a listener or an
  authorization service. It requires isolated Python, the dedicated connector
  identity, non-terminal streams and no arguments. It verifies the socket
  path and gateway peer before relaying opaque TLS bytes. Idle timeout is
  45 seconds; the five-minute deadline applies even to a busy connection.
  It does not install a transport, configure SSH or establish browser trust.
- The gateway receives its own certificate and encrypted key through service
  credentials. The readiness probe checks the directory and socket ownership
  and permissions. The browser connection still needs a reviewed private route
  that preserves the exact HTTPS origin, SNI, host and OAuth callback. Use an
  isolated browser profile; loss of the connector must not fall back to public
  DNS or leak owner cookies or callback parameters to the public application.
- Inbox verification and background notices use different users, encrypted
  credentials and sockets. Each credential holder is restricted to Unix sockets.
  The transport verifies listener type, owner, group, mode and peer before SMTP.
  Each separate [systemd-socket-proxyd](https://www.freedesktop.org/software/systemd/man/latest/systemd-socket-proxyd.html)
  instance has one configured destination, `smtp.gmail.com:587`, and receives
  no sender credential. The relay itself performs STARTTLS and verifies the
  provider hostname before authentication. No direct SMTP fallback or retry.
  A fixed proxy command is not a host-level network access policy.
- The notice worker depends on the notice relay, not an open browser. Verification
  alone does not grant owner access or authorize registration alerts.

## Release boundaries

### First-pair worker (uninstalled)

The first-pair socket and gateway templates are separate from the default
renderers. Review them with `tools/security/systemd/tcareer-owner-first-pair.service`.
The worker expects one inherited Unix stream listener, root-owned mode 0660,
and the private gateway identity. It never opens a TCP listener. Its isolated
runtime needs the dedicated worker package including the updated
`first_use_worker.py`, `first_pair_service.py`, `first_use_admission.py`,
`first_use_channel.py`, validated assets and locked dependencies. The old
root-only inactive bundle is not this runtime. Do not loosen its permissions.

The trusted parent supplies a short-lived root-owned input snapshot containing
the exact Target fields (public keys encoded as hex) and supervisor PID. The
input is not an authority. The distinct supervisor must create its own
sequenced-packet listener after dropping privileges. Verify the worker's
UID and independently pinned PID on each connection. The first connection
is a lifeline, the second uses the existing admission protocol. On completion
only the commitment goes to the lifeline. A review acknowledgement is not a
grant: a third connection must carry the matching held review. Discard the
result on failure. The supervisor remains responsible for independent
approval, revocation and teardown of the entire window, including its socket.
Do not restart an expired or failed window with the same inputs.

The supervisor-side adapter in `tools/security/pair_supervisor.py` consumes
one already authorized window, a dedicated listener and a private connector.
The launcher must supply process identities independently of the sockets and
obtain a separate operator decision bound to the target, binding, expiry and
credential commitment. Never derive that decision from the worker message.
The adapter closes its channels and window even on refusal. A successful
return is a sensitive, disabled document, not permission to provision a seat.
Do not log it. The adapter is not a launcher or a decision source.

Local socket and unit verification do not establish a production supervisor,
host authorization, browser connection, reporting session or mail permission.

### Attended review (not activated)

Use `pair_review_channel.supervise_reviewed` on the supervisor side and
`attended_pair_review.attend` in a dedicated, non-root foreground reviewer.
The trusted launcher must pin each UID and PID outside the protocol. Use
one connected Unix sequenced-packet socket per attempt. Do not expose this
channel through the web gateway or supply a decision from the worker.

The reviewer requires its own monitored first-use snapshot, pinned target
and the ordered public registrations independently observed by the private
client. Its `prove` callback must use that authenticated client, not the
worker. Complete both fresh user-verified assertions before finalizing the
worker ceremony. The client must calculate `comparison` from its own release,
target reference, binding, deadline and ordered public registrations, plus
the verifier nonce. Never copy a displayed reference from the reviewer.
The operator checks the full reference and separate custody of both devices;
two key IDs alone do not establish physical independence.

The supervisor requests review only for a pending pair. It sends a one-use
challenge, not the worker's commitment. Approval expires within 30 seconds.
On cancellation, timeout, lost supervision or mismatch, close the channels,
retire the attempt and discard its output. Never log tickets, responses,
commitments or held documents. Success only returns the disabled, held
result from the existing supervisor. The production client, launcher,
monitor and later provisioning, login and mail decisions remain separate.

### Private observation and monitoring (not activated)

The launcher must authenticate the private client separately from the
worker, pin all peers before enrollment and pass each non-root process
its own connected, non-inheritable launcher lifeline. Close unrelated
descriptors before dropping privileges. The lifeline carries no messages:
data, EOF or a read error stops observation. Never use the web request
as a lifeline, monitor input or source of public credentials.

On the trusted host, `private_review_watch.watch_views` consumes an already
admitted FirstUseLease. Use distinct client, reviewer, supervisor and worker
groups. The three empty /run/tcareer-review-{client,reviewer,supervisor}
directories must be root owned, mode 0750, with the corresponding group.
Refresh the views while the lease is live; no timestamp is extended. On
withdrawal, close the lifelines, retire all views and stop the whole attempt.
ReviewWatch readers pin the original release, target, binding and expiry.
They require a fresh view for each check. Never restart a closed attempt.

The private client uses `private_pair_observer.PairObserver` with the pinned
`proofs.server()` and the live binding from the client watch. Check options
with begin before each of the four WebAuthn operations and call finish
with the direct credential response. Cancel and close on any error. Before
the last worker finish, give this observer to `attended_private_link.client`
and connect its three one-use sequenced-packet channels to the separate
reviewer. The first carries only the observed public pair and scope; the
next two carry independent assertion exchanges. Display the locally computed
reference only on the trusted client. The reviewer uses its own watch,
supervisor connection and foreground console. Never log these exchanges.

These adapters do not launch processes, admit a lease, authenticate a remote
browser, provision credentials, set a reporting policy or authorize delivery.

### Shared prerequisites

Every rendered service and socket asserts a purpose-specific prerequisite under
`/run/tcareer-owner-approved/`. These are startup checks only, not grants or a
revocation mechanism. No approval publisher is included. The root-controlled
lifecycle must coordinate stop, expiry and revocation with the signed authorities.
Never create placeholder approvals. The runtime and relay checks still apply.

Before activation, verify the exact units under the target service manager,
including identity/group mapping, encrypted credentials, inherited sockets,
startup order, stop propagation, expiry and restart behavior. Verify the private
connector and certificate, protected owner enrollment, GitHub and VPS proofs,
database permissions, provider egress restrictions and separate sender custody.
Test a consented mailbox challenge and delivery only after authorization. Keep
background notices disabled until the recipient and chosen categories are confirmed.

## Tests

`owner/ci/run.py` includes `check_connector.py` for peer and path identity,
deadlines, partial writes and half-close handling. It runs
`check_connections.py` to test the rendered limits,
socket isolation and rejection paths without connecting to a provider. Separate
offline image rehearsals use synthetic approvals and local TLS receivers, with
the system manager's socket ownership emulated. They do not prove live delivery,
provider acceptance, the laptop tunnel or the host service lifecycle.
