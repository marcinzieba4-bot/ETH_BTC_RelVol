"""Offline tests for the lagged options filter and loss-based sizing."""
import unittest
from datetime import date, timedelta
from unittest.mock import patch

import cta_options
import research


class OptionFilter(unittest.TestCase):
    def test_signal_uses_one_sequence_and_scaled_net_loss(self):
        days = [date(2026, 1, 2) + timedelta(weeks=i) for i in range(6)]
        line = {d - timedelta(days=1): v for d, v in zip(days, [1, 0, -1, 1, -1, 1])}
        rows = [dict(entry=d, expiry=d + timedelta(weeks=1), pnl=p, zero_sale=False,
                     premium=1, slippage=1, trade_fees=1, delivery_fees=1, intrinsic=p + 3)
                for d, p in zip(days, [-250, 10, -375, -1000, 0, 20])]
        with patch.object(research, "observations", return_value=[(d, {}) for d in days]), \
                patch.object(research, "evaluate", return_value=rows), \
                patch.object(research, "write") as write:
            results = cta_options.run_signal(line)
        self.assertEqual(len(results), 10)
        self.assertEqual({r["counter"] for r in results}, {"shared"})
        ledger = write.call_args_list[1].args[1]
        for sizing, cap, expected in (("fixed", 1, [1] * 5), ("double", 4, [1, 2, 4, 4, 1]),
                                      ("proportional", 2, [1, 1.5, 2, 2, 1]),
                                      ("proportional", 4, [1, 1.5, 2.125, 4, 1])):
            trades = [r for r in ledger if r["mapping"] == "primary"
                      and r["sizing"] == sizing and r["cap"] == cap]
            self.assertEqual([r["signal_line"] for r in trades], [1, -1, 1, -1, 1])
            self.assertEqual([r["long_asset"] for r in trades], ["ETH", "BTC", "ETH", "BTC", "ETH"])
            self.assertEqual([r["multiplier"] for r in trades], expected)
            self.assertNotIn("macd", trades[0])

    def test_options_cost_scenarios_recalculate_after_net_loss(self):
        days = [date(2026, 1, 2), date(2026, 1, 9)]
        line = {d - timedelta(days=1): 1 for d in days}

        def synthetic(data, variant, long_asset, slip_bp):
            return [dict(entry=d, expiry=d + timedelta(weeks=1), zero_sale=False,
                         premium=0, slippage=slip_bp, trade_fees=0, delivery_fees=0,
                         intrinsic=p, pnl=p-slip_bp) for d, p in zip(days, [4, 10])]

        with patch.object(research, "observations", return_value=[(d, {}) for d in days]), \
                patch.object(research, "evaluate", side_effect=synthetic), \
                patch.object(research, "write") as write:
            cta_options.run_signal(line)
        rows = write.call_args_list[2].args[1]
        totals = [(r["slip_bp"], r["total_units"], r["total_pnl"]) for r in rows
                  if r["mapping"] == "primary" and r["sizing"] == "double" and r["cap"] == 2]
        self.assertEqual(totals, [(3, 2, 8), (4, 2, 6), (5, 3, 9)])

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

    def test_switch_exact_zero_missed_fill_and_separate_counters(self):
        days = [date(2026, 1, 2) + timedelta(weeks=i) for i in range(7)]
        signals = {d: (d - timedelta(days=1), v)
                   for d, v in zip(days, [1, 0, -1, 1, 1, -1, 1])}
        winged = {}
        for asset, pnl in (("ETH", [-1, 9, 8, 9, 3, 5, 6]), ("BTC", [1, 9, -2, 1, 2, -4, 3])):
            winged[asset] = {d: dict(entry=d, expiry=d + timedelta(weeks=1), pnl=p,
                                     zero_sale=d == days[3] and asset == "ETH", premium=1,
                                     slippage=1, trade_fees=1, delivery_fees=1, intrinsic=p + 3)
                             for d, p in zip(days, pnl)}
        stats, ledger = cta_options._switch(winged, signals)
        self.assertEqual(len(stats), 10)
        for row in stats:
            self.assertAlmostEqual(row["total_pnl"], row["long_ETH_pnl"] + row["long_BTC_pnl"])
            self.assertLessEqual(row["peak_multiplier"], row["cap"])
        for counter, sizes in (("shared", [1, 2, 4, 1, 2]), ("independent", [1, 1, 2, 2, 1])):
            trades = [r for r in ledger if r["mapping"] == "primary"
                      and r["counter"] == counter and r["cap"] == 4]
            self.assertEqual([r["multiplier"] for r in trades], sizes)
            self.assertEqual([r["unit_pnl"] for r in trades], [-1, -2, 3, -4, 6])
        inverse = [r for r in ledger if r["mapping"] == "inverse" and r["cap"] == 1]
        self.assertEqual([r["unit_pnl"] for r in inverse], [1, 8, 1, 2, 5, 3])


if __name__ == "__main__":
    unittest.main()
