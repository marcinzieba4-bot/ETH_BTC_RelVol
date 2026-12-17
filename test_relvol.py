"""Offline regression and payoff checks. Run with python -m unittest -v."""
import json
import unittest
from copy import deepcopy
from datetime import date, datetime, UTC
from pathlib import Path
from unittest.mock import patch

from market import expiry_tag, select_strikes, snapshot
from research import evaluate, observations, quotes_for, reverse_summary, summary
from strategy import Leg, bounds, entry, package, settle
from surface import TERM, invert, premium
from ticket import EXAMPLE_EXPIRY, recent_history, screen, sizing

EXAMPLE = json.loads(Path("data/example.json").read_text())


class Payoffs(unittest.TestCase):
    def setUp(self):
        self.legs = package(EXAMPLE, {"ETH": 3, "BTC": .1})

    def test_strike_and_extremes(self):
        # ETH widths 140/130, BTC widths 2000/2000. Only one wing pays.
        self.assertEqual(bounds(self.legs), (200, 390))
        for eth, gain in ((100, 420), (1330, 420), (1450, 60), (1470, 0),
                          (1500, 90), (1600, 390), (5000, 390)):
            for btc, loss in ((1000, 200), (44000, 200), (46000, 0),
                              (47000, 100), (48000, 200), (150000, 200)):
                cash, fee = settle(self.legs, {"ETH": eth, "BTC": btc})
                self.assertAlmostEqual(cash, gain - loss)
                self.assertGreaterEqual(fee, 0)

    def test_reverse_prices_actual_sides_and_switches_caps(self):
        legs = package(EXAMPLE, {"ETH": 3, "BTC": .1}, long_asset="BTC")
        self.assertEqual(bounds(legs), (420, 200))
        for leg, original, quote in zip(legs, self.legs, EXAMPLE):
            self.assertEqual(leg.qty, -original.qty)
            self.assertEqual(leg.coin, quote["ask" if leg.qty > 0 else "bid"])
        self.assertEqual(settle(legs, {"ETH": 1000, "BTC": 46000})[0], -420)
        self.assertEqual(settle(legs, {"ETH": 1470, "BTC": 90000})[0], 200)
        self.assertEqual(settle(legs, {"ETH": 2000, "BTC": 90000})[0], -190)
        self.assertGreater(sum(entry(legs)) + sum(entry(self.legs)), 0)

    def test_eth_protection_leaves_btc_uncapped(self):
        legs = package(EXAMPLE, {"ETH": 3, "BTC": .1}, 0, long_asset="BTC")
        self.assertEqual(len(legs), 6)
        self.assertEqual(settle(legs, {"ETH": 3000, "BTC": 56000})[0], 610)
        self.assertEqual(settle(legs, {"ETH": 100, "BTC": 46000})[0], -420)
        with self.assertRaises(ValueError):
            package(EXAMPLE, {"ETH": 3, "BTC": .1}, long_asset="unknown")

    def test_half_and_no_wings(self):
        self.assertEqual(self.legs, package(EXAMPLE, {"ETH": 3, "BTC": .1}, eth_sale=1))
        for fraction in (0, .5, 1):
            legs = package(EXAMPLE, {"ETH": 3, "BTC": .1}, fraction)
            gross, _ = settle(legs, {"ETH": 1700, "BTC": 46000})
            self.assertAlmostEqual(gross, 690 - 300*fraction)
        bare = package(EXAMPLE, {"ETH": 3, "BTC": .1}, 0, False)
        self.assertEqual(len(bare), 4)
        self.assertEqual(settle(bare, {"ETH": 1470, "BTC": 66000})[0], -2000)

    def test_no_missing_or_oversold_wings(self):
        for bad in (EXAMPLE[:-1], EXAMPLE + [EXAMPLE[0]]):
            with self.assertRaises(ValueError):
                package(bad, {"ETH": 3, "BTC": .1})
        with self.assertRaises(ValueError):
            package(EXAMPLE, {"ETH": 3, "BTC": .1}, 1.1)

    def test_capped_fees_and_combo(self):
        leg = Leg("ETH", "wing_call", 100, -2, 100, .001)
        self.assertAlmostEqual(leg.trade_fee, .025)
        self.assertEqual(leg.settle(90), (0, 0))
        self.assertAlmostEqual(leg.settle(100.01)[1], .0025)
        self.assertAlmostEqual(leg.settle(110)[1], .033)
        legs, _ = sizing(EXAMPLE, 500)
        self.assertAlmostEqual(entry(legs)[1], 2 * entry(legs, True)[1])


