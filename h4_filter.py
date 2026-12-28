"""Four-hour MACD signal line with an EMA filter and a capped martingale.

  long    signal line above zero and close above the EMA
  short   signal line below zero and close below the EMA
  flat    the two disagree

Decided on a completed four-hour candle, traded at the next open. No stop, no target.
Size is 25% of initial equity, doubled after each losing trade up to 100%, back to 25%
after a profitable one. Longs and shorts share the sequence. 3 bp per fill plus funding.

The ETHBTC perpetual starts on 1 June 2023. Before that, trades use spot prices and the
ETHUSDT minus BTCUSDT perpetual funding (data/ethbtc_early.csv). 2019 has no funding
files, so 5% a year is charged to either side. Indicators always use spot closes.

A trade's sign does not depend on its size, so the losing streaks, and with them every
size, follow from the unit results. That makes a run cheap enough for a full grid.
"""
import csv
from collections import namedtuple
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime

import numpy as np
import pandas as pd

import h4
import live_data

BASE, CAP, COST, ASSUMED = .25, 4, 3, .05
PERP = datetime(2023, 6, 1, tzinfo=UTC)
FAST, SLOW, EMA = (12, 26, 9), (72, 156, 54), 300
# Settings tried: fast, slow and signal periods with slow at least 1.5 times fast, and the filter (0 is off).
FASTS = 6, 8, 10, 12, 16, 20, 24, 30, 36, 48, 60, 72
SLOWS = 18, 21, 26, 32, 39, 52, 65, 78, 104, 130, 156, 208
PERIODS = 5, 7, 9, 12, 18, 27, 36, 54
EMAS = 0, 100, 150, 200, 250, 300, 400, 500, 600, 900, 1200
KEY = ["fast", "slow", "signal", "ema"]
YEARS = 2023, 2024, 2025, 2026
Market = namedtuple("Market", "time close signal funding assumed open")
Result = namedtuple("Result", "equity trades")


def stamp(*day):
    return np.datetime64(datetime(*day), "s")


def load():
    """One series of candles. funding is BTC per ETH paid by longs at the candle's open."""
    with open("data/ethbtc_early.csv") as stream:
        net = {r["day"]: (float(r["net_funding_midnight"]), float(r["net_funding_later"])) for r in csv.DictReader(stream) if r["net_funding_later"]}
    rows = [(b.day, b.spot_open, b.spot_close, b.perp_open, b.perp_close, b.funding_open) for b in h4.load()]
    rows += [(datetime.fromisoformat(r["time"]), *(float(r[k]) for k in ("spot_open", "spot_close", "perp_open", "perp_close", "funding_open")))
             for r in live_data.read(live_data.BARS)]
    out, before, owed = [], None, 0.
    for t, spot_open, spot_close, perp_open, perp_close, funding in rows:
        assumed = 0.
        if t >= PERP:
            out.append((t, perp_open, perp_close, spot_close, funding, 0.))
        else:
            known = net.get(f"{t:%Y-%m-%d}")
            if known and before:
                same = before.date() == t.date()
                owed += 0. if same else known[0]
                # The daily file sums the 08:00 and 16:00 payments. A candle lost to an outage passes its payment on.
                owed += known[1] / 2 * sum((before.hour if same else 0) < h <= t.hour for h in (8, 16))
            elif before:
                assumed = spot_open * ASSUMED / 365.25 * (t - before).total_seconds() / 86400
            out.append((t, spot_open, spot_close, spot_close, owed * spot_open, assumed))
            owed = 0.
        before = t
    time, op, close, signal, paid, assumed = zip(*out)
    return Market(np.array([t.replace(tzinfo=None) for t in time], "datetime64[s]"), *(np.array(x) for x in (close, signal, paid, assumed, op)))


def ema(values, span):
    k, out, last = 2 / (span + 1), np.empty(len(values)), values[0]
    for i, v in enumerate(values.tolist()):
        last += k * (v - last)
        out[i] = last
    return out


def signal_line(close, fast, slow, period):
    line, k, last = ema(close, fast) - ema(close, slow), 2 / (period + 1), 0.
    out = np.empty(len(line))
    for i, v in enumerate(line.tolist()):
        last += k * (v - last)
        out[i] = last
    return out


def sides(line, close, average=None):
    """Position decided at each close. Without an average the filter is off."""
    side = np.sign(line).astype(int)
    return side if average is None else np.where(side == np.sign(close - average), side, 0)


def multiples(pnl, cap):
    """1, 2, 4 ... after consecutive losses, back to 1 after a profit."""
    out, now = np.ones(len(pnl)), 1
    for i, x in enumerate(pnl.tolist()):
        out[i] = now
        now = min(cap, now * 2) if x < 0 else 1 if x > 0 else now
    return out


