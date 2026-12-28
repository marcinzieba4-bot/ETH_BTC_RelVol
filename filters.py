"""Chronological comparison of ETHBTC candle intervals and MACD confirmation rules."""
import csv
from dataclasses import replace
from datetime import date, datetime, timedelta, UTC
from math import isfinite
from statistics import median
from typing import NamedTuple

import calmar
import cta
import d1_update
import filter_data
import filter_opening
import h4
from cta_data import DAY, PERP_START
from research import OUT, write
from sizing import SIGNAL_CASES

FIRST = date(2019, 1, 1)
CUT = date(2025, 1, 1)
STOP = d1_update.END + DAY
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
CLOCKS = {
    # Hours per candle, MACD fast, slow, signal periods.
    "H4": (4, 12, 26, 9), "H8": (8, 12, 26, 9), "H12": (12, 12, 26, 9),
    "D1": (24, 12, 26, 9), "D2": (48, 12, 26, 9),
    "H4_slow": (4, 72, 156, 54), "H8_slow": (8, 36, 78, 27), "H12_slow": (12, 24, 52, 18)
}
FILTERS = ("plain", "confirm", "slope", "ema50", "strong_close", "breakout", "atr")
BASELINE = ("D1", "plain")
SLOW = ("H4_slow", "plain")
SIZING = {name: (cap, move) for name, cap, move in SIGNAL_CASES}


class Candle(NamedTuple):
    end: datetime
    op: float
    high: float
    low: float
    close: float


def load():
    bars, _ = d1_update.load()
    candles = []
    with filter_data.DATA.open() as stream:
        for b, r in zip(bars, csv.DictReader(stream), strict=True):
            high, low = float(r["high"]), float(r["low"])
            if (datetime.fromisoformat(r["time"]) != b.day or not isfinite(high) or
                    not 0 < low <= min(b.spot_open, b.spot_close) <= max(b.spot_open, b.spot_close) <= high):
                raise ValueError(f"Unmatched H4 candle at {b.day}")
            candles.append(Candle(b.day+h4.STEP, b.spot_open, high, low, b.spot_close))
    return bars, candles


