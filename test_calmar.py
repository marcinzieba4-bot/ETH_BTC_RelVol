"""Checks for Calmar, rolling windows, concentration and the published rankings."""
import csv
from datetime import datetime, UTC
from types import SimpleNamespace
import unittest

import calmar
from h4 import STEP
from research import OUT


class CalmarTests(unittest.TestCase):
    def test_growth_uses_initial_balance_and_rolling_peak(self):
        result = calmar.performance([2., 2.5, 2., 2.42], 730.5)
        self.assertAlmostEqual(result["cagr_pct"], 10.)
        self.assertAlmostEqual(result["max_dd_pct"], -20.)
        self.assertAlmostEqual(result["calmar"], .5)
        self.assertAlmostEqual(calmar.performance([1., .8, .9], 365.25)["calmar"], -.5)
        self.assertIsNone(calmar.performance([1., 1.1], 365.25)["calmar"])

    def test_calendar_window_includes_leap_day_and_last_start(self):
        first = datetime(2023, 12, 1, tzinfo=UTC)
        bars = [SimpleNamespace(day=first+i*STEP) for i in range((1096+17)*6)]
        windows = list(calmar.fresh_windows(bars))
        self.assertEqual(len(windows), 2)
        for start, stop, segment in windows:
            self.assertEqual(start, segment[0].day)
            self.assertEqual(stop, segment[-1].day + STEP)
            self.assertEqual(len(segment), 1096*6)
        self.assertEqual(windows[-1][0].day, 18)
        self.assertEqual(windows[-1][2][-1], bars[-1])

    def test_base_reentry_is_part_of_same_trend(self):
        profits = [("signal", .08), ("base_reset", -.07), ("signal", .04),
                   ("signal", .02), ("base_reset", .03)]
        result = calmar.trend_results([dict(entry_reason=r, pnl=p) for r, p in profits])
        self.assertEqual(result["trends"], 3)
        self.assertAlmostEqual(result["top_two_trends_btc"], .09)
        self.assertAlmostEqual(result["net_ex_top_two_trends_btc"], .01)

    def test_rank_separates_costs_fills_and_ties(self):
        rows = [dict(cost_bp=cost, fill=fill, calmar=score, calmar_36m=score,
                     median_realized_days_90d=wait, mean_wait_capped_90d=wait)
                for cost, fill, score, wait in [(3, "touch", .1, 2), (3, "touch", .1, 3),
                                                (3, "touch", 0., None), (3, "open", .4, 1),
                                                (10, "touch", .2, 1)]]
        calmar.rank(rows)
        self.assertEqual([r.get("rank_calmar") for r in rows], [1, 1, 3, None, 1])
        self.assertEqual([r.get("rank_median_realized_days_90d") for r in rows], [1, 2, None, None, 1])

    def test_existing_signals_reconcile_with_recovery_study(self):
        def read(name):
            keys = ("timeframe", "cost_bp", "model", "mode", "fill")
            with (OUT/name).open() as stream:
                return {tuple(row[k] for k in keys): row for row in csv.DictReader(stream)}

        current, previous = read("calmar.csv"), read("recovery_summary.csv")
        self.assertEqual(len(current), 210)
        for key, row in previous.items():
            if row["fill"] == "no_reserve":
                continue
            for field in ("return_pct", "max_dd_pct", "restored_30d", "median_realized_days_90d"):
                self.assertEqual(current[key][field], row[field], (key, field))
