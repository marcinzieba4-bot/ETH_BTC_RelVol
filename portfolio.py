"""ETH/BTC Trend next to the other strategies published on zembihf.xyz, month by month.

  python portfolio.py --refresh   # re-read the published result pages, then run
  python portfolio.py             # use data/site_monthly.csv

The other series are those strategies' own published backtests, most of them chosen with
hindsight. Correlations and the change from adding this one are the point here, not the
level of the portfolio's return.
"""
import csv
import io
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from math import sqrt
from statistics import fmean, stdev

import cta
import daily
from live_data import fetch
from research import write

SITE, DATA = "https://zembihf.xyz/", "data/site_monthly.csv"
S, A = "Strategies/{}/index.html", "discretionary-ai/{}/data/{}.csv"
# name: (page, dates, values, capital). Capital turns a profit curve into returns on a constant stake.
CURVES = {"CandleCTA": (S.format("CandleCTA"), "t", "C", 10000), "DefensiveBook": (S.format("DefensiveBook"), "curve.dates", "curve.book", None),
          "IV Skew Reversal": (S.format("LongShortIVSkew"), "pnl.dates", "pnl.nav.A", None), "Looped Basis": (S.format("LoopedBasis"), "t", "eq", None),
          "QQQ Recovery": (S.format("NQRecoveryPyramid"), "eq.dates", "eq.book", 450000), "Skew Momentum": (S.format("SkewMomentum"), "labels", "equity", 150000),
          "WeekendETH": (S.format("WeekendETH"), "t", "eq", None), "LiquidityBulls": (A.format("liquiditybulls", "daily"), "date", "strategy_index", None),
          "RetailPulse": (A.format("retailpulse", "daily_nav"), "date", "nav_usd", None)}
MONTHLY = {"CycleCarry": (A.format("cyclecarry", "monthly"), "mix", 1), "ShortageSeeker": (A.format("shortageseeker", "monthly"), "strategy", 100)}


def month_returns(days, values, capital=None):
    """Percent-of-capital changes between month ends. The first month has no start value."""
    ends = {}
    for d, v in zip(days, values):
        if v is not None:
            ends[d[:7]] = float(v)
    keys = list(ends)
    return {b: (ends[b] - ends[a]) / (capital or ends[a]) for a, b in zip(keys, keys[1:])}


def published(name):
    spec = CURVES.get(name) or MONTHLY[name]
    text = fetch(SITE + spec[0]).decode()
    if name in MONTHLY:
        return {r["month"]: float(r[spec[1]]) / spec[2] for r in csv.DictReader(io.StringIO(text))}
    if spec[0].endswith(".csv"):
        table = list(csv.DictReader(io.StringIO(text)))
        return month_returns([r[spec[1]] for r in table], [r[spec[2]] for r in table], spec[3])
    data = json.JSONDecoder().raw_decode(text, re.search(r"(?:const|let|var)\s+D\s*=\s*", text).end())[0]

    def dig(path):
        value = data
        for key in path.split("."):
            value = value[key]
        return value
    return month_returns(dig(spec[1]), dig(spec[2]), spec[3])


def refresh():
    names = [*CURVES, *MONTHLY]
    with ThreadPoolExecutor() as pool:
        series = dict(zip(names, pool.map(published, names)))
    months = sorted({m for s in series.values() for m in s if m >= "2019-01"})
    write_rows = [dict(month=m, **{n: f"{series[n][m]:.6f}" if m in series[n] else "" for n in names}) for m in months]
    with open(DATA, "w", newline="") as stream:
        w = csv.DictWriter(stream, list(write_rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(write_rows)


def correlation(a, b):
    keys = [m for m in a if m in b]
    x, y = [a[m] for m in keys], [b[m] for m in keys]
    mx, my = fmean(x), fmean(y)
    return sum((p - mx) * (q - my) for p, q in zip(x, y)) / ((len(keys) - 1) * stdev(x) * stdev(y)), len(keys)


def account(returns):
    value, high, dd, wait, longest = 1., 1., 0., 0, 0
    for r in returns:
        value *= 1 + r
        wait = 0 if value >= high else wait + 1
        high, longest = max(high, value), max(longest, wait)
        dd = min(dd, value / high - 1)
    return dict(cagr_pct=100 * (value ** (12 / len(returns)) - 1), max_dd_pct=100 * dd, longest_wait_months=longest,
                sharpe=fmean(returns) / stdev(returns) * sqrt(12))


def mix(series, months):
    """Equal money in every strategy that has data, evened out at each month end."""
    return [fmean(s[m] for s in series if m in s) for m in months]


def untouched(series, months):
    """The same start, but money never moves between strategies."""
    values, out = [1.] * len(series), []
    for m in months:
        before = sum(values)
        values = [v * (1 + s.get(m, 0.)) for v, s in zip(values, series)]
        out.append(sum(values) / before - 1)
    return out


def main():
    if "--refresh" in sys.argv:
        refresh()
    with open(DATA) as stream:
        table = list(csv.DictReader(stream))
    names = [n for n in table[0] if n != "month"]
    others = {n: {r["month"]: float(r[n]) for r in table if r[n]} for n in names}
    days = daily.load()
    line, own = cta.signal_line(days), {}
    for rule, options in daily.RULES:
        _, path = daily.simulate(days, line, **options)
        ends = {f"{p['day']:%Y-%m}": p["equity"] for p in path}
        own[rule] = {m: b - a for m, a, b in zip(ends, [1., *ends.values()], ends.values())}  # stake is topped back up monthly
    rows = []
    for n in names:
        (f, count), (r, _) = correlation(own["fixed"], others[n]), correlation(own["recovery"], others[n])
        rows.append(dict(strategy=n, months=count, fixed=f, recovery=r))
    write("portfolio_correlation.csv", rows, digits=4)
    for r in rows:
        print(f'{r["strategy"]:18}{r["months"]:4}  fixed {r["fixed"]:+.2f}  recovery {r["recovery"]:+.2f}')
    print("average", *(f'{k} {fmean(r[k] for r in rows):+.2f}' for k in own))
    # Money can only be moved between strategies that exist for the whole window.
    result = []
    for start in ("2019-01", "2022-01"):
        months = [r["month"] for r in table if r["month"] >= start]
        full = [s for s in others.values() if sum(m in s for m in months) >= len(months) - 1]
        for label, series in (("others only", full), ("with ETH/BTC fixed", [*full, own["fixed"]]), ("with ETH/BTC recovery", [*full, own["recovery"]]),
                              ("ETH/BTC fixed alone", [own["fixed"]]), ("ETH/BTC recovery alone", [own["recovery"]])):
            for method, f in (("rebalanced", mix), ("never moved", untouched)):
                if len(series) > 1 or method == "rebalanced":
                    result.append(dict(start=start, portfolio=label, money=method, strategies=len(series), **account(f(series, months)),
                                       worst_month_effect_pct=100 * min(series[-1].values()) / len(series)))
    write("portfolio.csv", result, digits=4)
    for r in result:
        print(f'{r["start"]} {r["portfolio"]:24}{r["money"]:12}{r["strategies"]:3}  {r["cagr_pct"]:6.1f}%/yr  dd {r["max_dd_pct"]:6.1f}%  '
              f'wait {r["longest_wait_months"]:3} months  sharpe {r["sharpe"]:.2f}  worst own month {r["worst_month_effect_pct"]:.2f}%')


if __name__ == "__main__":
    main()
