# T-Career module completion rule

## Technical ownership and acceptance

Engineering owns architecture, implementation, database integrity, authorization, confidentiality, performance, accessibility, regression evidence, release assessment and risk reporting. Resolve routine technical decisions within approved scope. Founder review is for the product experience and major decisions, not a substitute for engineering QA. Obtain explicit approval for major architecture or security policy changes, changes to business rules or existing entitlements, destructive actions, costs, owner-led credential rotation, publication, deployment or scope expansion.

Test normal sign-in, workspace discovery, object and tenant boundaries, direct API access, permission withdrawal and legitimate dual-role use. Do not attach an unrelated role to make an acceptance journey pass. The non-public internal account classification grants nothing; LMS review requires its existing active reviewer authority and target scope. Preserve historical accounts and report unverified surfaces separately.

For protected features, document authorized actors and verify backend scope, ownership, confidentiality, positive access, negative access, and applicable revocation. Count observed HTTP methods separately from authorization assertions. An assignment must not create the authority it is intended to reference. See [Phase 2 acceptance](docs/platform-role-integrity-phase2-acceptance.md).

## Permanent free-first, hybrid-ready AI policy

T-Career currently has no paid AI budget. Prefer deterministic, academically reviewed services. During Batch 7 permit mock inference only; identify it as simulated. Never treat it as educational advice, proficiency assessment or validated pronunciation scoring. Keep learning available when AI is not. No paid or free external inference, automatic paid fallback, subscriptions, credit purchases, model downloads or real provider activation without explicit approval. Keep sensitive context and answer keys local and operating costs administrative. Reuse the provider registry, access gates, usage ledger and budgets. Future approved local/free/paid providers must be selectable by capability, privacy, feature, quality and spend policy, not hardcoded into learning components. Review exact licenses, storage, egress, evaluation and concurrent cost controls before activation.

## Local storage gate (Windows)

Run every T-Career development build and test, including small Node synchronization and media-origin checks, in a process that dot-sources `tools/local_preview/Use-DevelopmentStorage.ps1`. Prefer `Invoke-DevelopmentCheck.ps1` for standalone commands. Use its project-scoped D: scratch, logs, evidence and caches; keep QA browser profiles disposable and Python verification bytecode disabled. Measure C:/D: free space, pagefile length, committed memory, available RAM and process memory before and after builds and browser gates. Keep Next output inside its own project; use a separate local build checkout when an existing cache or preview must remain untouched. Below 40 GiB report/review, below 30 GiB redirect supported outputs, below 20 GiB pause nonessential work. Never adjust paging or purge data to pass a gate.

## Audit before implementation (platform-wide)

Before every feature, correction, redesign, integration, migration or significant
technical change, inspect the current implementation, relevant local Git history,
original requirements and acceptance reports. Trace the actual models, APIs,
services, components, callers and tests. Compare the reported behavior with the
latest environment; distinguish reproduced defects, hypotheses and missing
evidence. A new prompt is not evidence that a capability is missing.

Record what works, what can be reused, the genuine gap, dependencies, regression
risks and the smallest verification plan. Scale the audit to the risk: a label
fix may need only a short trace; changes to authorization, data, academic claims
or commercial behavior need independent evidence and explicit boundaries.
Proceed with already authorized implementation after the audit unless a significant
architectural, commercial, security or destructive decision needs owner approval.
Audit-only requests do not authorize implementation. Retain the existing risk,
storage, design, regression and personal acceptance gates before the next batch.

## Permanent governance standard

Authentication identifies a person; it does not authorize enrollment, confidential
documents, candidate records, financial configuration or academic decisions.
Do not substitute a Django staff flag, job title or visible workspace for an
explicit current domain grant and its object/tenant scope. Keep public browsing,
academic preview and genuine learner participation separate. Preserve independently
authorized multi-role access and existing enrollment history; never infer a new role
from an old record. Project the same backend decisions into learner and staff actions.

