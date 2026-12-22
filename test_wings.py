"""Calendar, price coverage and settlement checks for the capped call pair."""
import csv
from datetime import date
import unittest

import monthly
import wings
from research import OUT


class WingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        lines = monthly.signal_series()
        cls.early = list(wings.quotes(lines))
        cls.middle = list(wings.candles(lines))
        cls.recent = list(wings.spreads(monthly.roll_data(), lines, "marks"))
        cls.model = list(wings.spreads(monthly.dvol_data(), lines, "dvol"))
        cls.full = list(wings.path(cls.early + cls.middle + cls.recent))

    def test_existing_samples(self):
        for rows, name in [(self.early[:-1], "monthly_quotes.csv"),
                           (self.recent, "monthly_spreads.csv")]:
            with (OUT/name).open() as stream:
                prior = {r["expiry"]: float(r["pnl"]) for r in csv.DictReader(stream)
                         if r.get("sample", "quotes_spreads") == "quotes_spreads"
                         and r["structure"] == "call_pair" and r["slip_bp"] == "3"}
            self.assertEqual(len(prior), len(rows))
            for r in rows:
                self.assertAlmostEqual(r["pnl"], prior[str(r["expiry"])], places=7)
        self.assertAlmostEqual(self.early[-1]["pnl"], -271.43, places=2)

    def test_sources_and_coverage(self):
        for rows, n, ok in [(self.early, 38, 27), (self.middle, 28, 20), (self.recent, 24, 21)]:
            self.assertEqual(len(rows), n)
            self.assertEqual(sum(r["check_ok"] for r in rows), ok)
        self.assertAlmostEqual(sum(r["pnl"] for r in self.middle), -2965.76, places=2)
        self.assertEqual(self.early[-1]["expiry"], self.middle[0]["entry"])
        self.assertEqual(self.middle[-1]["expiry"], self.recent[0]["entry"])

    def test_continuous_balance(self):
        self.assertEqual(len(self.full), 90)
        low = min(self.full, key=lambda r: r["equity"])
        self.assertEqual(low["expiry"], date(2024, 8, 30))
        self.assertAlmostEqual(low["drawdown_pct"], -43.2406, places=4)
        self.assertAlmostEqual(self.full[-1]["equity"], 14190.29, places=2)
        self.assertEqual(self.full[-1]["days_below_peak"], 2736)
        self.assertEqual(sum(r["pnl"] > 0 for r in self.full), 29)
        self.assertAlmostEqual(monthly.period_stats(self.full)["calmar"], -.10356, places=5)

    def test_unmatched_and_overlapping_months(self):
        for rows in (self.early[:2]+self.early[3:], self.middle+self.recent[:1]+self.recent,
                     [self.early[0], dict(self.early[1], entry=self.early[0]["entry"])]):
            with self.assertRaises(ValueError):
                list(wings.path(rows))

    def test_comparable_model_window(self):
        self.assertEqual(len(self.model), 68)
        self.assertAlmostEqual(sum(r["pnl"] for r in self.model), -1902.39, places=2)
        self.assertAlmostEqual(sum(r["pnl"] for r in self.model[-24:]), 2337.63, places=2)
        for actual, proxy in zip(self.recent, self.model[-24:], strict=True):
            for key in ("entry", "expiry", "signal"):
                self.assertEqual(actual[key], proxy[key])


if __name__ == "__main__":
    unittest.main()
