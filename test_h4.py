"""Offline checks for four-hour execution and recovery measurement."""
import unittest
from contextlib import redirect_stdout
from datetime import datetime, UTC
from io import StringIO

import cta
import h4
from h4 import DAY, STEP

START = datetime(2023, 6, 1, tzinfo=UTC)


def candle(i, op=1., funding=0.):
    return cta.Bar(START+i*STEP, op, op, op, op, funding, 0.)


class Execution(unittest.TestCase):
    def test_fill_costs_and_old_position_receives_funding(self):
        bars = [candle(0), candle(1), candle(2, 1.01, .001)]
        prior = {b.day: b.day-STEP for b in bars}
        signal = {START-STEP: -1, START: -1, START+STEP: 1}
        trades, path = h4.replay(bars, (signal, prior), 2, .05, 3)
        short, long = trades
        self.assertAlmostEqual(short["fees"], .25 * .0003 * (1+1.01))
        self.assertAlmostEqual(short["carry"], .00025)
        self.assertAlmostEqual(short["pnl"], -.0025 + .00025 - short["fees"])
        self.assertAlmostEqual(long["notional"], .25 - short["pnl"]/.05)
        self.assertAlmostEqual(long["fees"], 2 * long["notional"] * .0003)
        self.assertEqual(long["carry"], 0)
        self.assertAlmostEqual(path[-1]["equity"], 1 + short["pnl"] + long["pnl"])

    def test_unclosed_signal_candle_rejected(self):
        with self.assertRaises(ValueError):
            h4.replay([candle(0)], ({START: 1}, {START: START}), 1, None, 3)

    def test_gap_accrues_borrow_and_uses_previous_observation(self):
        bars = [candle(0), candle(3)]
        signal = ({START-STEP: -1, START: 1}, {START: START-STEP, START+3*STEP: START})
        trades, _ = h4.replay(bars, signal, 1, None, 3, market="spot")
        self.assertAlmostEqual(trades[0]["carry"], -.25*.05/365*.5)
        self.assertEqual(trades[1]["signal_day"], START)


class Recovery(unittest.TestCase):
    def test_overlapping_losses_and_unresolved_cutoff(self):
        exits = [(0, -.10), (1, -.02), (4, .03), (10, .10), (49, -.03), (50, .40)]
        trades = [dict(exit_day=START+i*DAY, pnl=p, exit_at="close" if i==50 else "open")
                  for i, p in exits]
        summary, events = h4.loss_recovery(trades, START+50*DAY)
        self.assertEqual([r["days_to_restore"] for r in events], [10, 3, None])
        self.assertEqual(summary["losses"], 3)
        self.assertEqual(summary["unresolved"], 1)
        self.assertEqual(summary["next_eligible"], 2)
        self.assertEqual(summary["restored_next_pct"], 50)
        self.assertEqual(summary["restored_7d_pct"], 50)
        self.assertEqual(summary["restored_30d_pct"], 100)
        self.assertIsNone(summary["restored_90d_pct"])

    def test_horizon_median_counts_unresolved(self):
        self.assertEqual(h4.horizon_median([None, 5, 15, 95, 10], 90), 15)
        self.assertIsNone(h4.horizon_median([None, 5, 100], 90))
        self.assertIsNone(h4.horizon_median([5, 100], 90))

    def test_marked_recovery_allows_exit_fee_and_never_resizes(self):
        path = [dict(day=START+i*STEP, equity=x, quantity=1.) for i,x in
                enumerate([1.0001, 1.0004, .90, 1.05])]
        closes = {p["day"]: 1. for p in path}
        losses = [dict(loss_at=START, before_btc=1., available_days=95, days_to_restore=None)]
        result = h4.marked_recovery(losses, path, closes, 3)
        self.assertAlmostEqual(result["median_marked_days_90d"], 2*STEP/DAY)
        self.assertIsNone(result["median_realized_days_90d"])

    def test_peak_duration_includes_unfinished_drawdown(self):
        balances = [.9, 1., 1.1, 1., .8, .9]
        path = [dict(day=START+i*STEP, equity=x) for i,x in enumerate(balances)]
        summary, events = h4.account_recovery(path)
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["recovered_at"], START+2*STEP)
        self.assertIsNone(events[-1]["recovered_at"])
        self.assertAlmostEqual(summary["open_drawdown_days"], .5)
        self.assertAlmostEqual(summary["longest_drawdown_days"], .5)
        self.assertAlmostEqual(summary["end_drawdown_pct"], 100*(.9/1.1-1))


class Historical(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with redirect_stdout(StringIO()):
            cls.bars = h4.load()
        cls.daily = cta.load_bars()
        cls.lines = h4.signals(cls.bars, cls.daily)

    def test_daily_results_match_at_midnight(self):
        for cap, move in ((1, None), (2, None), (4, .05)):
            t, p = h4.replay(self.bars, self.lines["D1"], cap, move, 7)
            daily = [r for r in self.daily if r.day <= self.bars[-1].day.date()]
            originals, marks = cta.simulate(daily, cta.signal_line(daily), "two_sided",
                                            cap, recovery_move=move)
            for x, y in zip(t, originals, strict=True):
                self.assertEqual(x["entry_day"].date(), y["entry_day"])
                self.assertAlmostEqual(x["pnl"], y["pnl"], 11)
            for x, y in zip(p[5::6], marks, strict=True):
                self.assertAlmostEqual(x["equity"], y["equity"], 11)

    def test_h4_3bp_recovery_and_net(self):
        if self.bars[-1].day != datetime(2026, 12, 17, 20, tzinfo=UTC):
            self.skipTest("Different history cutoff")
        for cap, move, net, restored in [(1, None, .015600958, 37), (2, None, .041381298, 41),
                                          (4, .05, .13531137, 43)]:
            trades, path = h4.replay(self.bars, self.lines["H4"], cap, move, 3)
            self.assertEqual((len(trades), len(path)), (189, 7776))
            self.assertAlmostEqual(path[-1]["equity"]-1, net)
            self.assertTrue(all(t["entry_day"]-t["signal_day"] == STEP for t in trades))
            recovery, _ = h4.loss_recovery(trades, path[-1]["day"]+STEP)
            self.assertEqual(recovery["eligible_30d"], 124)
            self.assertEqual(recovery["restored_30d"], restored)
