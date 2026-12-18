"""Offline checks for exposure timing, account recovery and baseline agreement."""
import csv
from math import log
from statistics import pstdev
from types import SimpleNamespace
import unittest

import adaptive
import h4
import recovery
from research import OUT
from test_recovery import START, fixture


def path(values):
    return [dict(day=START+i*h4.STEP, equity=v) for i, v in enumerate(values)]


class AdaptiveTests(unittest.TestCase):
    def test_volatility_uses_only_completed_returns(self):
        closes = [1., 1.1, 1.3, .9, .8, 2.]
        bars = [SimpleNamespace(day=START+i*h4.STEP, spot_close=px) for i, px in enumerate(closes)]
        returns = [log(y/x) for x, y in zip(closes, closes[1:])]
        result = adaptive.volatility(bars, 2, 4)
        self.assertEqual(len(result), 1)
        short, long = result[bars[-1].day]
        self.assertAlmostEqual(short, pstdev(returns[2:4]))
        self.assertAlmostEqual(long, pstdev(returns[:4]))
        bars[-1].spot_close = 100.
        self.assertEqual(adaptive.volatility(bars, 2, 4), result)

    def test_limits_and_separate_controls(self):
        self.assertEqual(adaptive.factor("adaptive", 2, 1, .10), .25)
        self.assertEqual(adaptive.factor("vol_only", 2, 1, .10), .5)
        self.assertEqual(adaptive.factor("dd_only", 2, 1, .10), .5)
        self.assertEqual(adaptive.factor("adaptive", 1, 2, .20), 0.)
        self.assertEqual(adaptive.factor("adaptive", 0, 0, 0.), 1.)
        self.assertEqual(adaptive.factor("adaptive", 1, 2, 0.), 1.)

    def test_prior_high_and_consecutive_losses_across_directions(self):
        bars, ranges, signal = fixture([1., 1.2, .8, .9, .91], [1, 1, -1, 1, 1])
        trades, _ = recovery.simulate(bars, ranges, signal, 4, None, 0, "resume",
                                      scale_extra=lambda stamp, dd: .5)
        self.assertEqual([t["raw_multiplier"] for t in trades], [1., 2., 4.])
        self.assertEqual([t["multiplier"] for t in trades], [1., 1.5, 2.5])
        self.assertAlmostEqual(trades[1]["entry_drawdown"], 1 - .95/1.05)
        self.assertAlmostEqual(trades[2]["entry_drawdown"], 1 - (.95 - .375*.1/.8)/1.05)

    def test_base_reset_after_scaled_recovery_includes_fee(self):
        bars, ranges, signal = fixture([1., .95, .88, .91], [1, -1, -1, 1])
        ranges[bars[1].day] = (.95, .85)
        trades, _ = recovery.simulate(bars, ranges, signal, 4, None, 3, "resume",
                                      scale_extra=lambda stamp, dd: .5)
        self.assertEqual(trades[1]["exit_reason"], "target")
        self.assertEqual(trades[2]["multiplier"], 1)
        self.assertGreaterEqual(trades[0]["pnl"] + trades[1]["pnl"], trades[1]["next_entry_fee"])
        self.assertAlmostEqual(trades[1]["next_entry_fee"], .25*.0003)

    def test_deepest_drawdown_can_finish_before_longest(self):
        p = path([.8, 1., 1.1, 1.05, 1.07, 1.08])
        result = adaptive.recovery_metrics(p, -20)
        self.assertAlmostEqual(result["deepest_days"], 2/6)
        self.assertAlmostEqual(result["trough_days"], 1/6)
        self.assertEqual(result["deepest_open"], 0)
        self.assertAlmostEqual(result["longest_drawdown_days"], 3/6)
        self.assertEqual(result["longest_open"], 1)
        self.assertIsNone(result["longest_recovered"])

    def test_follow_up_only_for_peaks_before_window_end(self):
        p = path([1.2, 1., 1.1, 1.2, 1.4, 1.1, 1., .9, 1.])
        result = adaptive.follow_up(p, START + 3*h4.STEP)
        self.assertEqual(result["recovered_after_stop"], START + 4*h4.STEP)
        self.assertEqual(result["longest_days"], .5)
        self.assertEqual(result["longest_open"], 0)
        self.assertEqual(adaptive.follow_up(p, START + 4*h4.STEP)["below_high_at_stop"], 0)

    def test_earlier_calmar_backtests_match(self):
        def read(name):
            with (OUT/name).open() as stream:
                for row in csv.DictReader(stream):
                    yield row

        def key(row):
            return row["model"], row["cost_bp"], row["start"][:10]

        previous = {key(r): r for r in read("calmar_starts.csv")
                    if r["timeframe"] == "H4_slow" and r["mode"] == "resume"
                    and r["model"] in ("double2", "double4")}
        matched = set()
        for row in read("adaptive_starts.csv"):
            if row["horizon_months"] == "36" and key(row) in previous:
                matched.add(key(row))
                for field in ("return_pct", "calmar", "max_dd_pct", "longest_drawdown_days"):
                    self.assertAlmostEqual(float(row[field]), float(previous[key(row)][field]), places=8)
        self.assertEqual(len(matched), 32)
        self.assertEqual(matched, set(previous))


if __name__ == "__main__":
    unittest.main()
