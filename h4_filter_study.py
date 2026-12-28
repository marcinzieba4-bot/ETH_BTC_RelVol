"""Optimize the filtered four-hour rule and test whether optimizing would have helped.

  python h4_filter_study.py   # about a minute. Writes results/h4_filter*.csv
"""
import csv
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

import portfolio
from h4_filter import BASE, CAP, COST, EMA, FAST, SLOW, decide, ema, load, metrics, month_ends, multiples, run, stamp

# Settings tried: fast, slow and signal periods with slow at least 1.5 times fast, and the filter (0 is off).
FASTS = 6, 8, 10, 12, 16, 20, 24, 30, 36, 48, 60, 72
SLOWS = 18, 21, 26, 32, 39, 52, 65, 78, 104, 130, 156, 208
PERIODS = 5, 7, 9, 12, 18, 27, 36, 54
EMAS = 0, 100, 150, 200, 250, 300, 400, 500, 600, 900, 1200
KEY = ["fast", "slow", "signal", "ema"]
YEARS = 2023, 2024, 2025, 2026
WINDOWS = {"since_2023": (stamp(2023, 1, 1), None), "2019_2022": (stamp(2019, 1, 1), stamp(2023, 1, 1)),
           "2023_2024": (stamp(2023, 1, 1), stamp(2025, 1, 1)), "2025_2026": (stamp(2025, 1, 1), None),
           **{f"year_{y}": (stamp(y, 1, 1), stamp(y + 1, 1, 1) if y < YEARS[-1] else None) for y in YEARS},
           **{f"before_{y}": (stamp(2019, 1, 1), stamp(y, 1, 1)) for y in YEARS},
           **{f"two_before_{y}": (stamp(y - 2, 1, 1), stamp(y, 1, 1)) for y in YEARS}}


def _start():
    _pair.m = load()
    _pair.averages = {e: ema(_pair.m.signal, e) for e in EMAS if e}


def _pair(spans):
    m, out = _pair.m, []
    for period in PERIODS:
        for e in EMAS:
            side = decide(m, (*spans, period, e), _pair.averages)
            row = dict(zip(KEY, (*spans, period, e)))
            for name, (start, stop) in WINDOWS.items():
                q = metrics(m, run(m, side, start, stop), start)
                row |= {f"{k}|{name}": q[f] for k, f in (("return", "return_pct"), ("drawdown", "max_dd_pct"), ("calmar", "calmar"), ("wait", "longest_wait_days"))}
            for name in ("since_2023", "2019_2022"):
                start, stop = WINDOWS[name]
                row[f"fixed|{name}"] = 100 * (run(m, side, start, stop, cap=1).equity[-1] - 1)
            out.append(row)
    return out


def grid():
    pairs = [(f, s) for f in FASTS for s in SLOWS if s >= 1.5 * f]
    with ProcessPoolExecutor(initializer=_start) as pool:
        return pd.DataFrame([row for rows in pool.map(_pair, pairs) for row in rows]).set_index(KEY)


def score(g, window):
    """Average percentile rank of a high Calmar ratio and a short longest wait for a new high."""
    return (g[f"calmar|{window}"].rank(pct=True) + (-g[f"wait|{window}"]).rank(pct=True)) / 2


def choose(g, window="since_2023"):
    """Settings no other beats on both goals, and of those the one whose neighbours score best."""
    calmar, wait, points = g[f"calmar|{window}"], g[f"wait|{window}"], score(g, window)
    front = [k for k in g.index if not ((calmar >= calmar[k]) & (wait <= wait[k]) & ((calmar > calmar[k]) | (wait < wait[k]))).any()]
    place = np.column_stack([np.searchsorted(axis, g.index.get_level_values(i)) for i, axis in enumerate((FASTS, SLOWS, PERIODS, EMAS))])
    near = pd.Series([points[(abs(place - place[g.index.get_loc(k)]) <= 1).all(1)].mean() for k in front], index=front)
    return front, near.idxmax()


