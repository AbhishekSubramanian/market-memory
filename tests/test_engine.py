import unittest
from decimal import Decimal
from datetime import date
from unittest.mock import patch

from market_memory.edgar import DEMO, decode, verify_demo
from market_memory.engine import audit, collect, number


def fact(value, filed="2022-02-01", accession=1, **changes):
    return {"start": "2021-01-01", "end": "2021-12-31", "val": value,
            "accn": f"0000000001-22-{accession:06}", "form": "10-K",
            "filed": filed, **changes}


def document(*rows, **changes):
    return {"entityName": "Test", "cik": 1, "taxonomy": "us-gaap",
            "tag": "NetIncomeLoss", "units": {"USD": list(rows)}, **changes}


def run(*rows, cutoff="2022-03-01", op="gte", threshold="5"):
    series, = collect([document(*rows)]).values()
    return audit(series, cutoff, op, threshold)


class ChronologyTests(unittest.TestCase):
    earlier = fact(4)
    later = fact(6, "2022-04-30", 2, form="10-K/A")

    def test_amendment_would_leak(self):
        result = run(self.later, self.earlier)
        self.assertEqual(result["status"], "flipped")
        self.assertFalse(result["before"]["passed"])
        self.assertTrue(result["latest"]["passed"])
        self.assertEqual(result["latest"]["eligible"], "2022-05-01")
        self.assertEqual(result["latest"]["sources"][0]["form"], "10-K/A")

    def test_no_fact_by_cutoff_does_not_fail_the_rule(self):
        result = run(self.earlier, cutoff="2022-01-15")
        self.assertEqual(result["status"], "missing")
        self.assertIsNone(result["before"])

    def test_first_filing_on_cutoff_is_missing(self):
        self.assertIsNone(run(self.earlier, cutoff="2022-02-01")["before"])

    def test_amendment_on_cutoff_excluded(self):
        result = run(self.earlier, self.later, cutoff="2022-04-30")
        self.assertEqual(result["before"]["value"], "4")
        self.assertFalse(result["latest"]["included"])

    def test_first_day_after_amendment(self):
        result = run(self.earlier, self.later, cutoff="2022-05-01")
        self.assertEqual(result["before"]["value"], "6")
        self.assertEqual(result["status"], "no_later")

    def test_latest_eligible_of_many(self):
        result = run(self.earlier, self.later, fact(7, "2022-02-28", 3))
        self.assertEqual(result["before"]["value"], "7")
        self.assertEqual(result["status"], "changed")

    def test_same_endpoints_can_hide_two_switches(self):
        result = run(self.earlier, self.later, fact(4, "2022-05-01", 3))
        self.assertEqual(result["status"], "same")
        self.assertEqual([e["flip"] for e in result["timeline"]], [None, True, True])

    def test_empty_context(self):
        result = audit([], "2022-01-01", "gt", "0")
        self.assertEqual(result["status"], "empty")
        self.assertIsNone(result["latest"])

    def test_duplicate_and_corroborating_accessions(self):
        result = run(self.earlier, self.earlier, fact(4, accession=2))
        self.assertEqual(result["before"]["value"], "4")
        self.assertEqual(len(result["before"]["sources"]), 2)

    def test_conflicts_within_one_accession_or_day(self):
        for accession in (1, 3):
            result = run(self.earlier, fact(3, accession=accession), self.later)
            self.assertEqual(result["status"], "ambiguous")
            self.assertIsNone(result["before"]["passed"])
            self.assertIsNone(result["latest"]["flip"])
            self.assertEqual(len(result["before"]["sources"]), 2)

    def test_conflicting_latest_cannot_choose_outcome(self):
        result = run(self.earlier, self.later, fact(8, "2022-04-30", 3))
        self.assertEqual(result["status"], "ambiguous")
        self.assertIsNone(result["latest"]["value"])

    def test_future_conflict_does_not_taint_before(self):
        result = run(self.earlier, self.later, fact(3, "2022-04-30", 3))
        self.assertEqual(result["before"], run(self.earlier)["before"])

    def test_exact_decimal_boundary_and_sign(self):
        for op, expected in [("gte", True), ("gt", False), ("lt", False), ("lte", True)]:
            self.assertEqual(run(fact(-1), threshold="-1.00", op=op)["before"]["passed"], expected)
        self.assertFalse(run(fact(0), threshold=".00000000001")["before"]["passed"])
        self.assertTrue(run(fact(9007199254740993), threshold="9007199254740992", op="gt")["before"]["passed"])

    def test_invalid_input_rejected(self):
        for bad in ("Infinity", "NaN", "1e999999", "1,234", "", True, None):
            with self.assertRaises(ValueError):
                number(bad)
        for params in ({"op": "buy"}, {"cutoff": "2022-02-29"}, {"cutoff": "20220301"}):
            with self.assertRaises(ValueError):
                run(self.earlier, **params)