def aggregate(candles, hours, offset=0):
    """UTC buckets. Never release a signal before its scheduled end."""
    if hours < 4 or hours % 4 or not 0 <= offset < hours or offset % 4:
        raise ValueError("Unsupported H4 aggregation")
    anchor = EPOCH + timedelta(hours=offset)
    length = timedelta(hours=hours)
    block = None
    for c in candles:
        end = anchor + ((c.end-h4.STEP-anchor)//length + 1)*length
        if not block or end != block.end:
            if block:
                yield block
            block = Candle(end, c.op, c.high, c.low, c.close)
        else:
            block = Candle(end, block.op, max(block.high, c.high), min(block.low, c.low), c.close)
    if block and block.end <= candles[-1].end:
        yield block


def signals(candles, clock, offset=0, trend_days=50, macd=None):
    """An entry confirmation expires when the underlying MACD sign changes."""
    hours, fast, slow, period = CLOCKS[clock]
    if macd is not None:
        fast, slow, period = macd
    data = list(aggregate(candles, hours, offset))
    lines = {k: {} for k in FILTERS}
    f = s = trend = prev_close = data[0].close
    line = atr = prior_sign = 0
    entered = {"strong_close": 0, "breakout": 0}
    for i, c in enumerate(data):
        f += 2/(fast+1)*(c.close-f)
        s += 2/(slow+1)*(c.close-s)
        previous = line
        line += 2/(period+1)*(f-s-line)
        side = cta.target("two_sided", line)
        trend += 2/(trend_days*24/hours+1)*(c.close-trend)
        tr = max(c.high, prev_close)-min(c.low, prev_close)
        atr = tr if not i else atr+(tr-atr)/14
        strong = (side*(c.close-c.op) > 0 and
                  side*(2*c.close-c.high-c.low) >= .5*(c.high-c.low))
        prior = data[max(i-10, 0):i]
        breaks = (i >= 10 and (c.close > max(p.high for p in prior) if side > 0
                              else c.close < min(p.low for p in prior)))
        for key, confirm in (("strong_close", strong), ("breakout", breaks)):
            if entered[key] != side:
                entered[key] = side if confirm else 0
        # The simulator indexes each direction by the last H4 bar in the bucket.
        mark = c.end - h4.STEP
        checks = dict(plain=True, confirm=side == prior_sign, slope=side*(line-previous)>0,
                      ema50=side*(c.close-trend)>0, atr=abs(line) >= atr/4)
        for key, ok in checks.items():
            lines[key][mark] = side if ok else 0
        for key, position in entered.items():
            lines[key][mark] = position
        prev_close, prior_sign = c.close, side
    # Carry only completed decisions forward over the intervening H4 opens.
    prior = {}
    decision = None
    it = iter(lines["plain"])
    upcoming = next(it, None)
    for c in candles:
        now = c.end-h4.STEP
        while upcoming is not None and upcoming+h4.STEP <= now:
            decision, upcoming = upcoming, next(it, None)
        if decision is not None:
            prior[now] = decision
    return {name: (line, prior) for name, line in lines.items()}


def sample(bars, start, stop):
    lo, hi = h4.midnight(start), h4.midnight(stop)
    return [b for b in bars if lo <= b.day < hi]


def replay(bars, signal, market="perp", sizing="fixed", cost=3, lag=0):
    """Account starts flat, with the most recent completed direction available."""
    cap, move = SIZING[sizing]
    line, prior = signal
    if lag:
        # A delay applies to every order, including decisions made before the start.
        prior = {b.day: prior[b.day-lag*h4.STEP] for b in bars}
    trades, path = h4.replay(bars, (line, prior), cap, move, cost, market, bars[0].day)
    perf = calmar.performance([1.] + [r["equity"] for r in path],
                              (bars[-1].day+h4.STEP-bars[0].day)/DAY)
    timing, episodes = h4.account_recovery(path)
    stats = cta.stats(trades, path)
    worst = max(episodes, key=lambda x: x["days"], default={})
    result = dict(high_at=worst.get("peak_time"), recovered_at=worst.get("recovered_at"),
                  start=bars[0].day.date(), end=bars[-1].day.date(), market=market,
                  sizing=sizing, cost_bp=cost, lag_h=4*lag, **perf, **timing,
                  return_pct=stats["return_pct"], trades=len(trades), wins=sum(t["pnl"]>0 for t in trades),
                  active_pct=100*stats["active_days"]/len(path), avg_notional=stats["avg_exposure"],
                  fees_btc=stats["fees"], carry_btc=stats["carry"],
                  longest_losing_run=stats["longest_losing_run"], ex_best_two_pct=100*sum(
                      sorted(t["pnl"] for t in trades)[:-2]))
    return result, trades, path, episodes


def rank(rows):
    """Equal weight to Calmar and time underwater in each pre-2025 block."""
    for r in rows:
        r["score"] = 0.
    for block in ("spot", "perp"):
        for metric, sign in (("calmar", -1), ("longest_drawdown_days", 1)):
            key = block+"_"+metric
            values = [sign*r[key] for r in rows]
            for r, value in zip(rows, values):
                r["score"] += (1+sum(x<value for x in values)+(values.count(value)-1)/2)/4
    rows.sort(key=lambda r: (r["score"], r["clock"], r["rule"]))


def select(bars, candles):
    # This function gets no candles beyond the selection cutoff.
    train = {m: sample(bars, start, stop) for m, start, stop in (
        ("spot", FIRST, PERP_START), ("perp", PERP_START, CUT))}
    before = [c for c in candles if c.end <= h4.midnight(CUT)]
    rows = []
    for clock in CLOCKS:
        for rule, signal in signals(before, clock).items():
            row = dict(clock=clock, rule=rule)
            for block, data in train.items():
                metrics = replay(data, signal, market=block)[0]
                for k in ("calmar", "longest_drawdown_days", "return_pct", "max_dd_pct", "trades", "active_pct"):
                    row[block+"_"+k] = metrics[k]
            rows.append(row)
    rank(rows)
    return rows


def cross_section(bars, candles):
    """Keep the original fixed-size ranking separate from later sizing diagnostics."""
    intervals = {
        "perp": sample(bars, PERP_START, STOP),
        "later": sample(bars, CUT, STOP),
        "spot_2023": sample(bars, d1_update.START, STOP),
        "spot_all": sample(bars, FIRST, STOP),
        "perp_early": sample(bars, PERP_START, CUT),
        "perp_2026": sample(bars, date(2026, 1, 1), STOP),
    }
    # The daily benchmark, its filter, the tied early leaders and trend checks.
    shortlist = [BASELINE, SLOW, ("D1", "ema50"), ("H4", "plain"), ("H4", "slope"),
                 ("H8", "slope"), ("H4", "ema50"), ("H8", "ema50"), ("H4_slow", "ema50")]
    selected, rows = {}, []
    for clock in CLOCKS:
        for rule, signal in signals(candles, clock).items():
            if (clock, rule) in shortlist:
                selected[clock, rule] = signal
            for tag, period in intervals.items():
                market = "spot" if tag.startswith("spot") else "perp"
                sizes = SIZING if (clock, rule) in shortlist else ("fixed",)
                for size in sizes:
                    r = replay(period, signal, market=market, sizing=size)[0]
                    rows.append(dict(clock=clock, rule=rule, sample=tag, **r))
    write("filters_comparison.csv", rows, digits=9)
    return selected


def monthly_starts():
    months = []
    m = PERP_START
    while m.replace(year=m.year+2) <= STOP:
        months.append(m)
        m = m.replace(year=m.year+(m.month == 12), month=m.month % 12+1)
    return months


def start_tests(bars, selected):
    """Fresh, fixed-length accounts, including open drawdowns at cutoff."""
    summary, runs = [], []
    windows = [sample(bars, start, start.replace(year=start.year+2)) for start in monthly_starts()]
    for size in ("fixed", "double2", "double4"):
        refs = [replay(data, selected[BASELINE], sizing=size)[0] for data in windows]
        for (clock, rule), signal in selected.items():
            group = []
            for data, bench in zip(windows, refs):
                result = replay(data, signal, sizing=size)[0]
                r = dict(clock=clock, rule=rule, **result,
                         better_calmar=int(result["calmar"] > bench["calmar"]),
                         faster=int(result["longest_drawdown_days"] < bench["longest_drawdown_days"]))
                group.append(r)
            runs.extend(group)
            summary.append(dict(clock=clock, rule=rule, sizing=size, n=len(group),
                                calmar_wins=sum(r["better_calmar"] for r in group),
                                faster=sum(r["faster"] for r in group),
                                both=sum(r["better_calmar"]*r["faster"] for r in group),
                                median_calmar=median(r["calmar"] for r in group),
                                min_calmar=min(r["calmar"] for r in group),
                                median_longest_days=median(r["longest_drawdown_days"] for r in group),
                                worst_dd_pct=min(r["max_dd_pct"] for r in group)))
    write("filters_starts.csv", runs, digits=9)
    write("filters_starts_summary.csv", summary, digits=9)


def nearby(bars, candles):
    """Follow-up perturbations. Never feed their performance into select()."""
    rows = []
    for clock in ("H4", "D1", "H4_slow"):
        hours, *center = CLOCKS[clock]
        for days in (40, 50, 60):
            for periods in ((10, 22, 7), (12, 26, 9), (14, 30, 11)):
                macd = tuple(x*(6 if clock == "H4_slow" else 1) for x in periods)
                offsets = range(0, hours, 4) if days == 50 and macd == tuple(center) else (0,)
                for offset in offsets:
                    sig = signals(candles, clock, offset, days, macd)["ema50"]
                    for size in ("fixed", "double4"):
                        r = replay(bars, sig, sizing=size)[0]
                        rows.append(dict(clock=clock, ema_days=days, fast=macd[0], slow=macd[1],
                                         period=macd[2], offset_h=offset, **r))
    write("filters_nearby.csv", rows, digits=9)


def opening_windows(bars):
    """First traded 15m interval of each H4 bar. Never used to form signals."""
    windows, prices = {}, []
    with filter_opening.DATA.open() as stream:
        for b, r in zip(bars, csv.DictReader(stream), strict=True):
            eth, btc = float(r["volume_eth"]), float(r["volume_btc"])
            delay = int(r["delay_min"])
            if (datetime.fromisoformat(r["time"]) != b.day or min(eth, btc) <= 0
                    or delay not in range(0, 240, 15)):
                raise ValueError(f"Bad execution data for {b.day}")
            windows[b.day] = dict(volume_eth=eth, delay_min=delay, vwap=btc/eth)
            prices.append(replace(b, perp_open=btc/eth))
    return windows, prices


def orders(trades, windows):
    """Absolute turnover including both sides of each reversal, excluding end mark."""
    net = {}
    for t in trades:
        net[t["entry_day"]] = net.get(t["entry_day"], 0.) + t["qty"]
        if t["exit_at"] == "open":
            net[t["exit_day"]] = net.get(t["exit_day"], 0.) - t["qty"]
    for when, qty in sorted(net.items()):
        w = windows[when]
        yield dict(time=when, order_eth=qty, **w, participation_pct=100*abs(qty)/w["volume_eth"])


def execution_tests(bars, selected):
    windows, vwap = opening_windows(bars)
    rows, orderlog, ledger, year_stats = [], [], [], []
    for (clock, rule), signal in selected.items():
        key = dict(clock=clock, rule=rule)
        for size in SIZING:
            for fill, cost, lag in (("open", 3, 0), ("open", 7, 0), ("open", 10, 0),
                                    ("open", 3, 1), ("vwap", 3, 0), ("vwap", 10, 0)):
                data = vwap if fill == "vwap" else bars
                stats, trades, path, _ = replay(data, signal, sizing=size, cost=cost, lag=lag)
                requests = list(orders(trades, windows))
                portions = [o["participation_pct"] for o in requests]
                rows.append(dict(**key, fill=fill, **stats, orders=len(requests),
                                 delayed_prints=sum(o["delay_min"]>0 for o in requests),
                                 median_participation_pct=median(portions),
                                 above_10pct=sum(p>10 for p in portions),
                                 above_100pct=sum(p>100 for p in portions)))
                if size != "double4" or cost != 3 or lag:
                    continue
                orderlog.extend(dict(**key, fill=fill, **o) for o in requests)
                if fill != "open":
                    continue
                # Direction comes from completed candles, including at a fresh start.
                for t in trades:
                    ledger.append(dict(**key, entry=t["entry_day"], signal_close=t["signal_day"]+h4.STEP,
                                       entry_price=t["price"], exit=t["exit_day"]+(h4.STEP if
                                       t["exit_at"]=="close" else timedelta()), exit_at=t["exit_at"],
                                       exit_price=t["exit_price"], qty_eth=t["qty"], notional_btc=t["notional"],
                                       carry_btc=t["carry"], costs_btc=t["fees"], net_btc=t["pnl"]))
                closes = {}
                for row in path:
                    closes[row["day"].year] = row["equity"]
                start = 1.
                for year, close in closes.items():
                    year_stats.append(dict(**key, year=year, return_pct=100*(close/start-1),
                                           pnl_btc=close-start, equity_btc=close))
                    start = close
    write("filters_execution.csv", rows, digits=9)
    write("filters_orders.csv", orderlog, digits=9)
    write("filters_trades.csv", ledger, digits=12)
    write("filters_annual.csv", year_stats, digits=9)


def run():
    OUT.mkdir(exist_ok=True)
    bars, candles = load()
    write("filters_selection.csv", select(bars, candles), digits=9)
    selected = cross_section(bars, candles)
    perp = sample(bars, PERP_START, STOP)
    start_tests(perp, selected)
    nearby(perp, candles)
    execution_tests(perp, selected)


if __name__ == "__main__":
    run()
