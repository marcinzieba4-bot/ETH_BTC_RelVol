"""Reprice filtered ETHBTC strategies with volume-limited fills in 15-minute bins."""
import csv
import gzip
from datetime import datetime, timedelta, UTC
from math import isclose, isfinite
from statistics import median

import calmar
import cta
import filter_opening
import filters
import h4
from cta_data import DAY
from research import OUT, write
from sizing import next_multiplier

STEP = timedelta(minutes=15)
CASES = [filters.BASELINE, ("D1", "ema50"), ("H4", "ema50"), ("H4_slow", "ema50")]


def tape(bars, source=filter_opening.TAPE):
    """Use only the volume printed once each interval is underway."""
    by_time = {}
    with gzip.open(source, "rt") as stream:
        reader = csv.DictReader(stream)
        for bar in bars:
            bins = []
            for i in range(16):
                row = next(reader)
                stamp = datetime.fromtimestamp(int(row["open_ms"])/1000, UTC)
                eth, btc = float(row["volume_eth"]), float(row["volume_btc"])
                if (stamp != bar.day+i*STEP or min(eth, btc) < 0 or bool(eth) != bool(btc)
                        or not isfinite(eth+btc)):
                    raise ValueError(f"Bad turnover at {stamp}")
                bins.append((eth, btc/eth if eth else None))
            by_time[bar.day] = bins
        if next(reader, None):
            raise ValueError("Unexpected trailing volume")
    return by_time


def simulate(bars, flow, signal, size="double4", rate=.1, cost=3):
    """Use the next interval's VWAP for each slice. No use of future volume in decisions."""
    if not 0 < rate <= 1 or cost < 0:
        raise ValueError("Invalid execution assumptions")
    cap, move = filters.SIZING[size]
    line, prior = signal
    fee = cost/10_000
    nav = mult = 1.
    pos = None
    trades, path = [], []

    def exit_slice(amt, price, when, final=False):
        nonlocal nav, mult, pos
        pos["qty"] -= amt
        pos["exited"] += amt*price
        pos["fees"] += amt*price*fee
        pos["exit_slices"] += 1
        if pos["qty"] <= 1e-12:
            pnl = pos["side"]*(pos["exited"]-pos["entered"])+pos["carry"]-pos["fees"]
            nav += pnl
            trades.append(dict(**pos, pnl=pnl, exit=when, terminal=final))
            mult = next_multiplier(mult, pnl, cta.BASE, cap, move)
            pos = None

    for b in bars:
        mark = prior[b.day]
        if mark+h4.STEP > b.day:
            raise ValueError("Signal candle has not closed")
        direction = line[mark]
        if pos:
            pos["carry"] -= pos["side"]*pos["qty"]*b.funding_open
            if direction != pos["side"] and pos["exit_order"] is None:
                pos["exit_order"] = b.day
        for i, (volume, price) in enumerate(flow[b.day]):
            if not volume:
                continue
            start = b.day+i*STEP
            available = rate*volume
            if pos and pos["exit_order"] is not None:
                exit_slice(min(pos["qty"], available), price, start+STEP)
                # A reversal can start only in the interval AFTER liquidation.
                continue
            if not pos:
                if not direction:
                    break
                pos = dict(decision_at=b.day, first_slice_start=start, side=direction, target=mult*cta.BASE,
                           entered=0., exited=0., fees=0., carry=0., qty=0., entry_slices=0,
                           exit_slices=0, filled_at=None, exit_order=None)
            if pos["filled_at"] is not None:
                break
            value = min(pos["target"]-pos["entered"], available*price)
            pos["qty"] += value/price
            pos["entered"] += value
            pos["fees"] += fee*value
            pos["entry_slices"] += 1
            if pos["target"]-pos["entered"] < 1e-12:
                pos["filled_at"] = start+STEP
        if pos and b is bars[-1]:
            # Final accounting close only, not a liquidity-tested order.
            exit_slice(pos["qty"], b.perp_close, b.day+h4.STEP, final=True)
        equity = nav
        if pos:
            equity += (pos["side"]*(pos["qty"]*b.perp_close + pos["exited"]-pos["entered"])
                       + pos["carry"]-pos["fees"])
        path.append(dict(day=b.day, equity=equity))
    if not isclose(nav, 1+sum(t["pnl"] for t in trades), abs_tol=1e-10):
        raise ArithmeticError("Unreconciled cash balance")
    return trades, path