def walk(g):
    """Each year, trade what looked best on earlier data only, in a fresh account."""
    rows = []
    for history in ("before", "two_before"):
        for goal in ("calmar", "both"):
            for y in YEARS:
                points = g[f"calmar|{history}_{y}"] if goal == "calmar" else score(g, f"{history}_{y}")
                pick = points.idxmax()
                rows.append(dict(history=history, goal=goal, year=y, setting="/".join(map(str, pick)), return_pct=g[f"return|year_{y}"][pick],
                                 max_dd_pct=g[f"drawdown|year_{y}"][pick], top50_median_return_pct=g[f"return|year_{y}"][points.nlargest(50).index].median()))
    for name, pick in (("yours", (*FAST, EMA)), ("slow", (*SLOW, EMA))):
        rows += [dict(history=name, goal="", year=y, setting="/".join(map(str, pick)), return_pct=g[f"return|year_{y}"][pick],
                      max_dd_pct=g[f"drawdown|year_{y}"][pick]) for y in YEARS]
    return pd.DataFrame(rows)


def shuffled(trades, trials=4000, seed=1):
    """The same trades in random order: total return and drawdown at trade closes, in percent."""
    unit, draw = trades["pnl"] / trades["size"], np.random.default_rng(seed)
    out = []
    for _ in range(trials):
        x = draw.permutation(unit)
        equity = np.concatenate(([1.], 1 + np.cumsum(BASE * multiples(x, CAP) * x)))
        out.append((100 * (equity[-1] - 1), 100 * (equity / np.maximum.accumulate(equity) - 1).min()))
    return np.array(out)


