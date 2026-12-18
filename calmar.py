"""Rank ETHBTC MACD sizing and exit rules on a common four-hour equity grid."""
from itertools import takewhile
from math import isclose

import cta
import h4
import recovery
import recovery_data
from cta_data import DAY, PERP_START
from research import OUT, write
from sizing import SIGNAL_CASES


def performance(values, days):
    """Opening net asset value followed by each four-hour closing balance."""
    if days <= 0 or len(values) < 2 or min(values) <= 0:
        raise ValueError("Calmar requires a positive horizon and positive balances")
    high = values[0]
    drawdown = 0.
    for value in values[1:]:
        high = max(high, value)
        drawdown = min(drawdown, value / high - 1)
    growth = (values[-1] / values[0]) ** (365.25 / days) - 1
    return dict(cagr_pct=100*growth, max_dd_pct=100*drawdown,
                calmar=growth / abs(drawdown) if drawdown else None)


def three_years_earlier(end):
    try:
        return end.replace(year=end.year-3)
    except ValueError:  # February 29
        return end.replace(year=end.year-3, day=28)


def trend_results(trades):
    """Group a recovery exit and its immediate re-entry in one signal period."""
    profits = []
    for trade in trades:
        if trade["entry_reason"] == "signal":
            profits.append(0.)
        profits[-1] += trade["pnl"]
    best_two = sum(sorted(profits, reverse=True)[:2])
    return dict(trends=len(profits), top_two_trends_btc=best_two,
                net_ex_top_two_trends_btc=sum(profits)-best_two)


def rank(rows):
    """Compare the same 45 rules within each fee assumption. Ties share rank."""
    for cost in {row["cost_bp"] for row in rows}:
        group = [r for r in rows if r["cost_bp"] == cost and r["fill"] == "touch"]
        for metric, higher in (("calmar", True), ("calmar_36m", True),
                               ("median_realized_days_90d", False),
                               ("mean_wait_capped_90d", False)):
            for row in group:
                value = row[metric]
                if value is not None:
                    row["rank_" + metric] = 1 + sum(
                        r[metric] is not None and (r[metric] > value if higher else r[metric] < value)
                        for r in group)


def fresh_windows(sample):
    """Use all available month starts and the final possible 36-month window."""
    end = sample[-1].day + h4.STEP
    latest = three_years_earlier(end)
    for i, bar in enumerate(sample):
        start = bar.day
        if start > latest:
            break
        if start != latest and (start.day != 1 or start.hour != 0):
            continue
        stop = end if start == latest else start.replace(year=start.year+3)
        yield start, stop, sample[i:i + (stop-start)//h4.STEP]


def fresh_results(windows, args, label):
    """Restart at base size without any inherited position or losses."""
    for first, stop, segment in windows:
        orders, path = recovery.simulate(segment, *args)
        performance_36m = performance([1.] + [p["equity"] for p in path], (stop-first)/DAY)
        info, _ = recovery.analyze(orders, path)
        metrics = ("return_pct", "longest_drawdown_days", "eligible_90d",
                   "median_realized_days_90d", "mean_wait_capped_90d")
        opening = list(takewhile(lambda t: t["pnl"] < 0, orders))
        yield dict(**label, start=first, end_exclusive=stop, **performance_36m,
                   **{k: info[k] for k in metrics}, opening_losses=len(opening),
                   opening_loss_btc=-sum(t["pnl"] for t in opening))


def run():
    OUT.mkdir(exist_ok=True)
    bars = h4.load()
    signals = h4.signals(bars, cta.load_bars())
    sample = [b for b in bars if b.day.date() >= PERP_START]
    ranges = recovery_data.load()
    end = sample[-1].day + h4.STEP
    start = three_years_earlier(end)
    offset = (start - sample[0].day) // h4.STEP
    if offset < 0 or sample[offset].day != start or end-sample[0].day != len(sample)*h4.STEP:
        raise ValueError("Need contiguous four-hour data covering at least 36 months")
    full_days, tail_days = (end-sample[0].day)/DAY, (end-start)/DAY
    windows = list(fresh_windows(sample))
    results, ledger, events, starts = [], [], [], []
    for frame, signal in signals.items():
        for cost in (3, 10):
            for name, cap, move in SIGNAL_CASES:
                for mode in ("hold", "wait", "resume"):
                    fills = ("touch",) if mode == "hold" else ("touch", "through", "open")
                    for fill in fills:
                        label = dict(timeframe=frame, model=name, mode=mode, cost_bp=cost, fill=fill)
                        args = (ranges, signal, cap, move, cost, mode, fill)
                        trades, path = recovery.simulate(sample, *args)
                        stats, losses = recovery.analyze(trades, path)
                        equity = [1.] + [p["equity"] for p in path]
                        full = performance(equity, full_days)
                        if not isclose(full["max_dd_pct"], stats["max_dd_pct"], abs_tol=1e-10):
                            raise ArithmeticError("Equity and ledger drawdowns disagree")
                        # Include the last close before the window, preserving account state.
                        tail = performance(equity[offset:], tail_days)
                        row = dict(**label, **full, **{k+"_36m": v for k, v in tail.items()},
                                   **trend_results(trades))
                        row.update(stats)
                        if fill == "touch":
                            starts.extend(fresh_results(windows, args, label))
                            for key in full:
                                row[key+"_fresh_36m"] = starts[-1][key]
                            if frame == "H4_slow":
                                ledger.extend(dict(**label, **t) for t in trades)
                                events.extend(dict(**label, **e) for e in losses)
                        results.append(row)
    rank(results)
    write("calmar.csv", results, digits=12)
    write("calmar_starts.csv", starts, digits=12)
    write("calmar_slow_trades.csv", ledger, digits=12)
    write("calmar_slow_losses.csv", events, digits=12)


if __name__ == "__main__":
    run()
