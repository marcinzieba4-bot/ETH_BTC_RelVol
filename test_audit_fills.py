"""Offline tests for opening windows and reversal turnover."""
import unittest
from datetime import date
from decimal import Decimal

from audit_fills import audit, opening
from cta_data import millis


class OpeningAudit(unittest.TestCase):
    def test_empty_five_minutes_and_volume_weighted_prices(self):
        day = "2024-01-01"
        start = millis(date.fromisoformat(day))
        bars = [[start + i * 60_000, "0.01", "", "", "", "0", "", "0", 0] for i in range(15)]
        for i, price, volume, quote in ((5, "0.03", "1", "0.03"), (14, "0.05", "3", "0.15")):
            bars[i][1], bars[i][5], bars[i][7], bars[i][8] = price, volume, quote, 1
        row = opening(day, bars)
        self.assertEqual(row["first_trade_minute_utc"], "00:05")
        self.assertEqual(row["first_price"], "0.03")
        self.assertEqual(row["vwap5"], "")
        self.assertEqual(row["volume15"], 4)
        self.assertEqual(row["vwap15"], Decimal("0.045"))
        with self.assertRaises(ValueError):
            opening(day, bars[1:])

    def test_reversal_includes_exit_and_keeps_strategies_separate(self):
        first, second = "2024-01-01", "2024-01-02"
        windows = {d: dict(entry_day=d, first_price="0.03", volume5="4", volume15="5")
                   for d in (first, second)}
        trades = [dict(sizing=name, entry_day=day, qty=qty, exit_day=second, price="0.03")
                  for name, day, qty in (("loss2", first, "2"), ("fixed", first, "1"),
                                         ("loss2", second, "-3"))]
        rows = audit(trades, windows)
        self.assertEqual([r["turnover_eth"] for r in rows], [2, 1, 5])
        self.assertTrue(rows[-1]["exceeds_5m"])
        self.assertFalse(rows[-1]["exceeds_15m"])


if __name__ == "__main__":
    unittest.main()
