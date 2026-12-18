"""Offline ETHBTC execution, cash accounting, and historical checks."""
import unittest
from dataclasses import replace
from datetime import date

from cta import (Bar, DAY, PERP_START, SPOT_START, load_bars, macd_line,
                 order_check, simulate, stats, target)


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


class ResearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bars = [b for b in load_bars() if b.day <= date(2026,12,17)]
        cls.macd = macd_line(cls.bars)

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

    def test_spot_short_borrow(self):
        settings = dict(market="spot", start=SPOT_START, cost_bp=5)
        cash = simulate(self.bars, self.macd, **settings)
        financed = simulate(self.bars, self.macd, borrow=.05, **settings)
        self.assertGreater(stats(*cash)["net_btc"], stats(*financed)["net_btc"])
        if self.bars[-1].day == date(2026,12,17):
            self.assertAlmostEqual(stats(*cash)["net_btc"] * 4, .270327, 5)
