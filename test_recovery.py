"""Offline recovery-order tests, including re-entry cash and prior-study parity."""
from contextlib import redirect_stdout
from datetime import datetime, UTC
from io import StringIO
import unittest

import cta
import h4
import recovery
import recovery_data
from sizing import SIGNAL_CASES

START = datetime(2023, 6, 1, tzinfo=UTC)


def fixture(prices, signs):
    bars = [cta.Bar(START+i*h4.STEP, p, p, p, p, 0., 0.) for i, p in enumerate(prices)]
    prior = {b.day: b.day-h4.STEP for b in bars}
    line = dict(zip(prior.values(), signs, strict=True))
    return bars, {b.day: (b.perp_open, b.perp_open) for b in bars}, (line, prior)


class RecoveryOrders(unittest.TestCase):
    def test_limit_covers_both_legs_and_funding_within_one_tick(self):
        for qty in (-17.1, 17.1):
            for carry in (-.003, .003):
                price = recovery.recovery_price(qty, .033, carry, .024, .0003, 100000)

                def net(px):
                    return qty * (px-.033) + carry - .0003*abs(qty)*(.033+px)

                self.assertGreaterEqual(net(price), .024)
                self.assertLess(net(price - (.00001 if qty > 0 else -.00001)), .024)

    def test_wait_stays_flat_and_resets_at_next_flip(self):
        bars, ranges, signal = fixture([1, .95, .88, .91], [1, -1, -1, 1])
        ranges[bars[1].day] = (.95, .9)
        trades, path = recovery.simulate(bars, ranges, signal, 2, None, 3, "wait")
        first, recovery_trade, last = trades
        self.assertAlmostEqual(first["pnl"], -.25*.05 - .25*(1+.95)*.0003)
        self.assertAlmostEqual(recovery_trade["prior_loss"], -first["pnl"])
        self.assertEqual(recovery_trade["exit_at"], "intrabar")
        self.assertEqual(recovery_trade["exit_day"], bars[2].day)
        self.assertGreaterEqual(first["pnl"] + recovery_trade["pnl"], 0)
        self.assertEqual([r["notional"] for r in path[1:3]], [0, 0])
        self.assertEqual(last["entry_day"], bars[3].day)
        self.assertEqual(last["notional"], .25)
        self.assertEqual(last["prior_loss"], 0)

    def test_resume_reopens_at_base_and_covers_new_entry_fee_once(self):
        bars, ranges, signal = fixture([1, 1.05, 1.08], [-1, 1, 1])
        ranges[bars[1].day] = (1.1, 1.05)
        trades, path = recovery.simulate(bars, ranges, signal, 4, .05, 3, "resume")
        loss, recovered, base = trades
        self.assertEqual(recovered["exit_reason"], "target")
        self.assertEqual(base["entry_reason"], "base_reset")
        self.assertEqual(base["notional"], .25)
        self.assertEqual(base["prior_loss"], 0)
        self.assertEqual(recovered["exit_price"], base["price"])
        self.assertAlmostEqual(recovered["next_entry_fee"], .25*.0003)
        self.assertGreaterEqual(recovered["balance"] - recovered["next_entry_fee"], 1.)
        self.assertAlmostEqual(base["fees"], .0003 * abs(base["qty"]) * (base["price"]+1.08))
        self.assertAlmostEqual(path[-1]["equity"], 1 + sum(t["pnl"] for t in trades))

    def test_only_latest_loss_after_failed_recovery(self):
        args = fixture([1, .95, 1.01, 1.02], [1, -1, 1, 1])
        trades, _ = recovery.simulate(*args, 4, None, 3, "wait")
        self.assertEqual([t["multiplier"] for t in trades], [1, 2, 4])
        self.assertAlmostEqual(trades[2]["prior_loss"], -trades[1]["pnl"])
        self.assertEqual(trades[-1]["exit_reason"], "cutoff")
        self.assertEqual(trades[-1]["next_entry_fee"], 0)

    def test_exact_touch_and_delayed_gap(self):
        bars, ranges, signal = fixture([1, .95, .9], [1, -1, -1])
        previous_loss = .25*.05 + .25*(1+.95)*.0003
        target = recovery.recovery_price(-.5/.95, .95, 0, previous_loss, .0003, 100000)
        ranges[bars[1].day] = (.95, target)
        for fill, price, when in (("touch", target, "intrabar"), ("through", .9, "open"),
                                  ("open", .9, "open")):
            trades, _ = recovery.simulate(bars, ranges, signal, 2, None, 3, "wait", fill)
            self.assertEqual(trades[1]["exit_at"], when)
            self.assertEqual(trades[1]["exit_price"], price)

    def test_funding_moves_target_and_reversal_cancels_order(self):
        bars, ranges, signal = fixture([1, 1.05, 1.05, 1.04], [-1, 1, 1, -1])
        bars[2] = cta.Bar(bars[2].day, 1.05, 1.05, 1.05, 1.05, .01, 0.)
        ranges[bars[2].day] = (1.08, 1.05)  # Would clear the pre-funding target.
        ranges[bars[3].day] = (1.2, 1.04)   # Old order canceled on reversal.
        trades, _ = recovery.simulate(bars, ranges, signal, 2, None, 3, "wait")
        self.assertEqual(trades[1]["exit_reason"], "signal")
        self.assertAlmostEqual(trades[1]["carry"], -trades[1]["qty"]*.01)
        self.assertEqual(trades[2]["direction"], -1)

    def test_immediate_fee_changes_recovery_but_is_not_charged_twice(self):
        rows = [dict(pnl=v, exit_at="intrabar", next_entry_fee=.000075, exit_day=START+i*h4.DAY)
                for i, v in enumerate([-.02, .02001, .001])]
        _, losses = h4.loss_recovery(rows, START+40*h4.DAY, after_reentry=True)
        self.assertEqual(losses[0]["days_to_restore"], 2)
        _, losses = h4.loss_recovery(rows, START+40*h4.DAY)
        self.assertEqual(losses[0]["days_to_restore"], 1)

    def test_range_validation(self):
        ref = {START: (.03, .04)}
        row = dict(time=START.isoformat(), low=.031, high=.05)
        with self.assertRaises(ValueError):
            recovery_data._validate([row], ref)
        with self.assertRaises(ValueError):
            recovery_data._validate([], ref)


class HistoricalRecovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with redirect_stdout(StringIO()):
            bars = h4.load()
        cls.ranges = recovery_data.load()
        cls.lines = h4.signals(bars, cta.load_bars())
        cls.bars = [b for b in bars if b.day >= START]

    def test_hold_matches_prior_study_at_every_close(self):
        for frame in ("H4", "D1"):
            for name, cap, move in SIGNAL_CASES:
                args = self.lines[frame], cap, move, 3
                trades, path = recovery.simulate(self.bars, self.ranges, *args, "hold")
                expected, reference = h4.replay(self.bars, *args)
                self.assertEqual(len(expected), len(trades))
                for row, original in zip(path, reference, strict=True):
                    self.assertAlmostEqual(row["equity"], original["equity"], 11)

    def test_real_paths_hit_targets_and_reset(self):
        for frame in ("H4", "D1"):
            for mode in ("wait", "resume"):
                trades, path = recovery.simulate(self.bars, self.ranges, self.lines[frame],
                                                 2, None, 3, mode)
                for i, t in enumerate(trades):
                    if t["exit_reason"] != "target":
                        continue
                    self.assertAlmostEqual(t["prior_loss"], -trades[i-1]["pnl"])
                    self.assertGreaterEqual(t["pnl"] - t["next_entry_fee"], t["prior_loss"])
                    if i+1 < len(trades):
                        self.assertEqual(trades[i+1]["notional"], .25)
                stats, _ = recovery.analyze(trades, path)
                if self.bars[-1].day.date().isoformat() == "2026-12-17":
                    expected = {("H4","wait"): (7.97980, 63), ("H4","resume"): (-2.5067, 87),
                                ("D1","wait"): (6.78395, 10), ("D1","resume"): (19.0239, 14)}
                    net, hits = expected[frame, mode]
                    self.assertAlmostEqual(stats["return_pct"], net, 4)
                    self.assertEqual(stats["target_hits"], hits)
