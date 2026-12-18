"""Accounting and timing checks for the ETHBTC prior-high exit."""
import csv
from dataclasses import replace
import unittest

import cta
import equity_high
import h4
import recovery
from research import OUT
from test_recovery import START, fixture


def simulate(prices, signs, *, extremes=None, cost=3, scale=None, funding=None, cap=4):
    bars, ranges, signal = fixture(prices, signs)
    for i, high_low in (extremes or {}).items():
        ranges[bars[i].day] = high_low
    for i, rate in (funding or {}).items():
        bars[i] = replace(bars[i], funding_open=rate)
    return recovery.simulate(bars, ranges, signal, cap, None, cost, "resume",
                             exit_rule="high", scale_extra=scale)


class HighTests(unittest.TestCase):
    def test_partial_win_keeps_size_and_goal_across_directions(self):
        # The account peaked at 1.05 before the first .05 loss. A .025
        # short profit leaves a .075 deficit even though the last trade won.
        trades, _ = simulate([1., 1.2, .8, .76, .76], [1, 1, -1, 1, 1], cost=0,
                             extremes={3: (.90, .76)})
        self.assertEqual([t["multiplier"] for t in trades], [1., 2., 2., 1.])
        self.assertAlmostEqual(trades[1]["pnl"], .025)
        self.assertAlmostEqual(trades[2]["recovery_high"], 1.05)
        self.assertEqual(trades[2]["high_at"], START+2*h4.STEP)
        self.assertEqual(trades[2]["exit_reason"], "target")
        self.assertGreaterEqual(trades[2]["balance"], 1.05-1e-12)
        self.assertIsNone(trades[3]["recovery_high"])
        self.assertEqual(trades[3]["entry_reason"], "base_reset")
        episode, = equity_high.cycles(trades)
        self.assertAlmostEqual(episode["days_from_high"], 2/6)

    def test_multiple_losses_do_not_reset_when_latest_loss_recovers(self):
        # Losses .025 and .05 require .075 BTC to be restored.
        trades, _ = simulate([1., .9, .99, 1.05], [1, -1, 1, 1], cost=0,
                             extremes={2: (1.05, .99)})
        self.assertEqual([t["multiplier"] for t in trades], [1., 2., 4.])
        self.assertEqual(trades[-1]["exit_reason"], "cutoff")
        self.assertGreater(trades[-1]["pnl"], -trades[-2]["pnl"])
        self.assertLess(trades[-1]["balance"], 1.)
        self.assertIsNone(next(equity_high.cycles(trades))["reset_at"])

    def test_rounded_target_covers_both_fills_funding_and_reentry(self):
        for side in (-1, 1):
            entry = 1 - .04*side
            orders, _ = simulate([1, entry, entry, entry], [side, -side, -side, -side],
                                 extremes={2: (1.2, .8)}, funding={2: -.001*side})
            t = orders[1]
            self.assertEqual(t["exit_reason"], "target")
            self.assertLess(t["carry"], 0.)
            self.assertAlmostEqual(t["next_entry_fee"], cta.BASE*.0003)
            self.assertGreaterEqual(t["balance"]-t["next_entry_fee"], t["recovery_high"]-1e-12)
            price = t["exit_price"] - t["direction"]*.00001
            net = (t["entry_balance"] + t["qty"]*(price-t["price"]) + t["carry"]
                   - .0003*abs(t["qty"])*(price+t["price"]) - t["next_entry_fee"])
            self.assertLess(net, t["recovery_high"])

    def test_reversal_gap_restores_high_at_open_and_resets_size(self):
        orders, _ = simulate([1., .9, .8], [1, -1, 1])
        self.assertEqual(orders[1]["exit_reason"], "signal")
        self.assertGreater(orders[1]["balance"] - orders[1]["next_entry_fee"], 1.)
        self.assertEqual(orders[2]["multiplier"], 1.)
        self.assertIsNone(orders[2]["recovery_high"])
        self.assertEqual(next(equity_high.cycles(orders))["end_reason"], "signal")

    def test_raw_rung_is_separate_from_volatility_scaling(self):
        orders, _ = simulate([1., .9, .99, 1.], [1, -1, 1, 1], scale=lambda stamp, dd: .5)
        self.assertEqual([t["raw_multiplier"] for t in orders], [1., 2., 4.])
        self.assertEqual([t["multiplier"] for t in orders], [1., 1.5, 2.5])
        self.assertEqual(orders[1]["recovery_high"], orders[2]["recovery_high"])

    def test_published_last_loss_controls_match_previous_study(self):
        def read(name):
            with (OUT/name).open() as stream:
                yield from csv.DictReader(stream)

        def key(r):
            return r["horizon_months"], r["cost_bp"], r["model"], r["start"]

        previous = {key(r): r for r in read("adaptive_starts.csv")
                    if r["model"] in equity_high.MODELS and
                    (r["cost_bp"] == "3" or r["horizon_months"] == "36")}
        seen = set()
        for row in read("high_starts.csv"):
            if row["exit_rule"] != "loss":
                continue
            seen.add(key(row))
            for field in ("return_pct", "calmar", "max_dd_pct", "longest_drawdown_days",
                          "trough_days", "longest_open"):
                self.assertEqual(row[field], previous[key(row)][field], (field, key(row)))
        self.assertEqual(seen, set(previous))


if __name__ == "__main__":
    unittest.main()