class IdentityTests(unittest.TestCase):
    def test_all_context_dimensions_matter(self):
        base = fact(5)
        instant = base.copy()
        del instant["start"]
        docs = [document(base, instant, fact(1, start="2021-10-01"), fact(2, end="2021-06-30")),
                document(base, cik=2), document(base, tag="AnotherTag"),
                document(base, taxonomy="ifrs-full"), document(units={"CAD": [base]})]
        groups = collect(docs)
        self.assertEqual(len(groups), 8)
        self.assertTrue(all(len(rows) == 1 for rows in groups.values()))

    def test_periodic_forms_only(self):
        rows = [fact(i, accession=i, form=f) for i, f in enumerate(["8-K", "10-Q", "10-Q/A"])]
        series, = collect([document(*rows)]).values()
        self.assertEqual([s.form for s in series], ["10-Q", "10-Q/A"])

    def test_inconsistent_accession_metadata(self):
        with self.assertRaises(ValueError):
            collect([document(fact(3), fact(5, "2022-11-01"))])

    def test_invalid_dates_and_links_cannot_be_loaded(self):
        for bad in [fact(1, end="2029-01-01"), fact(3, start="2022-01-01"), fact(4, accn="../")]:
            with self.assertRaises(ValueError):
                collect([document(bad)])


class FilingEvidence(unittest.TestCase):
    def setUp(self):
        self.docs = decode(DEMO.read_bytes())
        self.groups = collect(self.docs)

    def test_apple_annual_and_quarterly_facts(self):
        expected = {
            ("EarningsPerShareDiluted", "USD/shares", 364): ["11.89", "2.97", "2.97"],
            ("EarningsPerShareDiluted", "USD/shares", 91): ["3.03", "0.76"],
            ("NetIncomeLoss", "USD", 364): ["55256000000"] * 3,
            ("NetIncomeLoss", "USD", 91): ["13686000000"] * 2,
        }
        self.assertEqual(len(self.groups), 4)
        for key, rows in self.groups.items():
            self.assertEqual((key.cik, key.taxonomy, key.end), (320193, "us-gaap", date(2019, 9, 28)))
            self.assertEqual([row.value for row in rows], list(map(Decimal, expected.pop((key.tag, key.unit, key.days)))))
            self.assertEqual([row.accn for row in rows], ["0000320193-19-000119",
                "0000320193-20-000096", "0000320193-21-000105"][:len(rows)])
            self.assertEqual([str(row.filed) for row in rows], ["2019-10-31","2020-10-30","2021-10-29"][:len(rows)])
            self.assertTrue(all(row.form == "10-K" for row in rows))
        self.assertFalse(expected)

    def test_offline_replay(self):
        for key, rows in self.groups.items():
            if key.days == 364:
                eps = key.unit == "USD/shares"
                result = audit(rows, "2020-01-01", "gte", "5" if eps else "50000000000")
                self.assertEqual(result["status"], "flipped" if eps else "same")
                self.assertEqual([e["eligible"] for e in result["timeline"] if e["flip"]],
                                 ["2020-10-31"] if eps else [])

    @patch("market_memory.edgar.sleep")
    @patch("market_memory.edgar.fetch")
    def test_verification_detects_source_drift(self, fetch, sleep):
        fetch.side_effect = self.docs
        verify_demo()
        sleep.assert_called_once_with(1)
        self.docs[0]["units"]["USD/shares"][0]["val"] = 0
        fetch.side_effect = self.docs
        with self.assertRaisesRegex(ValueError, "EDGAR differs"):
            verify_demo()
