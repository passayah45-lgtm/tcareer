# Instructor commercial terms: preparation only

Owner decision, 23 December 2026 IST. This resolves the L10 qualification
questions for testing, not payment authorization, payouts or billing.

Instructors choose their offer, price, duration, currency, availability and
whether to offer a free trial, paid trial or no trial. Examples in the private
planner are not defaults for offers. Existing verified-identity, qualification,
publication and booking requirements continue to apply.

| Product / qualifying minutes at purchase | Platform gross | Instructor gross |
| --- | ---: | ---: |
| Free trial | 0 monetary | 0 monetary |
| Paid trial | 90% | 10% |
| Regular 0 to 1200 | 25% | 75% |
| Regular 1201 to 3000 | 22% | 78% |
| Regular 3001 to 12000 | 20% | 80% |
| Regular 12001 to 24000 | 18% | 82% |
| Regular 24001 or more | 15% | 85% |

Aggregate whole scheduled minutes once per verified instructor across
languages. Require completed delivery and commercial confirmation. No free,
cancelled, no-show, test or extension minutes. Inactivity does not reset
history. Partial, disputed or refunded deliveries require review, not an
automatic adjustment. A late hold preserves history and prevents new quotes
from using an unresolved balance. A later threshold applies only to new
purchases. Preserve the offer revision, price, currency, instructor, learner,
lesson duration and tier for an entire booking or pack. No backfill.

The offline ledger uses synthetic inputs to test these rules; it neither
reads nor updates real hours. Its journal is process-local, not a durable
financial audit log. No enrollment, account, price, authorization or payout
changes. The instructor estimate requires NEXT_PUBLIC_LESSON_TERMS_PREVIEW=1
at build time and never submits its fields.

Before live use require verified service identities and evidence, database
uniqueness and atomic posting, a durable append-only journal with actor,
time and reason, authorized review of adjustments, approved allocation and
rounding rules, fees, tax, dispute and settlement terms. Reconcile every
receipt, refund, delivery, payable and settlement independently. Validate
[Djomy](https://developers.djomy.africa/) merchant eligibility and sandbox
signatures, event replay, transaction status and reversal behavior. A signed
notice alone is not settlement. No subscription or payout activation.