External registration, tenant membership and internal staff appointment are separate.
Use the centralized staff and access management foundation for all new departmental
workspaces and internal roles. Keep one account per person; an appointment is not
a change of the person's external account role. Do not treat a department, job
title, frontend route, selected workspace or token claim as an operational grant.

Every protected operation requires a current backend capability check and,
where applicable, a check of its department, language, tenant and target object.
Use a controlled capability catalog, least privilege and explicit, bounded
delegation. Check the actual actor for separation of duties across all roles.
Do not permit self-promotion. Revocation must remove the affected access on
subsequent requests, including requests made using an existing authenticated session.
Audit significant privileged actions without credentials, invitation secrets or
unnecessary personal information. Preserve independently authorized legacy
access, external roles and organization boundaries; flag ambiguous grants rather
than silently converting or revoking them.

Technical titles do not confer infrastructure or repository credentials.
Reserved roles do not enable unimplemented services, financial authority or
access to private records. A new departmental feature must integrate with the
shared foundation, not create another staff directory or grant system.

New internal appointments and expansions of legacy privileges require verified
accounts. Never manufacture verification evidence or flags during migration.
An unverified legacy exception is limited to the grant, holder and scope that
actually existed at cutover; flag it for review and require verification before
production release. Do not let a Django group, direct grant, old invitation or
cached session reactivate a suspended/revoked managed capability. Audit
significant verification and access changes without recording secrets.

Staff appointment activation requires three independent facts: a verified email,
a current staff identity attestation by a trusted administrator other than the
subject, and an explicitly accepted appointment to a controlled role and scope.
Public email verification also sets is_verified and is not identity proofing.
Store method, date, status, verifier, limited remarks and revocation history;
never store identity document copies in governance. Keep QA attestations out
of production authorization. Attestation revocation suspends internal access,
not unrelated external roles. Production identity-proofing and privileged MFA
remain release gates.

## Mandatory non-regression gate

### Authorization evidence is an acceptance gate

For every feature, correction, redesign and integration, record the original
requirement; the allowed and prohibited actors; ownership, organization and
verification requirements; confidential fields; and the effect of revocation on
an existing session. Identify the authoritative backend decision for each entry
point, including alternate APIs, admin actions, downloads, asynchronous workers
and persistent connections. Use the established permission services. A role
selector, hidden link, successful login or passing functional suite is not a
security boundary or proof of security acceptance.

For protected operations, exercise the permitted actor and an otherwise similar
actor missing the relevant grant, including at the API independently of the UI.
Test resource ownership, cross-account and applicable cross-organization access,
revocation, and the absence of confidential fields and unintended side effects.
Verify role-specific navigation separately. Use disposable records, not real
private data. Match depth to sensitivity and document why a category is not
applicable; an untested applicable case stays open.

For role-dependent acceptance, inventory the fixture's primary role, profile,
tenant memberships, appointments, groups, direct grants and framework flags.
Test each responsibility against a least-privilege fixture and a matched
control before using a separately labelled, intentional multi-role fixture.
If there is no neutral primary role, name the carrier and its residual rights;
do not call it role-only. Test ordinary login without a return URL, default
dashboard, account menu and workspace switcher, foreign dashboard by direct
navigation, backend allow/deny, ownership, tenant isolation, revocation on
an existing session and logout/account isolation. A forced redirect, seeded
assignment or framework superuser is not a substitute. A missing workspace
must not be resolved by granting an unrelated role to pass acceptance.

Report the original requirements addressed, working functionality reused,
authorized roles and backend scope, positive and negative evidence, historical
record protection, actual regressions, remaining limitations, risk and storage.
Distinguish source inspection, prior evidence and fresh verification. Never
recommend personal acceptance with a confirmed unresolved critical authorization
defect. Referential inventories and test counts do not substitute for assertions.

