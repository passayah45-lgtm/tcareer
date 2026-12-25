"""Offline acceptance cases only. No provider calls, credits, refunds or payouts.

Inputs represent a frozen server quote, authenticated incoming-payment notices,
independent transaction status reads and separately reviewed ledger allocations.
All identifiers and whole-GNF amounts are invented. No pricing or refund policy.
"""

from dataclasses import dataclass, replace
import hmac
import json
import secrets
import unittest
from uuid import UUID, uuid4


@dataclass(frozen=True)
class Quote:
    purchase: str
    transaction: str
    units: int
    total: int
    currency: str = "GNF"


@dataclass(frozen=True)
class Notice:
    event: str
    quote: Quote
    status: str = "SUCCESS"
    direction: str = "payment"
    authenticated: bool = True


@dataclass(frozen=True)
class Settlement:
    # Independent statement totals versus amounts on the lesson ledger.
    received: int
    provider_refunds: int
    provider_fees: int
    bank_net: int
    ledger_refunds: int
    delivered_value: int
    outstanding_value: int
    instructor_pending: int
    platform_gross: int
    allocated_units: int
    disputed: bool = False


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def check_example_notice(body, signature, secret, quote, statement):
    """Synthetic Djomy V2 envelope only. Not an endpoint or proof of settlement."""
    require(isinstance(secret, bytes) and bool(secret) and isinstance(body, bytes)
            and isinstance(signature, str) and signature.isascii(), "missing signature input")
    expected = "v1:" + hmac.digest(secret, body, "sha256").hex()
    require(hmac.compare_digest(signature, expected), "invalid signature")

    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), "duplicate JSON field")
        return obj

    envelope = json.loads(body, object_pairs_hook=unique)
    require(isinstance(envelope, dict) and envelope.get("eventType") == "payment.success",
            "not a payment success")
    data = envelope.get("data")
    require(isinstance(data, dict) and "payout" not in data and
            isinstance(data.get("payment"), dict) and data["payment"], "invalid V2 payment")
    payment = data["payment"]
    event = envelope.get("eventId")
    transaction = payment.get("transactionId")
    for value in (event, transaction):
        require(isinstance(value, str) and str(UUID(value)) == value, "invalid provider identifier")
    require(transaction == quote.transaction and payment.get("merchantPaymentReference") == quote.purchase
            and payment.get("status") == "SUCCESS" and payment.get("currency") == quote.currency == "GNF",
            "wrong payment identity or state")
    gross, net, fees = (payment.get(k) for k in ("paidAmount", "receivedAmount", "fees"))
    require(all(type(v) is int and v >= 0 for v in (gross, net, fees))
            and gross > 0 and gross == quote.total == statement.received
            and fees == statement.provider_fees and net + fees == gross, "payment amount mismatch")
    # The quote is frozen server-side. Neither lesson units nor pricing come from the webhook.
    return Notice(event, quote)


def reconcile(quotes, notices, status_reads, statements):
    """Compare one complete synthetic batch, never apply financial side effects."""
    orders = {q.purchase: q for q in quotes}
    transactions = {q.transaction for q in quotes}
    require(len(quotes) == len(orders) == len(transactions) > 0, "duplicate order or transaction")
    require(set(status_reads) == transactions == set(statements), "unmatched transaction")
    events = {}
    confirmed = set()
    for n in notices:
        require(n.authenticated is True and n.direction == "payment" and n.event, "untrusted notice")
        require(events.setdefault(n.event, n) == n, "conflicting event")
        q = n.quote
        require(orders.get(q.purchase) == q, "quote mismatch")
        require(n.status == "SUCCESS" and status_reads[q.transaction] == (q, "SUCCESS"),
                "confirmation incomplete")
        confirmed.add(q.transaction)
    require(confirmed == transactions, "missing confirmation")
    for q in quotes:
        require(q.transaction and q.purchase and q.currency == "GNF" and
                type(q.units) is int and q.units in (1, 4, 8, 12) and
                type(q.total) is int and q.total > 0, "unsupported quote")
        s = statements[q.transaction]
        require(s.disputed is False, "dispute hold")
        require(all(type(v) is int and v >= 0 for k, v in vars(s).items() if k != "disputed"),
                "invalid ledger quantity")
        require(s.received == q.total and s.allocated_units == q.units, "allocation mismatch")
        require(s.provider_refunds == s.ledger_refunds, "refund mismatch")
        require(s.bank_net + s.provider_fees + s.provider_refunds == s.received, "settlement mismatch")
        require(s.delivered_value + s.outstanding_value + s.ledger_refunds == s.received,
                "unexplained balance")
        require(s.instructor_pending + s.platform_gross == s.delivered_value, "earnings mismatch")
    return len(confirmed)


