"""Offline tests for the lagged options filter and loss-based sizing."""
import unittest
from datetime import date, timedelta
from unittest.mock import patch

import cta_options
import research


class OptionFilter(unittest.TestCase):
    def test_exact_thursday_required(self):
        friday = date(2026, 12, 4)
        thursday = friday - timedelta(days=1)
        for value in (None, float("nan"), float("inf")):
            signals = {friday: -1, thursday - timedelta(days=1): -1}
            if value is not None:
                signals[thursday] = value
            with self.assertRaisesRegex(ValueError, "2026-12-03"):
                cta_options._signals([(friday, {})], signals)

    def test_cap_reset_skip_and_equal_exposure(self):
        fridays = [date(2026, 1, 2) + timedelta(weeks=i) for i in range(8)]
        macd = {d - timedelta(days=1): -1 for d in fridays}
        macd[fridays[1] - timedelta(days=1)] = 0
        # A filtered winner and a missed fill must both leave the size unchanged.
        rows = [dict(entry=d, expiry=d + timedelta(weeks=1), pnl=p, zero_sale=i == 3,
                     premium=1, slippage=1, trade_fees=1, delivery_fees=1, intrinsic=p + 3)
                for i, (d, p) in enumerate(zip(fridays, [-1, 10, -2, 20, -3, -4, 0, 5]))]
        with patch.object(research, "observations", return_value=[(d, {}) for d in fridays]), \
                patch.object(research, "evaluate", return_value=rows), \
                patch.object(research, "write") as write:
            summaries = cta_options.run(macd)
        selected = {r["sizing"]: r for r in summaries if r["variant"] == "Both wings"
                    and r["long_asset"] == "ETH" and r["regime"] == "MACD < 0"}
        ledger = write.call_args_list[1].args[1]
        trades = [r for r in ledger if r["long_asset"] == "ETH" and r["regime"] == "MACD < 0"
                  and r["sizing"] == "cap4"]
        self.assertEqual([r["multiplier"] for r in trades], [1, 2, 4, 4, 4, 1])
        capped, matched = selected["cap4"], selected["matched4"]
        self.assertEqual(selected["cap2"]["peak_multiplier"], 2)
        self.assertAlmostEqual(selected["cap2"]["total_units"], selected["matched2"]["total_units"])
        self.assertAlmostEqual(capped["total_units"], matched["total_units"])
        self.assertAlmostEqual(matched["total_pnl"], -5 * 16/6)
        self.assertAlmostEqual(capped["pnl_per_unit"], -28/16)
        self.assertEqual(capped["worst"], -16)
        self.assertEqual(capped["max_dd"], -33)
        self.assertEqual(capped["total_costs"], 48)
        self.assertTrue(all(r["sizing"] == "fixed" for r in summaries if r["variant"] != "Both wings"))

    def test_fixed_reconciles_to_weekly_model(self):
        data = list(research.observations())
        signals = {d - timedelta(days=1): (-1 if i % 2 else 0) for i, (d, _) in enumerate(data)}
        with patch.object(research, "write"):
            results = cta_options.run(signals)
        for long in ("ETH", "BTC"):
            baseline = research.evaluate(data, "Both wings", long_asset=long)
            rows = {r["regime"]: r for r in results if r["long_asset"] == long
                    and r["variant"] == "Both wings" and r["sizing"] == "fixed"}
            self.assertAlmostEqual(rows["all"]["total_pnl"],
                                   sum(r["pnl"] for r in baseline if not r["zero_sale"]))
            self.assertAlmostEqual(rows["MACD < 0"]["total_pnl"] + rows["MACD >= 0"]["total_pnl"],
                                   rows["all"]["total_pnl"])


if __name__ == "__main__":
    unittest.main()