Preserve owner-approved behavior, existing data, API compatibility and security
controls. Make the smallest focused, additive change; leave unrelated components
and working designs intact. Identify any unavoidable breaking change beforehand
and obtain owner approval before changing approved product behavior.
Run the regressions for previously accepted workflows, not just the new feature.
Before handing over classroom work, run the classroom acceptance suite documented
in `docs/sprint3-step7c-increment2.md`, including two independent Chrome sessions
at desktop and mobile widths with real local services. Unit tests alone do not
prove the end-to-end experience. Report failures and untested cases explicitly.

## One feature at a time: mandatory acceptance gates

For every sprint, inspect the code, reproduce the defect or establish the requirement, state the expected behavior, and implement the smallest complete change. Do not start the next major feature before owner approval.

- Gate A (code): add regression coverage and run applicable automated, database, security and build checks. Report actual results, outstanding failures and checks not run.
- Gate B (local browser): start or refresh the actual local Django and Next.js application. Verify the intended role's journey in Chrome at desktop and mobile sizes. Mockups, isolated component tests and screenshots do not replace this step.
- Gate C (owner): provide the exact URL, required role, actions, expected results and known limitations. Stop until the owner personally tests and explicitly approves this feature. Passing A or B never grants C.

For owner-reported issues, reproduce, identify the cause, fix, regression-test, refresh the local preview and request verification again before advancing. Do not push or deploy without separate authorization.

Before declaring a module complete or starting the next approved sprint:

1. Verify the acceptance criteria through the normal user journey with the intended roles and persisted records. Cover permissions, failure and retry paths, and existing callers affected by the change.
2. Automate repeatable regression checks for the critical journey. Keep those checks running on later changes. When fixing a defect, add coverage for the observed failure at the layer where it can be detected.
3. Run the relevant backend tests, migration checks, frontend type-check, lint, build and integration checks. Report what ran, the results and any unverified criteria. A failed or unverified release criterion keeps the module open.
4. For an authorized deployment, verify readiness and a user-facing smoke test on the deployed revision. For Courses, load the catalog, follow a listed course link and confirm the expected title appears. Record deployment verification separately from local acceptance.
5. Monitor critical journeys and dependencies in operation. A restart can restore service; close the underlying incident only after documenting the cause or remaining uncertainty, assigning follow-up and verifying the corrective action.

Include the acceptance evidence and remaining risks in each sprint report. Preserve completed workflows when improving performance or adding modules.

Before coding, trace consumers, define acceptance and failure cases, and review privacy, accessibility, concurrency, migration and recovery. Prefer incremental compatible changes. Use PostgreSQL for PostgreSQL concurrency claims. Exercise mobile and keyboard journeys, duplicate submissions, expired sessions and dependency failures. Verify the deployed candidate before a demo. Report implemented, tested, integrated, demo-ready and production-ready separately. Mark unexecuted checks NOT TESTED. Track temporary debt with replacement criteria.

Ordinary users receive a friendly explanation and a practical next step, without HTTP codes, incident references, stack traces or implementation details. Preserve HTTP semantics and necessary machine-readable API contracts, but do not display technical identifiers in ordinary error messages. Keep correlation, monitoring and audit diagnostics in protected systems. Capture UTC time, component, operation, severity, verified cause or exception type, originating stack and correlation ID. Propagate correlation into related asynchronous operations. Preserve exception chains without logging secrets, request bodies, personal records or raw provider responses. Test both channels, error status, recovery and absence of sensitive data. Reuse existing monitoring.

Report defects with ID, component, observed and expected behavior, reproduction, verified cause or unknown, source, impact, severity, resolution, regression check and result. Include preventive risks and remaining uncertainty in sprint reports.

## Specialist-driven development and design excellence

### Permanent interface standards

Actionable summary statistics should link directly to their underlying authorized
records whenever an appropriate detail view exists. Make the whole summary
keyboard-accessible, carry its filters and reporting period into details, and
keep zero-count summaries actionable with an honest empty state.

