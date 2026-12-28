import csv
import unittest
from datetime import date, timedelta

import cta
import daily
import portfolio

FIRST = date(2026, 1, 1)


def bars(opens, closes=None, midnight=0., later=0., assumed=0.):
    closes = closes or opens
    return [daily.Day(FIRST + timedelta(n), c, o, c, midnight, later, assumed) for n, (o, c) in enumerate(zip(opens, closes))]


def run(days, sides, **options):
    return daily.simulate(days, {d.day: s for d, s in zip(days, sides)}, FIRST + timedelta(1), **{"cost_bp": 0, **options})


class Simulation(unittest.TestCase):
    def test_trades_at_the_next_open_with_a_constant_stake(self):
        trades, path = run(bars([1, 2, 4, 4], [1, 2, 4, 2]), [1, 1, -1, -1])
        self.assertEqual([(t["opened"].day, t["side"], t["price"]) for t in trades], [(2, 1, 2), (4, -1, 4)])
        self.assertAlmostEqual(trades[0]["pnl"], .25)   # 0.25 BTC long doubles
        self.assertAlmostEqual(trades[1]["pnl"], .125)  # the same 0.25 BTC short gains half
        self.assertAlmostEqual(path[-1]["equity"], 1.375)

    def test_cost_and_carry(self):
        trades, _ = run(bars([1, 1, 1, 1], midnight=.01, later=.02), [1, 1, -1, -1], cost_bp=10)
        # Long 0.25 ETH from the 2nd: that day's later funding, the 3rd in full, the 4th's midnight payment.
        self.assertAlmostEqual(trades[0]["carry"], -.25 * (.02 + .01 + .02 + .01))
        self.assertAlmostEqual(trades[0]["fees"], .001 * .5)
        self.assertAlmostEqual(trades[1]["carry"], .25 * .02)
        both = [run(bars([1] * 3, assumed=.05), [s] * 3)[1][-1]["equity"] for s in (1, -1)]
        self.assertEqual(both[0], both[1])  # with no funding data either side pays
        self.assertLess(both[0], 1)

    def test_recovery_size_and_return_to_normal(self):
        prices = [1, 1, .8, .8, .7, .7, .7]
        trades, path = run(bars(prices), [1, 1, -1, -1, -1, -1, -1], cap=2)
        self.assertEqual([(t["opened"].day, t["side"], t["size_x"], t["why_in"]) for t in trades], [(2, 1, 1, "signal"), (4, -1, 2, "signal"), (6, -1, 1, "high")])
        self.assertGreaterEqual(trades[0]["pnl"] + trades[1]["pnl"], 0)
        fixed, _ = run(bars(prices), [1, 1, -1, -1, -1, -1, -1])
        self.assertEqual({t["size_x"] for t in fixed}, {1})

    def test_size_never_passes_the_cap(self):
        prices = [1.]
        for n in range(14):
            prices.append(prices[-1] * (1.1 if n % 2 == 0 else .9))
        # The side set on day n is held from open n+1 to open n+2, always against the move.
        sides = [1 if n % 2 == 0 else -1 for n in range(15)]
        self.assertTrue(all(t["pnl"] < 0 for t in run(bars(prices), sides)[0] if t["closed"]))
        for cap in (1, 2, 4):
            sizes = [t["size_x"] for t in run(bars(prices), sides, cap=cap)[0]]
            self.assertEqual(max(sizes), cap)

    def test_the_stop_date_is_not_traded(self):
        days = bars([1, 1, 2, 9])
        trades, path = run(days, [1] * 4, stop=days[3].day)
        self.assertEqual((path[-1]["day"], trades[-1]["exit"]), (days[2].day, 2))


class Study(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.days = daily.load()
        cls.line = cta.signal_line(cls.days)

    def test_later_prices_do_not_change_earlier_days(self):
        cut = 2500
        changed = [d if n < cut else d._replace(spot_close=9., open=9., close=9.) for n, d in enumerate(self.days)]
        for _, options in daily.RULES:
            a = daily.simulate(self.days, self.line, **options)[1]
            b = daily.simulate(changed, cta.signal_line(changed), **options)[1]
            known = cut - (daily.START - self.days[0].day).days
            self.assertEqual([p["equity"] for p in a[:known]], [p["equity"] for p in b[:known]])

    def test_fixed_size_agrees_with_a_direct_sum(self):
        """Rebuild the fixed account day by day without the simulator."""
        first = (daily.START - self.days[0].day).days
        value, stake, side = 1., 0., 0
        for n in range(first, len(self.days)):
            before, d = self.days[n - 1], self.days[n]
            want = 1 if self.line[before.day] > 0 else -1
            value += stake * (d.open - (before.close if side else 0)) - stake * d.carry_midnight
            if want != side:
                value -= .001 * (abs(stake) * d.open + daily.BASE)
                stake, side = want * daily.BASE / d.open, want
            value += stake * (d.close - d.open) - stake * d.carry_later - abs(stake) * d.close * d.assumed / 365
        self.assertAlmostEqual(value, daily.simulate(self.days, self.line)[1][-1]["equity"], places=10)

    def test_gate_profitable_before_2023_without_doubling(self):
        with open("results/daily_periods.csv") as f:
            rows = {(r["period"], r["rule"]): float(r["return_pct"]) for r in csv.DictReader(f)}
        for period in ("Jun 2016 – 2018", "2019 – 2022", "2023 – now"):
            self.assertGreater(rows[period, "fixed"], 0)


class Portfolio(unittest.TestCase):
    def test_month_returns(self):
        days, values = ("2026-01-05", "2026-01-31", "2026-02-28", "2026-03-10"), (1, 2, 3, 6)
        self.assertEqual(portfolio.month_returns(days, values), {"2026-02": .5, "2026-03": 1.})
        self.assertEqual(portfolio.month_returns(days, values, 10), {"2026-02": .1, "2026-03": .3})

    def test_moving_money_or_not(self):
        series, months = [{"a": 1., "b": 0.}, {"a": 0., "b": 1.}], ("a", "b")
        self.assertEqual(portfolio.mix(series, months), [.5, .5])
        out = portfolio.untouched(series, months)
        self.assertAlmostEqual((1 + out[0]) * (1 + out[1]), 2)
        self.assertEqual(portfolio.account([.5, -.5, 0., 1.])["longest_wait_months"], 2)
        self.assertAlmostEqual(portfolio.correlation({1: 1, 2: 2, 3: 3}, {1: 2, 2: 4, 3: 6})[0], 1)


if __name__ == "__main__":
    unittest.main()