def run(m, decided, start, stop=None, cap=CAP, cost_bp=COST, lag=1, base=BASE):
    """Account of 1 BTC from start. An open position is marked at the last close, exit fee not yet due."""
    i0, i1 = np.searchsorted(m.time, start), np.searchsorted(m.time, stop) if stop else len(m.time)
    op, close = m.open[i0:i1], m.close[i0:i1]
    paid, assumed = np.cumsum(m.funding[i0:i1]), np.cumsum(m.assumed[i0:i1])
    held, n, fee = decided[i0 - lag:i1 - lag], i1 - i0, cost_bp / 10000
    edges = np.flatnonzero(np.diff(held, prepend=0) != 0)
    ends = np.append(edges[1:], n)
    keep = held[edges] != 0
    a, b = edges[keep], ends[keep]
    equity = np.ones(n)
    if not len(a):
        return Result(equity, None)
    side, entry = held[a], op[a]
    qty = side / entry  # for 1 BTC of notional
    is_open = b == n
    last = np.minimum(b, n - 1)
    out = np.where(is_open, close[-1], op[last])
    carry = -qty * (paid[last] - paid[a]) - abs(qty) * (assumed[last] - assumed[a])
    fees = fee * abs(qty) * (entry + np.where(is_open, 0, out))
    unit = qty * (out - entry) + carry - fees
    size = base * multiples(unit, cap)
    pnl = size * unit
    booked = np.concatenate(([0.], np.cumsum(np.where(is_open, 0, pnl))))
    trade = np.searchsorted(a, np.arange(n), "right") - 1
    inside = (trade >= 0) & (np.arange(n) < b[trade])
    done = np.where(inside, trade, trade + 1)
    equity += booked[done]
    k, t = trade[inside], np.flatnonzero(inside)
    equity[t] += size[k] * (qty[k] * (close[t] - entry[k]) - qty[k] * (paid[t] - paid[a[k]]) - abs(qty[k]) * (assumed[t] - assumed[a[k]]) - fee)
    time = m.time[i0:i1]
    return Result(equity, dict(opened=time[a], closed=time[last], open=is_open, side=side, size=size, entry=entry, exit=out,
                               pnl=pnl, carry=size * carry, fees=size * fees))


def metrics(m, result, start, stop=None):
    """Closing equity every four hours, with the opening 1 BTC as the first high."""
    i0 = np.searchsorted(m.time, start)
    end = m.time[i0:i0 + len(result.equity)] + np.timedelta64(4, "h")
    values, times = np.concatenate(([1.], result.equity)), np.concatenate(([m.time[i0]], end))
    high = np.maximum.accumulate(values)
    fall = values / high - 1
    years, last = float((times[-1] - times[0]) / np.timedelta64(1, "s")) / 86400 / 365.25, values[-1]
    at_high = np.flatnonzero(values >= high)
    gaps = np.diff(np.append(at_high, len(values) - 1))
    waits = (times[np.append(at_high[1:], len(values) - 1)] - times[at_high]) / np.timedelta64(1, "D")
    deep = [w for i, w, g in zip(at_high, waits, gaps) if g > 1 and fall[i:i + g + 1].min() <= -.05]
    dd = -fall.min()
    cagr = last ** (1 / years) - 1 if values.min() > 0 else -1.
    t = result.trades
    done = ~t["open"] if t else np.array([], bool)
    streak = longest = 0
    for x in t["pnl"][done].tolist() if t else ():
        streak = streak + 1 if x < 0 else 0
        longest = max(longest, streak)
    return dict(return_pct=100 * (last - 1), cagr_pct=100 * cagr, max_dd_pct=-100 * dd, calmar=cagr / dd if dd else 0.,
                longest_wait_days=float(waits.max()), waiting_now_days=float(waits[-1]) if at_high[-1] < len(values) - 1 else 0.,
                mean_wait_days=float(np.mean(deep)) if deep else 0., falls_of_5pct=len(deep), below_high_pct=100 * float(np.mean(values < high)),
                drawdown_now_pct=100 * fall[-1], trades=int(done.sum()), win_pct=100 * float(np.mean(t["pnl"][done] > 0)) if done.any() else 0.,
                losing_streak=longest, avg_size_pct=100 * float(np.mean(t["size"])) if t else 0., fees_btc=float(t["fees"].sum()) if t else 0.,
                carry_btc=float(t["carry"].sum()) if t else 0.)


WINDOWS = {"since_2023": (stamp(2023, 1, 1), None), "2019_2022": (stamp(2019, 1, 1), stamp(2023, 1, 1)),
           "2023_2024": (stamp(2023, 1, 1), stamp(2025, 1, 1)), "2025_2026": (stamp(2025, 1, 1), None),
           **{f"year_{y}": (stamp(y, 1, 1), stamp(y + 1, 1, 1) if y < YEARS[-1] else None) for y in YEARS},
           **{f"before_{y}": (stamp(2019, 1, 1), stamp(y, 1, 1)) for y in YEARS},
           **{f"two_before_{y}": (stamp(y - 2, 1, 1), stamp(y, 1, 1)) for y in YEARS}}


def decide(m, setting, averages=None):
    *macd, span = setting
    average = None if not span else averages[span] if averages else ema(m.signal, span)
    return sides(signal_line(m.signal, *macd), m.signal, average)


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


def month_ends(m, result, start):
    i0 = np.searchsorted(m.time, start)
    months = m.time[i0:].astype("datetime64[M]")
    last = np.flatnonzero(np.append(months[1:] != months[:-1], True))
    values = np.concatenate(([1.], result.equity[last]))
    return {str(months[i]): b - a for i, a, b in zip(last, values, values[1:])}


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
