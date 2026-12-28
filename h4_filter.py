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

h4_filter_study.py optimizes the settings, h4_filter_audit.py attacks the result, live_book.py runs it.
"""
import csv
from collections import namedtuple
from datetime import UTC, datetime
from functools import lru_cache

import numpy as np

import h4
import live_data

BASE, CAP, COST, ASSUMED = .25, 4, 3, .05
PERP = datetime(2023, 6, 1, tzinfo=UTC)
FAST, SLOW, EMA = (12, 26, 9), (72, 156, 54), 300
Market = namedtuple("Market", "time close signal funding assumed open")
Result = namedtuple("Result", "equity trades")


def stamp(*day):
    return np.datetime64(datetime(*day), "s")


@lru_cache(1)
def sample():
    """The study's fixed candles, through 17 December 2026."""
    return [(b.day, b.spot_open, b.spot_close, b.perp_open, b.perp_close, b.funding_open) for b in h4.load()]


def load(live=None):
    """One series of candles, with live/bars.csv after the study's. funding is BTC per ETH paid by longs at the candle's open."""
    with open("data/ethbtc_early.csv") as stream:
        net = {r["day"]: (float(r["net_funding_midnight"]), float(r["net_funding_later"])) for r in csv.DictReader(stream) if r["net_funding_later"]}
    rows = sample() + [(datetime.fromisoformat(r["time"]), *(float(r[k]) for k in ("spot_open", "spot_close", "perp_open", "perp_close", "funding_open")))
             for r in (live_data.read(live_data.BARS) if live is None else live)]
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


def decide(m, setting, averages=None):
    *macd, span = setting
    average = None if not span else averages[span] if averages else ema(m.signal, span)
    return sides(signal_line(m.signal, *macd), m.signal, average)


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


def month_ends(m, result, start):
    i0 = np.searchsorted(m.time, start)
    months = m.time[i0:].astype("datetime64[M]")
    last = np.flatnonzero(np.append(months[1:] != months[:-1], True))
    values = np.concatenate(([1.], result.equity[last]))
    return {str(months[i]): b - a for i, a, b in zip(last, values, values[1:])}