class Market(unittest.TestCase):
    def test_parity_and_fit(self):
        f, k, v = 3200, 3300, .7
        c = premium(f, k, v, TERM, "C")
        p = premium(f, k, v, TERM, "P")
        self.assertAlmostEqual(c-p, 1-k/f)
        self.assertAlmostEqual(invert(lambda x: premium(f,k,x,TERM,"C"), .01, 5, c), v)
        self.assertAlmostEqual(invert(lambda x: -premium(x,k,v,TERM,"P"), 3000, 3500, -p), f, 5)

    def test_listed_strikes(self):
        chain = {"P": {90: "", 100: "", 110: ""}, "C": {100: "", 110: "", 120: ""}}
        result = select_strikes(chain, 105, .1)
        self.assertEqual(result, dict(atm_put=100, atm_call=100, wing_put=90, wing_call=110))
        self.assertEqual(expiry_tag(date(2026, 2, 6)), "6FEB26")

    def test_stale_snapshot_rejected(self):
        chain = {"C": {100: "C", 110: "U"}, "P": {100: "P", 90: "L"}}
        with patch("market._listing", return_value=(chain, 100)), \
             patch("market._quote", side_effect=EXAMPLE), patch("market.unix_time", return_value=1797547600):
            with self.assertRaisesRegex(ValueError, "Stale"):
                snapshot(EXAMPLE_EXPIRY)

    def test_lot_and_risk_limits(self):
        self.assertIsNone(sizing(EXAMPLE, 300))
        legs, reserve = sizing(EXAMPLE, 500)
        self.assertEqual([l.qty for l in legs], [3, 3, -3, -3, -.1, -.1, .1, .1])
        self.assertAlmostEqual(sum(entry(legs)), 109.72179275)
        self.assertAlmostEqual(200 + sum(entry(legs)) + reserve, 313.77, places=2)
        thin = deepcopy(EXAMPLE)
        thin[0]["ask_size"] = 2
        self.assertIsNone(sizing(thin, 500))
        with self.assertRaises(ValueError):
            screen(EXAMPLE, date(2026, 12, 18), [], 500)
        self.assertIn("stale historical", screen(EXAMPLE, EXAMPLE_EXPIRY, [], 500))


class History(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = list(observations())

    def test_each_outcome(self):
        rows = evaluate(self.data, "Both wings")
        for r in rows:
            expected = 0
            for a, sign in (("ETH", 1), ("BTC", -1)):
                k, lo, hi, t, s = (r[a+"_"+key] for key in ("atm", "lower", "upper", "settle", "spot"))
                expected += sign * 10_000 / s * abs(max(lo, min(hi, t)) - k)
            self.assertAlmostEqual(r["intrinsic"], expected)
            self.assertAlmostEqual(r["pnl"], expected-r["premium"]-r["trade_fees"]-r["delivery_fees"])
            self.assertGreaterEqual(r["pnl"]+r["delivery_fees"]+1e-8, r["worst_before_delivery"])

    def test_past_only(self):
        original = self.data[:27]
        altered = deepcopy(original)
        for obs in altered[-1][1]["ETH"].values():
            obs["settle"] = "50000"
        self.assertEqual(quotes_for(original[-1][1]), quotes_for(altered[-1][1]))
        left = evaluate(original, "Both wings")
        right = evaluate(altered, "Both wings")
        self.assertIsNone(left[-2]["forecast"])
        self.assertIsNotNone(left[-1]["forecast"])
        self.assertEqual(left[-1]["edge"], right[-1]["edge"])
        self.assertNotEqual(left[-1]["pnl"], right[-1]["pnl"])

    def test_friday_rolls_only_after_settlement(self):
        end = self.data[-1][0]
        if len(self.data) < 27:
            self.skipTest("Test needs 27 weeks")
        friday = datetime.combine(end, datetime.min.time(), UTC)
        before = recent_history(friday.replace(hour=7, minute=59))
        after = recent_history(friday.replace(hour=8))
        self.assertEqual(len(after), 26)
        self.assertEqual(before[-1][0], self.data[-3][0])
        self.assertEqual(after[-1][0], self.data[-2][0])

    def test_reversal_changes_gross_sign_but_keeps_costs(self):
        for v in ("Bare", "Both wings"):
            original = evaluate(self.data, v)
            reverse = evaluate(self.data, v, long_asset="BTC")
            for x, y in zip(original, reverse):
                self.assertEqual(x["expiry"], y["expiry"])
                self.assertAlmostEqual(x["intrinsic"], -y["intrinsic"])
                self.assertAlmostEqual(x["delivery_fees"], y["delivery_fees"])
                self.assertAlmostEqual(x["intrinsic"]-x["premium"]+x["slippage"], -y["gross_pnl"])
                self.assertAlmostEqual(y["costs"], y["trade_fees"]+y["delivery_fees"]+y["slippage"])
                self.assertAlmostEqual(y["pnl"], y["gross_pnl"]-y["costs"])
                self.assertLess(x["pnl"]+y["pnl"], 0)

    def test_published_sample(self):
        end = date(2026, 12, 4)
        start = date(2024, 12, 13)
        data = [(d,g) for d,g in self.data if start <= d <= end]
        if len(data) != 104:
            self.skipTest("Bundled two-year window replaced")
        rows = evaluate(data, "Both wings")
        self.assertAlmostEqual(summary("test", rows)["avg_pnl"], -67.475961, 5)
        self.assertEqual(sum(r["signal"] is True for r in rows), 4)
        self.assertEqual(sum(r["actual_sides"] == 8 for r in rows), 79)
        ticket = screen(EXAMPLE, EXAMPLE_EXPIRY, data, 500)
        self.assertIn("SKIP", ticket)
        self.assertIn("$45.75", ticket)
        reverse = evaluate(data, "Both wings", long_asset="BTC")
        self.assertEqual(sum(r["signal"] is True for r in reverse), 14)
        self.assertAlmostEqual(reverse_summary("test", reverse)["avg_pnl"], -35.480972, 5)
        bare = evaluate(data, "Bare", long_asset="BTC")
        self.assertAlmostEqual(reverse_summary("test", bare)["avg_pnl"], -15.645906, 5)
        swapped = evaluate(data, "Both wings", ew=.05, bw=.10, long_asset="BTC")
        self.assertEqual(reverse_summary("test", swapped)["n"], 101)
        ticket = screen(EXAMPLE, EXAMPLE_EXPIRY, data, 500, long_asset="BTC")
        self.assertIn("SKIP", ticket)
        self.assertIn("BTC wing payout too small", ticket)
        self.assertIn("Credit after fees $52.19", ticket)
        self.assertIn("Minimum credit after entry fees $71.12", ticket)
