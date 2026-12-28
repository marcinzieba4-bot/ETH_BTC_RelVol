"""Timing, selection, partial execution and ledger reconciliation for ETHBTC filters."""
import csv
from datetime import date
import unittest

import cta
import filters as f
import filter_fills as ff
import h4
from research import OUT


class FilterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bars, cls.candles = f.load()
        cls.perp = f.sample(bars, f.PERP_START, f.STOP)
        cls.h4 = f.signals(cls.candles, "H4")
        cls.flow = ff.tape(cls.perp)

    def test_partial_candle_is_never_available(self):
        series = self.candles[-600:-1]
        for clock in ("H8", "D1", "D2"):
            history = f.signals(series, clock)
            revised = f.signals(series[:-1]+[series[-1]._replace(high=10., close=10.)], clock)
            for name in f.FILTERS:
                line, prior = history[name]
                self.assertEqual(prior, revised[name][1])
                for stamp, mark in prior.items():
                    self.assertLessEqual(mark+h4.STEP, stamp)
                    self.assertEqual(line[mark], revised[name][0][mark])
                self.assertLessEqual(max(line)+h4.STEP, series[-1].end)

    def test_daily_matches_original_account(self):
        signal = f.signals(self.candles, "D1")["plain"]
        actual = f.replay(self.perp, signal, sizing="double4")[0]
        self.assertAlmostEqual(actual["return_pct"], 72.11985, places=4)
        self.assertAlmostEqual(actual["max_dd_pct"], -33.74907, places=4)
        self.assertEqual(actual["trades"], 27)
        self.assertTrue(all((v+h4.STEP).hour == 0 for v in signal[1].values()))

    def test_ema_side_and_partial_history(self):
        # A first upward move creates a bullish MACD and a close above trend.
        t = h4.midnight(date(2023, 10, 1))
        candles = [f.Candle(t+(i+1)*h4.STEP, 1, max(p, 1), min(p, 1), p)
                   for i, p in enumerate([1., 1.1, 1.09, .999, .80, .75])]
        lines = f.signals(candles, "H4")
        self.assertEqual(list(lines["confirm"][0].values())[:3], [0, 0, 1])
        self.assertEqual(list(lines["plain"][0].values())[3], 1)
        self.assertEqual(list(lines["ema50"][0].values())[3], 0)
        self.assertEqual(list(lines["ema50"][0].values())[-1], -1)

    def test_ranking_ties(self):
        rows = [dict(clock=clock, rule="plain", spot_calmar=ratio, perp_calmar=ratio,
                     spot_longest_drawdown_days=20, perp_longest_drawdown_days=10)
                for clock, ratio in (("x", 1), ("y", 2), ("z", 2))]
        f.rank(rows)
        self.assertEqual([r["score"] for r in rows], [1.75, 1.75, 2.5])
        self.assertEqual(len(f.monthly_starts()), 19)

    def test_open_orders_and_reference_turnover(self):
        signal = self.h4["ema50"]
        result, trades, _, _ = f.replay(self.perp, signal, sizing="double4")
        self.assertAlmostEqual(result["return_pct"], 86.18462478, places=6)
        windows, _ = f.opening_windows(self.perp)
        orders = list(f.orders(trades, windows))
        self.assertEqual(len(orders), 373)
        self.assertEqual(sum(r["participation_pct"] > 100 for r in orders), 47)
        for t, w in windows.items():
            first = next((i, pair) for i, pair in enumerate(self.flow[t]) if pair[0] > 0)
            self.assertEqual(w["delay_min"], 15*first[0])
            self.assertEqual((w["volume_eth"], w["vwap"]), first[1])

    def test_capped_replay(self):
        trades, path = ff.simulate(self.perp, self.flow, self.h4["ema50"])
        self.assertEqual(len(trades), 188)
        self.assertEqual(sum(t["filled_at"] is None for t in trades), 1)
        self.assertAlmostEqual(path[-1]["equity"], 1.63576409, places=7)
        timing, episodes = h4.account_recovery(path)
        self.assertAlmostEqual(timing["longest_drawdown_days"], 419 + 2/3)
        worst = max(episodes, key=lambda e: e["days"])
        self.assertEqual(worst["recovered_at"].date(), date(2026, 12, 4))
        for t in trades:
            self.assertLessEqual(t["entered"], t["target"]+1e-12)
            self.assertAlmostEqual(t["pnl"], t["side"]*(t["exited"]-t["entered"])+t["carry"]-t["fees"])

    def test_partial_fills_pay_funding_and_reverse_after_exit(self):
        start = h4.midnight(date(2026, 1, 1))
        stamps = [start+i*h4.STEP for i in range(3)]
        bars = [cta.Bar(t, 1., 1., 1., 1., .01, 0.) for t in stamps]
        flow = {stamps[0]: [(.5, 1.), (1., 1.)], stamps[1]: [(1., .9), (1., .9), (10., 1.)],
                stamps[2]: [(10., .9)]}
        prior = {t: t-h4.STEP for t in stamps}
        line = {prior[t]: d for t, d in zip(stamps, (1, -1, 0))}
        trades, path = ff.simulate(bars, flow, (line, prior), cost=0)
        first, second = trades
        self.assertAlmostEqual(first["entered"], .15)
        self.assertIsNone(first["filled_at"])
        self.assertAlmostEqual(first["carry"], -.0015)
        self.assertAlmostEqual(first["pnl"], -.0165)
        self.assertEqual(first["exit_slices"], 2)
        self.assertEqual(first["exit"], second["first_slice_start"])
        self.assertAlmostEqual(second["target"], .5)
        self.assertAlmostEqual(second["carry"], .005)
        self.assertAlmostEqual(path[-1]["equity"], 1-.0165+.055)

    def test_grid_size_and_fresh_account_pairs(self):
        with (OUT/"filters_selection.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), len(f.FILTERS)*len(f.CLOCKS))
        self.assertEqual({(r["clock"], r["rule"]) for r in rows[:2]}, {("H4", "slope"), ("H8", "slope")})
        with (OUT/"filters_volume_starts.csv").open() as stream:
            short = [r for r in csv.DictReader(stream) if r["clock"] == "H4"]
        self.assertEqual(len(short), 19)
        self.assertEqual(sum(int(r["faster"]) for r in short), 17)


if __name__ == "__main__":
    unittest.main()
