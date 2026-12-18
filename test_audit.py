"""Accounting and control checks for the research audit."""
from datetime import date
import unittest

import audit
import cta


class AuditTests(unittest.TestCase):
    def test_tied_ranks(self):
        self.assertEqual(audit.ranks([4, 1, 1, 3]), [4, 1.5, 1.5, 3])

    def test_same_post_loss_exposure_and_adjusted_profits(self):
        # Three entries after losses, split between two losing runs.
        rows = [dict(pnl=pnl, days=days, notional=n, direction=(-1)**i,
                     multiplier=n/.25, entry_day=i)
                for i, (pnl, days, n) in enumerate([
                    (-.01, 1, .25), (-.02, 2, .4), (.05, 2, .5),
                    (-.01, 1, .25), (.03, 4, .3)])]
        result = audit.loss_diagnostic(rows, 2)
        self.assertEqual(result["after_loss"], 3)
        self.assertEqual(result["loss_runs"], 2)
        self.assertEqual(result["recovered_last_loss"], 2)
        self.assertEqual(result["after_loss_short_days"], 2)
        self.assertAlmostEqual(result["post_loss_control_btc"], .375)
        self.assertAlmostEqual(result["control_return_pct"], 100 * (-.02 + .375 * .15))
        self.assertAlmostEqual(result["return_pct"], 4)
        self.assertAlmostEqual(result["advantage_points"], .375)
        self.assertAlmostEqual(result["advantage_without_best_points"], -.875)
        with self.assertRaises(ValueError):
            audit.loss_diagnostic(rows[:1], 2)

    def test_reconciles_and_excludes_forced_exit(self):
        bars = [b for b in cta.load_bars() if b.day <= date(2026, 12, 17)]
        line = cta.signal_line(bars)
        periods, losses, annual, streaks = audit.periods(bars, line)
        for name, _, _ in cta.SIGNAL_CASES:
            result = next(r for r in periods if r["sample"] == "perp" and r["model"] == name)
            total = sum(r["contribution_points"] for r in annual if r["model"] == name)
            self.assertAlmostEqual(total, result["return_pct"])
            run = [r for r in streaks if r["sample"] == "perp" and r["model"] == name]
            self.assertAlmostEqual(sum(r["pnl"] for r in run), result["worst_run_btc"])
            self.assertTrue(all(r["pnl"] < 0 for r in run))
            rows = {r["exits"]: r for r in losses if r["sample"] == "perp" and r["model"] == name}
            self.assertEqual(rows["signal_only"]["trades"], rows["all"]["trades"] - 1)
            if name in ("fixed", "double2"):
                self.assertAlmostEqual(rows["all"]["advantage_points"], 0)
            if name == "loss2" and bars[-1].day == date(2026, 12, 17):
                self.assertAlmostEqual(rows["all"]["control_return_pct"], 29.09139244)
                self.assertAlmostEqual(rows["all"]["rank_correlation"], -.0343137255)

    def test_options_filter_recalculates_next_size(self):
        bars = cta.load_bars()
        tests = audit.option_prints(cta.signal_line(bars))
        rows = {t["subset"]: t for t in tests if t["mapping"] == "inverse"
                and t["sizing"] == "double" and t["cap"] == 4}
        if rows["all"]["n"] == 104:
            self.assertEqual(rows["eight_printed"]["n"], 79)
            self.assertEqual(rows["eight_printed"]["total_units"], 157)
            self.assertAlmostEqual(rows["eight_printed"]["total_pnl"], -3714.126507, 5)