def main():
    m, g = load(), grid()
    front, best = choose(g)
    calmest, quickest = (tuple(map(int, k)) for k in (g["calmar|since_2023"].idxmax(), g["wait|since_2023"].idxmin()))
    named = {"yours": (*FAST, EMA), "slow": (*SLOW, EMA), "highest Calmar": calmest, "balanced": best, "shortest wait": quickest}
    rows = []
    for name, setting in named.items():
        side = decide(m, setting)
        for window in ("since_2023", "2019_2022"):
            start, stop = WINDOWS[window]
            tests = [(cap, COST, 1) for cap in (4, 2, 1)] + [(cap, cost, lag) for cap in (4, 1) for cost, lag in ((5, 1), (10, 1), (COST, 2), (COST, 3))]
            rows += [dict(name=name, setting="/".join(map(str, setting)), window=window, cap=cap, cost_bp=cost, candles_late=lag - 1,
                          **metrics(m, run(m, side, start, stop, cap, cost, lag), start)) for cap, cost, lag in tests]
    pd.DataFrame(rows).to_csv("results/h4_filter.csv", index=False, float_format="%.4f", lineterminator="\n")
    keep = [c for c in g if c.split("|")[1] in ("since_2023", "2019_2022", "2023_2024", "2025_2026")]
    g[keep].rename(columns=lambda c: c.replace("|", "_")).to_csv("results/h4_filter_grid.csv", float_format="%.2f", lineterminator="\n")
    walk(g).to_csv("results/h4_filter_walk.csv", index=False, float_format="%.2f", lineterminator="\n")

    with open(portfolio.DATA) as stream:
        table = list(csv.DictReader(stream))
    series = {n: {r["month"]: float(r[n]) for r in table if r[n]} for n in table[0] if n != "month"}
    side, own = decide(m, named["yours"]), {}
    for name, cap in (("fixed", 1), ("martingale", CAP)):
        own[name] = month_ends(m, run(m, side, stamp(2019, 1, 1), cap=cap), stamp(2019, 1, 1))
    begin, stop = WINDOWS["2019_2022"]
    days = np.arange(np.datetime64("2019-01-01"), np.datetime64("2023-01-01"))
    ends = np.searchsorted(m.time[np.searchsorted(m.time, begin):np.searchsorted(m.time, stop)], days + np.timedelta64(1, "D")) - 1
    early = [run(m, side, begin, stop, cap).equity[ends] for cap in (CAP, 1)]
    pd.DataFrame(dict(date=days, martingale_btc=early[0], fixed_btc=early[1])).to_csv("results/h4_filter_early.csv", index=False, float_format="%.6f", lineterminator="\n")
    rows = []
    for name, other in series.items():
        (fixed, months), (martingale, _) = (portfolio.correlation(own[k], other) for k in ("fixed", "martingale"))
        rows.append(dict(strategy=name, months=months, fixed=fixed, martingale=martingale))
    pd.DataFrame(rows).to_csv("results/h4_filter_correlation.csv", index=False, float_format="%.4f", lineterminator="\n")
    rows = []
    for first in ("2019-01", "2022-01"):
        months = [r["month"] for r in table if r["month"] >= first]
        full = [x for x in series.values() if sum(k in x for k in months) >= len(months) - 1]
        for name, parts in (("others only", full), ("with fixed", [*full, own["fixed"]]), ("with martingale", [*full, own["martingale"]]),
                            ("fixed alone", [own["fixed"]]), ("martingale alone", [own["martingale"]])):
            for money, method in (("rebalanced", portfolio.mix), ("never moved", portfolio.untouched)):
                if len(parts) > 1 or money == "rebalanced":
                    rows.append(dict(start=first, portfolio=name, money=money, strategies=len(parts), **portfolio.account(method(parts, months)),
                                     worst_month_effect_pct=100 * min(parts[-1][k] for k in months) / len(parts)))
    pd.DataFrame(rows).to_csv("results/h4_filter_portfolio.csv", index=False, float_format="%.4f", lineterminator="\n")

    facts, start = [], stamp(2023, 1, 1)
    others = pd.read_csv("data/site_monthly.csv", index_col="month")
    daily = pd.read_csv("live/equity.csv", parse_dates=["date"]).set_index("date")["fixed_btc"].resample("ME").last().diff()
    daily.index = daily.index.strftime("%Y-%m")
    for name in ("yours", "slow"):
        side = decide(m, named[name])
        full = run(m, side, start)
        t = full.trades
        if name == "yours":
            pd.DataFrame(t).to_csv("results/h4_filter_trades.csv", index=False, float_format="%.6f", lineterminator="\n")
        luck = shuffled(t)
        average = float(t["size"].mean())
        flat = metrics(m, run(m, side, start, cap=1, base=average), start)
        months = pd.Series(month_ends(m, run(m, side, stamp(2019, 1, 1)), stamp(2019, 1, 1)))
        facts += [(name, "shuffled return, 5% of orders below", np.percentile(luck[:, 0], 5)), (name, "shuffled return, median", np.median(luck[:, 0])),
                  (name, "shuffled return, 5% of orders above", np.percentile(luck[:, 0], 95)), (name, "shuffled drawdown at trade closes, median", np.median(luck[:, 1])),
                  (name, "average size, % of initial equity", 100 * average), (name, "constant average size: return", flat["return_pct"]),
                  (name, "constant average size: drawdown", flat["max_dd_pct"]), (name, "best trade, BTC", t["pnl"].max()),
                  (name, "average correlation with the other strategies", others.apply(months.corr).mean()),
                  (name, "correlation with the published daily rule", months[:"2026-11"].corr(daily[:"2026-11"]))]
        facts += [(name, f"trades at {int(100 * z)}%: {what}", v) for z in (.25, .5, 1.) for k in [t["size"] == z]
                  for what, v in (("number", int(k.sum())), ("BTC", float(t["pnl"][k].sum())))]
    a, b = g["calmar|2023_2024"].rank(), g["calmar|2025_2026"].rank()
    base = g.loc[named["yours"]]
    facts += [("grid", "settings", len(g)), ("grid", "profitable since 2023, %", 100 * (g["return|since_2023"] > 0).mean()),
              ("grid", "median Calmar since 2023", g["calmar|since_2023"].median()), ("grid", "rank correlation of Calmar, 2023-24 with 2025-26", a.corr(b)),
              ("grid", "rank correlation of Calmar, 2019-22 with since 2023", g["calmar|2019_2022"].rank().corr(g["calmar|since_2023"].rank())),
              ("grid", "settings better than yours on both goals", int(((g["calmar|since_2023"] > base["calmar|since_2023"]) & (g["wait|since_2023"] < base["wait|since_2023"])).sum())),
              ("grid", "Calmar rank of yours", int((g["calmar|since_2023"] > base["calmar|since_2023"]).sum()) + 1)]
    pd.DataFrame(facts, columns=["about", "fact", "value"]).to_csv("results/h4_filter_facts.csv", index=False, float_format="%.4f", lineterminator="\n")
    print(named, "\nunbeaten:", front)


if __name__ == "__main__":
    main()
