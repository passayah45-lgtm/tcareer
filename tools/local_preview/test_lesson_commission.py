from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from unittest import TestCase, main

from lesson_commission import Evidence, Purchase, ReviewLedger, tier


class CommercialTerms(TestCase):
    def setUp(self):
        self.shop, self.verify = object(), object()
        self.valid = {"a", "b"}
        self.book = ReviewLedger(self.shop, self.verify, self.valid.__contains__)
        self.order = Purchase("p", "a", "learner", "en", "regular", "v1", "GNF", 100000, 60, ("l",))
        self.event = Evidence("e", "l", "p", "a", "learner", "completed", True)

    def test_inclusive_minute_boundaries(self):
        for minutes, old, new in ((1200, 25, 22), (3000, 22, 20), (12000, 20, 18), (24000, 18, 15)):
            self.assertEqual(tier(minutes-1), (old, 2))
            self.assertEqual(tier(minutes), (old, 1))
            self.assertEqual(tier(minutes+1)[0], new)
        self.assertIsNone(tier(24001)[1])
        for n in (-1, 0.1, True):
            with self.assertRaises(ValueError):
                tier(n)

    def test_pack_crossing_and_separate_instructors(self):
        pack = replace(self.order, lessons=tuple(str(i) for i in range(24)))
        sale = self.book.freeze(self.shop, pack)
        for i in range(20):
            self.book.observe(self.verify, replace(self.event, event=str(i), lesson=str(i)))
        self.assertEqual(self.book.progress("a"), (1200, 25, 1))
        self.book.observe(self.verify, replace(self.event, lesson="20"))
        future = replace(self.order, order="p2", language="fr", revision="v2", total_minor=80000)
        self.assertEqual(self.book.freeze(self.shop, future).platform_percent, 22)
        self.assertEqual(self.book.freeze(self.shop, pack), sale)
        self.assertEqual(sale.shares(), (25000, 75000))
        self.assertEqual(self.book.progress("b"), (0, 25, 1201))
        for edit in (dict(total_minor=1), dict(currency="USD"), dict(order="new")):
            with self.assertRaises(ValueError):
                self.book.freeze(self.shop, replace(pack, **edit))

    def test_paid_trial_pending_and_foreign_language(self):
        trial = replace(self.order, language="fr", category="paid_trial", scheduled_minutes=30)
        self.assertEqual(self.book.freeze(self.shop, trial).shares(), (90000, 10000))
        self.book.observe(self.verify, replace(self.event, commercially_confirmed=False))
        self.assertEqual(self.book.progress("a")[0], 0)
        self.book.observe(self.verify, replace(self.event, event="confirm", extension_minutes=32))
        self.assertEqual(self.book.progress("a")[0], 30)
        self.valid.remove("a")
        with self.assertRaises(PermissionError):
            self.book.progress("a")
        self.valid.add("a")
        self.assertEqual(self.book.progress("a")[0], 30)

    def test_free_trial(self):
        trial = replace(self.order, category="free_trial", total_minor=0)
        self.assertEqual(self.book.freeze(self.shop, trial).shares(), (0, 0))
        self.assertEqual(self.book.observe(self.verify, self.event).minutes, 0)

    def test_exclusions_and_holds(self):
        for status in ("no_show", "cancelled", "partial", "disputed", "refunded", "synthetic"):
            book = ReviewLedger(self.shop, self.verify, self.valid.__contains__)
            book.freeze(self.shop, self.order)
            event = (replace(self.event, synthetic=True) if status == "synthetic"
                     else replace(self.event, outcome=status))
            self.assertEqual(book.observe(self.verify, event).minutes, 0)
            self.assertEqual(book.progress("a")[1] is None, status in {"partial", "disputed", "refunded"})

    def test_late_refund_preserves_audit_and_holds_new_terms(self):
        original = self.book.freeze(self.shop, self.order)
        self.book.observe(self.verify, self.event)
        before = self.book.history
        self.book.observe(self.verify, replace(self.event, event="refund", outcome="refunded"))
        self.assertEqual(self.book.history[:-1], before)
        self.assertEqual(self.book.progress("a"), (60, None, None))
        self.assertEqual(self.book.freeze(self.shop, self.order), original)
        with self.assertRaises(ValueError):
            self.book.freeze(self.shop, replace(self.order, order="new", lessons=("new",)))

    def test_concurrent_retries_and_conflicting_evidence(self):
        self.book.freeze(self.shop, self.order)
        with ThreadPoolExecutor(6) as pool:
            list(pool.map(lambda i: self.book.observe(self.verify, replace(self.event, event=str(i % 8))),
                          range(64)))
        self.assertEqual(self.book.progress("a")[0], 60)
        self.assertEqual([row.sequence for row in self.book.history], list(range(1, 10)))
        with self.assertRaises(ValueError):
            self.book.observe(self.verify, replace(self.event, event="0", outcome="cancelled"))

    def test_authority_and_ownership(self):
        with self.assertRaises(PermissionError):
            self.book.freeze(self.verify, self.order)
        self.book.freeze(self.shop, self.order)
        with self.assertRaises(PermissionError):
            self.book.observe(self.shop, self.event)
        for key in ("order", "lesson", "learner", "instructor"):
            with self.assertRaises(PermissionError):
                self.book.observe(self.verify, replace(self.event, **{key: "b"}))
        self.assertEqual(len(self.book.history), 1)


if __name__ == "__main__":
    main()
