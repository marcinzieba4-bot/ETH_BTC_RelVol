"""Reconcile daily and intraday accounting for the December update."""
import unittest

import cta
import d1_update as d1


class DailyUpdateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bars, cls.daily = d1.load()
        cls.summary, cls.annual, cls.trades = d1.direct(cls.bars, cls.daily)

    def test_perpetual_returns_match_daily_funding(self):
        line = cta.signal_line(self.daily)
        for label, cap, move in d1.SIGNAL_CASES:
            trades, _ = cta.simulate(self.daily, line, "two_sided", cap, cost_bp=3, recovery_move=move)
            intraday = [r for r in self.trades if r["market"] == "perp" and r["sizing"] == label]
            self.assertEqual(len(intraday), 27)
            for x, y in zip(trades, intraday, strict=True):
                self.assertEqual(x["entry_day"], y["entry_day"].date())
                self.assertEqual(x["days"], y["days"])
                self.assertAlmostEqual(x["pnl"], y["pnl"])
                self.assertEqual(y["signal_day"] + d1.source.DAY, y["entry_day"])
                self.assertEqual(y["entry_day"].hour, 0)

    def test_annual_and_account_totals(self):
        for r in self.summary:
            def matching(row):
                return all(row[k] == r[k] for k in ("market", "start", "sizing"))
            self.assertAlmostEqual(sum(x["net_btc"] for x in self.annual if matching(x)), r["net_btc"])
            self.assertAlmostEqual(sum(x["pnl"] for x in self.trades if matching(x)), r["net_btc"])
            self.assertEqual(r["active_days"], (d1.END-r["start"]).days+1)
            self.assertAlmostEqual(r["calmar"], r["cagr_pct"]/abs(r["max_dd_pct"]))
            if r["market"] == "perp":
                self.assertLess(r["minus_best_two"], 0)
                self.assertAlmostEqual(r["open_drawdown_days"], 490+1/6)

    def test_monthly_signal_only_uses_previous_close(self):
        summary, rows = d1.options(self.bars, self.daily)
        daily, slow = rows[:47], rows[47:]
        line = cta.signal_line(self.daily)
        for r in daily:
            self.assertEqual(r["signal"], "up" if line[r["entry"]-d1.source.DAY] > 0 else "down")
        different = [x["entry"] for x, y in zip(daily, slow, strict=True) if x["signal"] != y["signal"]]
        self.assertEqual(different, [d1.date(2024, 2, 23)])
        self.assertAlmostEqual(summary[0]["net"], 189.86, places=2)
        self.assertAlmostEqual(summary[1]["net"], -7.03, places=2)
