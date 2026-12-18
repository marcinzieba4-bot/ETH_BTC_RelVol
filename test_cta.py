"""Offline ETHBTC execution, cash accounting, and historical checks."""
import unittest
from dataclasses import replace
from datetime import date

from cta import (Bar, DAY, PERP_START, SPOT_START, load_bars, macd_line,
                 order_check, signal, signal_line, simulate, split_stats, stats, target)
from sizing import SIGNAL_CASES, next_multiplier


def fixture(prices, signals):
    start = PERP_START
    bars = [Bar(start + i * DAY, x, x, x, x, 0., 0.) for i, x in enumerate(prices)]
    return bars, {b.day - DAY: v for b, v in zip(bars, signals, strict=True)}


class TrendTests(unittest.TestCase):
    def test_line_and_lag(self):
        bars, _ = fixture([100, 99, 104, 104], [0]*4)
        line = macd_line(bars)
        self.assertAlmostEqual(line[bars[1].day], -2/13 + 2/27)
        self.assertEqual(target("short", 0), 0)
        self.assertEqual(target("two_sided", 0), 0)
        trades, _ = simulate(bars, line, start=bars[1].day)
        self.assertEqual(trades[0]["entry_day"], bars[2].day)
        self.assertEqual(trades[0]["exit_day"], bars[3].day)
        changed = bars[:2] + [replace(bars[2], spot_close=30), bars[3]]
        new, _ = simulate(changed, macd_line(changed), start=bars[1].day)
        self.assertEqual(new[0]["entry_day"], trades[0]["entry_day"])
        with self.assertRaises(ValueError):
            simulate(bars, line, lag=0)

    def test_funding_and_fees_at_flip(self):
        bars, line = fixture([1, 2], [-1, 1])
        bars[0] = replace(bars[0], funding_open=.9, funding_later=.01)
        bars[1] = replace(bars[1], funding_open=.02, funding_later=.03, perp_close=3)
        trades, daily = simulate(bars, line, "two_sided", cap=2, base=.1, cost_bp=10)
        short, long = trades
        self.assertAlmostEqual(short["carry"], .1 * (.01+.02))
        self.assertAlmostEqual(short["fees"], .0003)
        self.assertAlmostEqual(short["pnl"], -.0973)
        self.assertEqual(long["qty"], .1)
        self.assertAlmostEqual(long["carry"], -.003)
        self.assertAlmostEqual(long["fees"], .0005)
        self.assertAlmostEqual(daily[-1]["equity"], 1 + short["pnl"] + long["pnl"])

    def test_realized_losses_only_and_reset(self):
        bars, line = fixture([100,110,120,125,120,130,120,80,100,100],
                             [-1,0,-1,0,-1,0,-1,0,-1,0])
        for cap, expect in [(1,[1]*5), (2,[1,2,2,2,1]), (4,[1,2,4,4,1])]:
            trades, _ = simulate(bars, line, cap=cap)
            self.assertEqual([t["multiplier"] for t in trades], expect)
        trades, path = simulate(bars, {k:-1 for k in line}, cap=4)
        self.assertEqual(len(trades), 1)
        self.assertTrue(all(d["quantity"] == -.0025 for d in path))

    def test_doubling_on_reversal_and_zero(self):
        # A losing short, winning long, flat day, losing short, losing long.
        bars, line = fixture([100,110,120,125,130,120,110], [-1,1,0,-1,1,-1,1])
        for separate, expected in [(False, [1,2,1,2,4,1]), (True, [1,1,2,1,4,2])]:
            trades, _ = simulate(bars, line, "two_sided", cap=4, separate=separate)
            self.assertEqual([t["direction"] for t in trades], [-1,1,-1,1,-1,1])
            self.assertEqual([t["multiplier"] for t in trades], expected)

    def test_weekly_uses_friday_open(self):
        bars, line = fixture([100+i for i in range(10)], [-1]*10)
        trades, _ = simulate(bars, line, cap=2, weekly=True)
        self.assertEqual([t["entry_day"].weekday() for t in trades], [4,4])
        self.assertEqual([t["days"] for t in trades], [7,2])
        self.assertEqual(trades[1]["multiplier"], 2)

    def test_drawdown_includes_start(self):
        bars, line = fixture([1,1.4,1], [-1]*3)
        trades, path = simulate(bars, line, cost_bp=0)
        self.assertAlmostEqual(stats(trades,path)["max_dd_pct"], -10)
        flat, path = simulate(bars, {k:0 for k in line})
        self.assertEqual(stats(flat,path)["net_btc"], 0)