Every field whose purpose needs identification must have a clear visible label,
programmatically associated with its control. Use native labels and fieldset/legend
for groups. A placeholder, initial value or icon is not a label. State units (for
example minutes per day, hours, percent or currency) and distinguish required from
optional information. Where needed, associate concise help and nearby actionable
validation errors with their field. Do not duplicate an already visible, accessible
name or decorate every control with an icon. Preserve keyboard operation, visible
focus and screen-reader feedback. Use consistent spacing, alignment, typography
and input styling; test responsive layouts and light and dark appearances.
Show a red asterisk beside every compulsory field caption or required group legend,
with a visible "* Required fields" explanation. Identify optional data fields with
"(Optional)". Do not append markers to individual choices in a required group,
or to buttons and display/navigation controls. Never duplicate required wording,
treat a placeholder as a label, or remove actionable validation messages. Trace
requirements to the actual action, including conditional rules and server defaults.
Use native required semantics or aria-required with the existing validation handler.
Do not block partial drafts. On validation failure retain inputs, show specific,
associated inline errors, highlight the affected fields and focus the first invalid
control. Verify dynamic and read-only states, both themes and responsive layouts.
For form changes, run `node frontend/tests/form-label-audit.mjs` from the repository
root and check actual labels, focus and errors in Chrome. A clean source scan is
not a substitute for testing dynamic controls with the intended role.

Apply the same standard to learner, teacher, moderator and administrative journeys.
Use the existing design tokens and icon library. Use semantic icons for destinations,
actions, educational categories or states when they aid recognition; replace interface
emoji, not user-authored content. Never add decorative icons to every label.
Pair icon-only controls with an accessible name, keyboard focus and an accessible hint.
Choose navigation, tabs, buttons, disclosure, selects and form controls according to
their purpose. Keep links for navigation, but give primary tasks clear action styling.
Use consistent typography, spacing, color, borders and targets. Separate current work
from history, use compact lists for records, and reserve cards for individual items
that benefit from grouping. Avoid empty panels and repeated vertical scaffolding.
Reuse shared role-aware navigation, meaningful labels and active states. Verify
desktop, tablet and mobile reflow, keyboard operation and light/dark contrast with
the actual signed-in roles, not only screenshots or unit tests. Tutor marketplaces
may inform usability; keep T-Career's visual identity and implementation independent.

Dashboards must balance the whole page, not merely fit the viewport. Group
related tasks by role, avoid duplicate destinations, and let sections take only
the space their content needs. Empty states must remain compact and useful; do
not reserve an empty column beside a stack of unrelated content. Check complete
page screenshots with empty, short and long content at desktop, tablet and
mobile widths in both themes. Review alignment, reading order, density and
unnecessary scrolling in addition to overflow, labels, icons and keyboard access.

Apply the relevant senior discipline to each change. Name the user journey, its failure modes and the evidence needed for acceptance before implementation. Work within approved scope and release gates. For the English pilot, preserve the December 18, 2026 target without waiving security, academic review or accessibility checks.

- Frontend and design: reuse the design system. Verify hierarchy, spacing, typography, form labels, contrast, keyboard/focus order, status announcements, small-screen reflow and touch targets. Exercise loading, empty, validation, denied, network failure, retry and success states on the actual journey. A viewport screenshot is not an accessibility audit.
- Backend and data: keep Django ownership boundaries explicit; validate at the API boundary, enforce invariants in the database and recheck authorization in services and queries. Use allowlisted response fields, bounded queries, atomic transitions, idempotency where needed, and reversible migrations. Test denial, contention and rollback on the appropriate database.
- Assessment and evaluation: specify the construct and item blueprint, review items and accessibility independently, version the bank and rubric, verify scoring boundaries and retakes. Record what was measured and what was not. Do not imply certification from a provisional placement result. Use only reviewed, rights-cleared media.
- Cross-disciplinary acceptance: preserve existing behavior and privacy, minimize complexity, and pair safe user recovery messages with correlated private diagnostics. Record specialist checks, method, result, limitations and remaining risk in the completion report; do not substitute a title, a green build or a skipped test for evidence.
