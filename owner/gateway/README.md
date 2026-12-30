# Private owner gateway: local review only

Base: [#48](https://github.com/passayah45-lgtm/tcareer/pull/48), merge
`06772cbd9320089b08579d44537cbf10f94c273c`. These files are **not**
installed by the main deployment, enabled on boot, or approved for public
routing. Do not add this listener to the public site or forward public
traffic to it. This is an isolated gateway prototype, not an activation procedure.

## Trust and isolation

- The gateway is a dedicated, unprivileged Nginx identity. Its private
  network has only loopback; it uses a temporary review TLS identity. No
  account, seat or admission grant comes from the gateway. Serving the
  static shell does not imply access to reporting data.
- The listener accepts only the expected host and SNI. The dashboard and
  seven static files have fixed paths. The twelve application routes use
  exact raw path and method checks; only the callback accepts a query.
  Do not expose the asset manifest, directory listings or a catch-all
  frontend. Never record callback arguments, bodies, credentials or cookies.
- Only the reporting listener is shared. The socket unit hands an open
  Unix listener to Gunicorn, with a separate gateway group, without sharing
  the reporting group or relaxing the 0700 runtime directory. The service
  drop-in is review-only. An active socket can start its service; verify
  coupled stop/revocation behavior with a real service manager before any
  release. A closed reporting grant must remain closed independently.
- Only the two owner cookies, origin, content type and CSRF header are
  forwarded; Host and HTTPS are set at the trusted edge. The existing app
  enforces the session, CSRF, ownership, admission and mailbox requirements.
  The callback retains an origin-only referrer for its confirmation POST.
  An upstream operation is never automatically replayed by the gateway.
- Registration signals, decisions and mail remain in separate processes.
  The gateway has no authority to select a recipient, subscribe the owner,
  publish a decision or enable egress. The worker and relay units stay offline.

## Review evidence and remaining work

The candidate CI runner invokes `owner/ci/check_gateway.py` for static
socket, service and proxy checks. These are not a substitute for integration
testing. A local external harness also used temporary, isolated Linux
containers on two review base images. Real Nginx with a test certificate
served the built assets and forwarded requests to Gunicorn with simulated
socket activation. A separate TLS journey used a disposable Django WSGI
fixture and SQLite store, an existing synthetic seat, a simulated
authenticator, distinct publisher and relay processes and an in-memory
mail handoff. It checked admission denial, session and CSRF cookie flow,
mailbox verification and replay denial, explicit student consent, logout,
one local notice with the web process stopped, duplicate suppression and
hold revocation. This did not sign in a real founder or contact Google.

Before considering a live connection, review private ingress and identity
controls, TLS issuance and rotation, socket lifecycle and peer permissions,
rate limits and redacted monitoring. Prove deployment and recovery on final
artifacts, configure the registration feed, verify isolated PostgreSQL grants
and provider-specific egress, and separately authorize release and activation.
Actual enrollment, inbox proof and category opt-ins still require the owner.