class SignalLineTests(unittest.TestCase):
    def test_smoothing_can_delay_flip_and_uses_previous_close(self):
        bars, _ = fixture([100, 99, 101.2, 103, 105], [0]*5)
        raw, line = macd_line(bars), signal_line(bars)
        d0, d1, d2, d3, d4 = [bar.day for bar in bars]
        self.assertEqual(line[d0], 0)
        self.assertAlmostEqual(line[d1], (-2/13 + 2/27) / 5)
        self.assertAlmostEqual(line[d2], .8 * line[d1] + .2 * raw[d2])
        self.assertGreater(raw[d2], 0)
        self.assertLess(line[d2], 0)
        self.assertIn("target short ETH/BTC", signal(bars[:3]))
        trades, _ = simulate(bars, line, "two_sided", start=d1)
        self.assertEqual([(t["direction"], t["entry_day"]) for t in trades],
                         [(-1, d2), (1, d4)])
        self.assertEqual(trades[1]["signal_day"], d3)

    def test_scaled_loss_crosses_sides_then_shrinks_then_resets(self):
        # The long loses 10%, the capped short loses 1%, then a long gains.
        bars, line = fixture([100, 90, 90.9, 91], [1, -1, 1, -1])
        trades, _ = simulate(bars, line, "two_sided", 2, recovery_move=.05, cost_bp=0)
        self.assertAlmostEqual(trades[1]["pnl"], -.005)
        for t, size in zip(trades, [.25, .50, .35, .25], strict=True):
            self.assertAlmostEqual(t["notional"], size)
        self.assertEqual(next_multiplier(2, 0, .25, 4, .05), 1)

    def test_actual_costs_determine_next_size_across_flat_days(self):
        bars, line = fixture([1, 1, 1, 1], [1, 1, 0, -1])
        bars[1] = replace(bars[1], funding_later=.002)
        bars[2] = replace(bars[2], funding_open=.003)
        trades, path = simulate(bars, line, "two_sided", 4, recovery_move=.05, cost_bp=10)
        self.assertEqual([r["quantity"] for r in path[:3]], [.25, .25, 0])
        self.assertAlmostEqual(trades[0]["pnl"], -.25 * (.002 + .003 + .002))
        self.assertAlmostEqual(trades[1]["qty"], -.285)

    def test_reject_invalid_settings(self):
        for move in (0, -1, float("nan")):
            with self.assertRaises(ValueError):
                next_multiplier(1, -.01, .25, 2, move)
        bars, line = fixture([1, 2], [1, -1])
        with self.assertRaises(ValueError):
            simulate(bars, line, "two_sided", 2, separate=True, recovery_move=.05)
        with self.assertRaises(ValueError):
            signal_line(bars, period=0)


class ResearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bars = [b for b in load_bars() if b.day <= date(2026,12,17)]
        cls.macd = macd_line(cls.bars)

    def test_signal_return_and_sequential_sizing(self):
        if self.bars[-1].day != date(2026, 12, 17):
            self.skipTest("Shortened cache")
        line = signal_line(self.bars)
        self.assertAlmostEqual(line[self.bars[-1].day], .000573646878, 12)
        fixed, _ = simulate(self.bars, line, "two_sided")
        expected = dict(fixed=12.716027, double2=35.418181, loss2=29.601516,
                        double4=70.933752, loss4=56.374938)
        for name, cap, move in SIGNAL_CASES:
            trades, path = simulate(self.bars, line, "two_sided", cap, recovery_move=move)
            totals = stats(trades, path)
            self.assertEqual(len(trades), 27)
            self.assertAlmostEqual(totals["return_pct"], expected[name], 5)
            self.assertAlmostEqual(totals["net_btc"], path[-1]["equity"]-1)
            if move:
                for prev, current in zip(trades, trades[1:]):
                    size = min(.25 * cap, .25 + max(0, -prev["pnl"]) / move)
                    self.assertAlmostEqual(current["notional"], size)
            control = stats(*simulate(self.bars, line, "two_sided", base=totals["avg_exposure"]))
            order = order_check(fixed, cap, trials=10, recovery_move=move)
            self.assertAlmostEqual(totals["net_btc"] - control["net_btc"], order["observed_gain_btc"])

    def test_baseline_and_exposure(self):
        if self.bars[-1].day != date(2026,12,17):
            self.skipTest("Shortened cache")
        self.assertAlmostEqual(self.macd[self.bars[-1].day], .00069927640944, 12)
        for rule, n, pct in [("short",20,9.863536),("two_sided",41,6.437002)]:
            fixed, path = simulate(self.bars, self.macd, rule)
            self.assertEqual(len(fixed), n)
            self.assertAlmostEqual(100*(path[-1]["equity"]-1), pct, 5)
            for cap in (2,4):
                trades, path = simulate(self.bars, self.macd, rule, cap)
                totals = stats(trades,path)
                size = totals["avg_exposure"] * len(path) / totals["active_days"]
                control = stats(*simulate(self.bars, self.macd, rule, base=size))
                self.assertAlmostEqual(totals["avg_exposure"], control["avg_exposure"])
                self.assertAlmostEqual(totals["net_btc"], totals["gross"] + totals["carry"] - totals["fees"])
                self.assertAlmostEqual(totals["net_btc"], path[-1]["equity"]-1)
                self.assertAlmostEqual(totals["net_btc"] - control["net_btc"],
                                       order_check(fixed, cap, trials=10)["observed_gain_btc"])

    def test_separate_paths_equal_one_account(self):
        for cap in (1, 2, 4):
            trades, path = simulate(self.bars, self.macd, "two_sided", cap, separate=True)
            longs, long_path = simulate(self.bars, self.macd, "long_above", cap)
            shorts, short_path = simulate(self.bars, self.macd, "short", cap)
            for x, l, s in zip(path, long_path, short_path, strict=True):
                self.assertAlmostEqual(x["equity"], l["equity"] + s["equity"] - 1)
            split = split_stats(trades)
            self.assertAlmostEqual(split["short_btc"], sum(t["pnl"] for t in shorts))
            self.assertAlmostEqual(split["long_btc"], sum(t["pnl"] for t in longs))
            self.assertEqual(split["long_trades"] + split["short_trades"], len(trades))
            if self.bars[-1].day == date(2026,12,17):
                expected = {1:6.437002, 2:19.580124, 4:13.072038}
                self.assertAlmostEqual(stats(trades,path)["return_pct"], expected[cap], 5)

    def test_spot_short_borrow(self):
        settings = dict(market="spot", start=SPOT_START, cost_bp=5)
        cash = simulate(self.bars, self.macd, **settings)
        financed = simulate(self.bars, self.macd, borrow=.05, **settings)
        self.assertGreater(stats(*cash)["net_btc"], stats(*financed)["net_btc"])
        if self.bars[-1].day == date(2026,12,17):
            self.assertAlmostEqual(stats(*cash)["net_btc"] * 4, .270327, 5)
