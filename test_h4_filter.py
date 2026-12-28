import csv
import re
import unittest

import numpy as np

import cta
import h4
import h4_filter as f


def by_hand(m, want, start, cap, cost):
    """The same account, candle by candle and written separately."""
    cash, qty, entry, side, multiple, result, equity = 1., 0., 0., 0, 1, 0., []
    for i in range(int(np.searchsorted(m.time, start)), len(m.time)):
        price = m.open[i]
        paid = -qty * m.funding[i] - abs(qty) * m.assumed[i]
        cash, result = cash + paid, result + paid
        if want[i - 1] != side:
            if qty:
                gain = qty * (price - entry) - abs(qty) * price * cost / 1e4
                cash, result = cash + gain, result + gain
                multiple = min(cap, 2 * multiple) if result < 0 else 1
            side, qty = int(want[i - 1]), want[i - 1] * .25 * multiple / price
            entry, result = price, -abs(qty) * price * cost / 1e4
            cash += result
        equity.append(cash + qty * (m.close[i] - entry))
    return np.array(equity)


class Filtered(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = f.load()
        cls.start = f.stamp(2023, 1, 1)
        with open("results/h4_filter.csv") as stream:
            cls.rows = list(csv.DictReader(stream))

    def test_rule(self):
        m, side = self.m, f.decide(self.m, (12, 26, 9, 300))
        line, average = f.signal_line(m.close, 12, 26, 9), f.ema(m.signal, 300)
        for i in range(2000, len(side), 997):
            self.assertEqual(side[i], 1 if f.signal_line(m.signal[:i + 1], 12, 26, 9)[-1] > 0 and m.signal[i] > average[i] else
                             -1 if f.signal_line(m.signal[:i + 1], 12, 26, 9)[-1] < 0 and m.signal[i] < average[i] else 0)
        self.assertEqual(len(line), len(side))
        self.assertEqual(set(side.tolist()), {-1, 0, 1})

    def test_sizes(self):
        self.assertEqual(f.multiples(np.array([-1., -1, -1, -1, 1, -1, 0, 1]), 4).tolist(), [1, 2, 4, 4, 4, 1, 2, 2])

    def test_separate_account(self):
        for setting in ((12, 26, 9, 300), (72, 156, 54, 300)):
            side = f.decide(self.m, setting)
            for start in (f.stamp(2019, 1, 1), self.start):
                for cap in (1, 4):
                    np.testing.assert_allclose(f.run(self.m, side, start, cap=cap).equity, by_hand(self.m, side, start, cap, 3), atol=1e-10)

    def test_matches_the_older_simulator_without_the_filter(self):
        bars = h4.load()
        signals = h4.signals(bars, cta.load_bars())
        for name, setting in (("H4", (12, 26, 9, 0)), ("H4_slow", (72, 156, 54, 0))):
            old = np.array([p["equity"] for p in h4.replay(bars, signals[name], 4, None, 3)[1]])
            new = f.run(self.m, f.decide(self.m, setting), f.stamp(2023, 6, 1)).equity
            np.testing.assert_allclose(new[:len(old) - 1], old[:-1], atol=1e-10)

    def test_no_look_ahead(self):
        cut = np.searchsorted(self.m.time, f.stamp(2025, 6, 1))
        changed = self.m._replace(signal=np.where(np.arange(len(self.m.time)) >= cut, self.m.signal * 1.3, self.m.signal))
        a, b = (f.run(x, f.decide(x, (12, 26, 9, 300)), self.start).equity for x in (self.m, changed))
        n = cut - np.searchsorted(self.m.time, self.start)
        np.testing.assert_array_equal(a[:n + 1], b[:n + 1])
        self.assertFalse(np.allclose(a, b))

    def test_metrics(self):
        m = self.m
        q = f.metrics(m, f.Result(np.array([1.1, .99, 1.2, 1.14]), None), self.start)
        self.assertAlmostEqual(q["max_dd_pct"], -10)
        self.assertAlmostEqual(q["longest_wait_days"], 2 / 6)
        self.assertAlmostEqual(q["waiting_now_days"], 1 / 6)

    def test_document(self):
        with open("H4_FILTER.md") as stream:
            text = stream.read()
        for r in self.rows:
            if r["cost_bp"] == "3" and r["candles_late"] == "0" and r["name"] in ("yours", "slow") and r["cap"] != "2":
                self.assertIn(f"{float(r['return_pct']):+.1f}%", text)
                self.assertIn(f"{float(r['max_dd_pct']):.1f}%".replace("-", "−"), text)
        self.assertFalse(re.search(r"\bnan\b", text))


if __name__ == "__main__":
    unittest.main()
