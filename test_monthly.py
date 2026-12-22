"""Contract signs, fees, timing and monthly option regression checks."""
from datetime import date
import unittest
from unittest.mock import patch

import cta
import h4
import monthly
import monthly_candles
import monthly_data
import monthly_quotes

START = date(2024, 11, 29)
END = date(2024, 12, 27)


def fixture(eth=120., btc=90.):
    def chain(delivery):
        quotes = {(k, kind): dict(mark=price, bid=price-.001, ask=price+.001,
                                   age_s=5, bid_size=99., ask_size=101.)
                  for k, price in [(90, .02), (100, .05), (110, .02)]
                  for kind in ("C", "P")}
        return dict(index=100., forward=100., settle=delivery, quotes=quotes)
    return {"ETH": chain(eth), "BTC": chain(btc)}


class MonthlyTests(unittest.TestCase):
    def test_positions(self):
        for signal, a, b in (("up", "ETH", "BTC"), ("down", "BTC", "ETH")):
            self.assertEqual(monthly.positions("short_pair", signal), {a: ("P", -1), b: ("C", -1)})
            self.assertEqual(monthly.positions("call_pair", signal), {a: ("C", 1), b: ("C", -1)})

    def test_month_end(self):
        self.assertEqual(monthly_data.next_month(START), END)
        self.assertEqual(monthly_data.next_month(END), date(2025, 1, 31))
        self.assertEqual(monthly_data.last_friday(2024, 2), date(2024, 2, 23))
        self.assertAlmostEqual(monthly_data.term(START, END)*365*24, 28*24-1)
        self.assertAlmostEqual(monthly_data.term(END, date(2025, 1, 31))*365*24, 35*24-1)

    def test_signal_uses_only_completed_bars(self):
        bars = [cta.Bar(h4.midnight(START)+i*h4.STEP, close, close, None, None, None, None)
                for i, close in enumerate([1., 1.01, .01])]
        with patch("monthly.h4.load", return_value=bars):
            lines = monthly.signal_series()
        stamp = h4.midnight(START)+2*h4.STEP
        self.assertAlmostEqual(lines[stamp], .01*(2/73-2/157)*2/55)
        self.assertLess(lines[stamp+h4.STEP], 0.)
        rows = list(monthly.simulate([(START, END, fixture())], lines, costs=(3,), widths=(0,)))
        self.assertEqual([r["signal"] for r in rows], ["up", "up"])
        rows = list(monthly.simulate([(START, END, fixture())], {h4.midnight(START): 0.},
                                     costs=(3,), widths=(0,), hour=0))
        self.assertTrue(all(r["pnl"] == r["costs"] == 0 for r in rows))

    def test_intrinsic_and_costs(self):
        # $100 reference spot. Each leg has 100 units and $500 mid premium.
        t = monthly.trade(START, END, fixture(), "down", "short_pair", 0, 3)
        self.assertAlmostEqual(t["premium_debit"], -994.)
        self.assertEqual(t["intrinsic"], -3000.)
        self.assertAlmostEqual(t["pnl"], -3000 + 994 - 6 - 100*.00015*(120+90))
        calls = monthly.trade(START, END, fixture(), "up", "call_pair", 0, 3)
        self.assertAlmostEqual(calls["premium_debit"], 6.)
        self.assertAlmostEqual(calls["pnl"], 2000 - 6 - 6 - 100*.00015*120)
        self.assertAlmostEqual(calls["pnl"], calls["eth_pnl"]+calls["btc_pnl"])
        self.assertAlmostEqual(calls["gross_pnl"]-calls["pnl"], calls["costs"])

    def test_crossed_quotes_and_depth(self):
        book = fixture()
        t = monthly.trade(START, END, book, "up", "call_pair", 0, 3, cross=True)
        self.assertAlmostEqual(t["eth_fill_coin"], .0513)
        self.assertAlmostEqual(t["btc_fill_coin"], .0487)
        self.assertAlmostEqual(t["premium_debit"], 26.)
        self.assertEqual(monthly_quotes.coverage(book, "up", "call_pair", 0), (False, 5))
        book["BTC"]["quotes"][100, "C"]["bid_size"] = 100
        self.assertEqual(monthly_quotes.coverage(book, "up", "call_pair", 0), (True, 5))

    def test_wings_cap_the_short_on_its_own_asset(self):
        for eth in (120., 1000.):
            for name, loss in (("short_pair", -2000.), ("call_pair", -1000.)):
                t = monthly.trade(START, END, fixture(eth, 50.), "down", name, 0, 3,
                                  hedge_width=10)
                self.assertEqual(t["eth_hedge_leg"], "buy_C")
                self.assertEqual(t["intrinsic"], loss)
                self.assertAlmostEqual(t["pnl"], sum(t[a+k+"pnl"] for a in ("eth_", "btc_")
                                                     for k in ("", "hedge_")))

    def test_equity_high_and_censored_drawdown(self):
        rows = [dict(entry=START, expiry=date(2025, i, 1), pnl=v, costs=0)
                for i, v in enumerate([1000, -2100, 2100, -1], 1)]
        stats = monthly.period_stats(rows)
        self.assertAlmostEqual(stats["max_dd_pct"], -10.)
        self.assertEqual(stats["longest_drawdown_days"], 59)
        self.assertEqual(stats["longest_open"], 0)
        self.assertEqual(stats["end_below_peak_days"], 31)
        self.assertEqual(monthly.period_stats(rows[:2])["longest_open"], 1)

    def test_paired_histories_and_results(self):
        lines = monthly.signal_series()
        for source, n, short, calls in (
            (monthly.roll_data(), 24, -4316.43, -4145.98),
            (monthly.roll_data(monthly_candles.DATA, candles=True), 28, 420.44, 991.23),
            (monthly.dvol_data(), 68, -4691.48, -16042.16),
        ):
            trades = list(monthly.simulate(source, lines, costs=(3,), widths=(0,)))
            rows = list(monthly.comparison(trades))
            self.assertEqual(len(trades), n*2)
            self.assertEqual(len(rows), n)
            self.assertAlmostEqual(rows[-1]["short_pair_cumulative"], short, places=2)
            self.assertAlmostEqual(rows[-1]["call_pair_cumulative"], calls, places=2)


if __name__ == "__main__":
    unittest.main()