def equal_split(perp, candles, flow):
    """Two equal accounts, with half the base and half the turnover budget each."""
    signals = [filters.signals(candles, clock)["ema50"] for clock in ("H4", "H4_slow")]
    rows = []
    windows = [(filters.PERP_START, filters.STOP), (filters.CUT, filters.STOP)]
    windows.extend((start, start.replace(year=start.year+2)) for start in filters.monthly_starts())
    for start, stop in windows:
        period = filters.sample(perp, start, stop)
        for rate in ((.01, .05, .1) if stop == filters.STOP else (.1,)):
            for cost in ((3, 10) if stop == filters.STOP else (3,)):
                # Both executions are linear in capital when participation is scaled
                # by the same fraction. Each strategy keeps its own sizing state.
                a, b = [simulate(period, flow, s, "double4", rate, cost)[1] for s in signals]
                path = [dict(day=x["day"], equity=(x["equity"]+y["equity"])/2)
                        for x, y in zip(a, b, strict=True)]
                perf = calmar.performance([1]+[x["equity"] for x in path], (stop-start).days)
                timing, _ = h4.account_recovery(path)
                rows.append(dict(start=start, end=stop-DAY, max_volume_pct=int(100*rate),
                                 cost_bp=cost, return_pct=100*(path[-1]["equity"]-1), **perf, **timing))
    return rows


def run():
    bars, candles = filters.load()
    perp = filters.sample(bars, filters.PERP_START, filters.STOP)
    flow = tape(perp)
    rows, ledger, windows = [], [], []
    for clock, rule in CASES:
        signal = filters.signals(candles, clock)[rule]
        for start in (filters.PERP_START, filters.CUT):
            period = filters.sample(perp, start, filters.STOP)
            for size in ("fixed", "double2", "double4"):
                for rate in (.01, .05, .10):
                    for cost in (3, 10):
                        trades, path = simulate(period, flow, signal, size, rate, cost)
                        key = dict(clock=clock, rule=rule, start=start, sizing=size,
                                   max_volume_pct=int(rate*100), cost_bp=cost)
                        growth = calmar.performance([1]+[r["equity"] for r in path],
                                                    (filters.STOP-start).days)
                        timing, episodes = h4.account_recovery(path)
                        longest = max(episodes, key=lambda x: x["days"])
                        net = [t["pnl"] for t in trades]
                        rows.append(dict(**key, trades=len(net), wins=sum(v>0 for v in net),
                                         return_pct=sum(net)*100, **growth, **timing,
                                         recovered_at=longest["recovered_at"],
                                         incomplete_entries=sum(t["filled_at"] is None for t in trades),
                                         multi_slice_entries=sum(t["entry_slices"]>1 for t in trades),
                                         multi_slice_exits=sum(t["exit_slices"]>1 for t in trades),
                                         ex_best_two_pct=100*sum(sorted(net)[:-2])))
                        if start == filters.PERP_START and size == "double4" and rate == .10 and cost == 3:
                            ledger.extend(dict(**key, **t) for t in trades)
        for start in filters.monthly_starts():
            stop = start.replace(year=start.year+2)
            period = filters.sample(perp, start, stop)
            trades, path = simulate(period, flow, signal)
            perf = calmar.performance([1]+[r["equity"] for r in path], (stop-start).days)
            timing, _ = h4.account_recovery(path)
            windows.append(dict(clock=clock, rule=rule, start=start, end=stop-DAY,
                                trades=len(trades), return_pct=100*(path[-1]["equity"]-1),
                                **perf, **timing))
    daily = {r["start"]: r for r in windows if (r["clock"], r["rule"]) == filters.BASELINE}
    summary = []
    for clock, rule in CASES:
        group = [r for r in windows if (r["clock"], r["rule"]) == (clock, rule)]
        for r in group:
            baseline = daily[r["start"]]
            r["better_calmar"] = int(r["calmar"] > baseline["calmar"])
            r["faster"] = int(r["longest_drawdown_days"] < baseline["longest_drawdown_days"])
        summary.append(dict(clock=clock, rule=rule, n=len(group),
                            calmar_wins=sum(r["better_calmar"] for r in group),
                            faster=sum(r["faster"] for r in group),
                            both=sum(r["faster"]*r["better_calmar"] for r in group),
                            median_calmar=median(r["calmar"] for r in group),
                            min_calmar=min(r["calmar"] for r in group),
                            median_longest_days=median(r["longest_drawdown_days"] for r in group),
                            worst_dd_pct=min(r["max_dd_pct"] for r in group)))
    OUT.mkdir(exist_ok=True)
    write("filters_split.csv", equal_split(perp, candles, flow), digits=9)
    write("filters_volume_starts.csv", windows, digits=9)
    write("filters_volume_starts_summary.csv", summary, digits=9)
    write("filters_volume.csv", rows, digits=9)
    write("filters_volume_trades.csv", ledger, digits=12)


if __name__ == "__main__":
    run()