class LessonReconciliation(unittest.TestCase):
    single = Quote("order-a", "tx-a", 1, 100)
    pack = Quote("order-b", "tx-b", 4, 360)
    delivered = Settlement(100, 0, 2, 98, 0, 100, 0, 80, 20, 1)
    partial = Settlement(360, 90, 6, 264, 90, 90, 180, 70, 20, 4)

    def batch(self, notices=None, statement=None, status=None):
        return reconcile(
            [self.single, self.pack],
            [Notice("one", self.single)] + ([Notice("two", self.pack)] if notices is None else notices),
            {"tx-a": (self.single, "SUCCESS"), "tx-b": status or (self.pack, "SUCCESS")},
            {"tx-a": self.delivered, "tx-b": statement or self.partial},
        )

    def signed_payment(self, **changes):
        quote = replace(self.pack, transaction=str(uuid4()))
        payment = dict(transactionId=quote.transaction, merchantPaymentReference=quote.purchase,
                       status="SUCCESS", currency="GNF", paidAmount=360, receivedAmount=354, fees=6)
        payment.update(changes)
        key = secrets.token_bytes(32)
        raw = json.dumps({"eventType": "payment.success", "eventId": str(uuid4()),
                          "data": {"payment": payment}}).encode()
        signature = "v1:" + hmac.digest(key, raw, "sha256").hex()
        return quote, raw, signature, key

    def test_signed_body_is_only_a_signal_not_settlement(self):
        quote, raw, signature, key = self.signed_payment()
        notice = check_example_notice(raw, signature, key, quote, self.partial)
        statement = {quote.transaction: self.partial}
        with self.assertRaisesRegex(ValueError, "confirmation incomplete"):
            reconcile([quote], [notice], {quote.transaction: (quote, "PENDING")}, statement)
        retry = check_example_notice(raw, signature, key, quote, self.partial)
        self.assertEqual(reconcile([quote], [notice, retry], {quote.transaction: (quote, "SUCCESS")},
                                   statement), 1)
        for body, header, secret in ((raw+b" ", signature, key), (raw, "", key),
                                     (raw, signature, secrets.token_bytes(32))):
            with self.assertRaises(ValueError):
                check_example_notice(body, header, secret, quote, self.partial)

    def test_even_valid_signatures_cannot_substitute_another_purchase_or_net_amount(self):
        for change in (dict(transactionId=str(uuid4())), dict(transactionId="order-b"),
                       dict(merchantPaymentReference="order-a"), dict(status="PENDING"),
                       dict(currency="USD"), dict(paidAmount=359, receivedAmount=353),
                       dict(receivedAmount=360), dict(fees=7, receivedAmount=353),
                       dict(paidAmount=360.0), dict(fees=False), dict(receivedAmount=None)):
            quote, raw, signature, key = self.signed_payment(**change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                check_example_notice(raw, signature, key, quote, self.partial)

    def test_reject_wrong_signed_event_or_ambiguous_json(self):
        key = secrets.token_bytes(32)
        for body in (b'{"eventType":"payout.success","eventId":"1","data":{"payout":{}}}',
                     b'{"eventType":"payment.refunded","eventId":"2","data":{"payment":{"id":1}}}',
                     b'{"eventType":"payment.success","eventId":"3","data":{"payment":{"id":1},"payout":{}}}',
                     b'{"eventType":"payment.success","eventId":"4","eventId":"5","data":{"payment":{"id":1}}}'):
            signature = "v1:" + hmac.digest(key, body, "sha256").hex()
            with self.assertRaises(ValueError):
                check_example_notice(body, signature, key, self.pack, self.partial)

    def test_one_time_and_partially_refunded_pack(self):
        self.assertEqual(self.batch(), 2)

    def test_retries_cannot_increase_confirmed_count(self):
        n = Notice("two", self.pack)
        self.assertEqual(self.batch([n, n, replace(n, event="another")]), 2)
        with self.assertRaisesRegex(ValueError, "conflicting event"):
            self.batch([replace(n, event="one")])

    def test_require_matching_notice_and_independent_status(self):
        n = Notice("two", self.pack)
        for notices in ([], [replace(n, authenticated=False)], [replace(n, direction="payout")],
                        [replace(n, status="PENDING")], [replace(n, status="FAILED"), n]):
            with self.subTest(notices=notices), self.assertRaises(ValueError):
                self.batch(notices)
        for status in ("CREATED", "REDIRECTED", "PENDING", "FAILED", "CANCELLED", "UNKNOWN"):
            with self.subTest(status=status), self.assertRaises(ValueError):
                self.batch(status=(self.pack, status))

    def test_wrong_order_or_terms(self):
        for delta in (dict(total=359), dict(currency="USD"), dict(transaction="tx-a"),
                      dict(purchase="order-a"), dict(units=8)):
            other = replace(self.pack, **delta)
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                self.batch([Notice("two", other)])
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                self.batch(status=(other, "SUCCESS"))

    def test_transaction_or_order_reuse(self):
        for delta in (dict(transaction="tx-a"), dict(purchase="order-a")):
            with self.subTest(delta=delta), self.assertRaisesRegex(ValueError, "duplicate"):
                reconcile([self.single, replace(self.pack, **delta)], [], {}, {})

    def test_unmatched_statement_or_missing_status(self):
        with self.assertRaisesRegex(ValueError, "unmatched"):
            reconcile([self.single], [], {}, {"tx-a": self.delivered})
        with self.assertRaisesRegex(ValueError, "unmatched"):
            reconcile([self.single], [], {"tx-a": (self.single, "SUCCESS")},
                      {"tx-a": self.delivered, "tx-b": self.partial})

    def test_disputes_and_accounting_differences_stop_reconciliation(self):
        for delta in (dict(disputed=True), dict(received=361), dict(provider_refunds=91),
                      dict(ledger_refunds=0), dict(provider_fees=-1, bank_net=271),
                      dict(bank_net=265), dict(instructor_pending=71), dict(outstanding_value=0),
                      dict(allocated_units=8), dict(allocated_units=4.0)):
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                self.batch(statement=replace(self.partial, **delta))


if __name__ == "__main__":
    unittest.main()
