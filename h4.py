"""ETHBTC H4 and daily signal-line replays on a shared four-hour equity grid."""
import csv
from datetime import datetime, timedelta, UTC
from statistics import median

import cta
from cta_data import DAY, PERP_START
from h4_data import DATA, verify
from research import OUT, write
from sizing import SIGNAL_CASES

STEP = timedelta(hours=4)


def midnight(day):
    return datetime.combine(day, datetime.min.time(), tzinfo=UTC)


def load(path=DATA):
    with path.open() as stream:
        rows = list(csv.DictReader(stream))
    verify(rows, through=datetime.fromisoformat(rows[-1]["time"]).date())
    bars = []
    for record in rows:
        ts = datetime.fromisoformat(record.pop("time"))
        values = {key: float(v) if v else None for key, v in record.items()}
        bars.append(cta.Bar(ts, **values, funding_later=0.))
    return bars


def signals(bars, daily):
    # The signal is known on completion. Missing historical spot buckets
    # produce no entries or synthetic prices. A D1 signal updates at midnight.
    prior = {b.day: a.day for a, b in zip(bars, bars[1:])}
    day_line = {midnight(d): value for d, value in cta.signal_line(daily).items()}
    prior_day = {b.day: midnight(b.day.date()) - DAY for b in bars}
    return {"H4": (cta.signal_line(bars), prior),
            "D1": (day_line, prior_day),
            "H4_slow": (cta.signal_line(bars, fast=72, slow=156, period=54), prior)}


def replay(bars, signal, cap, move, cost_bp, market="perp", start=None, lag_bars=0):
    line, prior = signal
    start = start or midnight(PERP_START)
    if lag_bars < 0:
        raise ValueError("An execution delay cannot be negative")
    if lag_bars:
        # Applied only on the gap-free perpetual sample.
        prior = {b.day: prior[b.day - lag_bars*STEP] for b in bars if b.day >= start}
    return cta.simulate(bars, line, "two_sided", cap, start=start, market=market,
                        cost_bp=cost_bp, borrow=.05 if market == "spot" else 0.,
                        recovery_move=move, interval=STEP, signal_dates=prior)


def account_recovery(path):
    """From each previous closing high to first full restoration or cutoff."""
    peak, high_at = 1., path[0]["day"]
    below = deep = 0
    episodes = []
    trough = 1.
    for row in path:
        stamp, balance = row["day"] + STEP, row["equity"]
        if balance < peak:
            below += 1
            deep += balance <= .9 * peak
            trough = min(trough, balance)
            continue
        if trough < peak:
            episodes.append(dict(peak_time=high_at, recovered_at=stamp, end_time=stamp,
                                 days=(stamp-high_at)/DAY, depth_pct=100*(trough/peak-1)))
        peak, high_at, trough = balance, stamp, balance
    if trough < peak:
        episodes.append(dict(peak_time=high_at, recovered_at=None, end_time=stamp,
                             days=(stamp-high_at)/DAY, depth_pct=100*(trough/peak-1)))
    return dict(underwater_pct=100*below/len(path), closes_down_at_least_10_pct=100*deep/len(path),
                open_drawdown_days=(stamp-high_at)/DAY,
                end_drawdown_pct=100*(balance/peak-1),
                longest_drawdown_days=max((r["days"] for r in episodes), default=0)), episodes


def pct(count, n):
    return 100*count/n if n else None


def loss_recovery(trades, end, *, after_reentry=False):
    """From realized loss to first future trade close restoring its starting balance.

    Events can overlap. A study-end liquidation counts in P&L only.
    Fixed horizons include only losses with the entire horizon observable.
    With after_reentry, check cash after an immediate new fill. Its fee is
    already in that next trade's P&L, so it only affects the threshold here.
    """
    closed = [t for t in trades if t["exit_at"] != "close"]  # Include intrabar target fills.
    losses = []
    balance = 1.
    for i, t in enumerate(closed):
        before = balance
        balance += t["pnl"]
        if t["pnl"] >= 0:
            continue
        start = t["exit_day"]
        result = dict(loss_at=start, loss_btc=-t["pnl"], before_btc=before, available_days=(end-start)/DAY,
                      following_trades=len(closed)-i-1, restored_at=None, trades_to_restore=None,
                      days_to_restore=None)
        total = t["pnl"]
        for j in range(i+1, len(closed)):
            total += closed[j]["pnl"]
            threshold = closed[j]["next_entry_fee"] if after_reentry else 0.
            if total >= threshold:
                stamp = closed[j]["exit_day"]
                result.update(restored_at=stamp, trades_to_restore=j-i, days_to_restore=(stamp-start)/DAY)
                break
        losses.append(result)
    recovered = [r for r in losses if r["restored_at"] is not None]
    next_ok = sum(r["trades_to_restore"] == 1 for r in losses)
    next_n = sum(r["following_trades"] > 0 for r in losses)
    summary = dict(losses=len(losses), unresolved=len(losses)-len(recovered),
                   next_eligible=next_n, restored_next=next_ok,
                   restored_next_pct=pct(next_ok, next_n),
                   median_completed_days=median(r["days_to_restore"] for r in recovered) if recovered else None)
    for days in (7, 30, 90):
        waits = [r["days_to_restore"] for r in losses if r["available_days"] >= days]
        ok = sum(x is not None and x <= days for x in waits)
        summary[f"eligible_{days}d"] = len(waits)
        summary[f"restored_{days}d"] = ok
        summary[f"restored_{days}d_pct"] = pct(ok, len(waits))
        # Unresolved or late recoveries contribute the full horizon.
        summary[f"mean_wait_capped_{days}d"] = (sum(min(days, x) if x is not None else days
                                                   for x in waits) / len(waits) if waits else None)
    return summary, losses


def horizon_median(waits, horizon):
    """Unresolved observations rank last. Suppress medians beyond follow-up."""
    if not waits:
        return None
    estimate = median(x if x is not None and x <= horizon else float("inf") for x in waits)
    return estimate if estimate <= horizon else None


def marked_recovery(losses, path, closes, cost_bp):
    """First H4 close that would cover the loss net of a hypothetical exit fee.

    This calculation never exits early or changes the sizing path. Both median
    waits use the same cohort with 90 days of follow-up. Every loser remains in
    the denominator, even if the balance never recovered.
    """
    starts = {row["day"]: i for i, row in enumerate(path)}
    values = [row["equity"] - abs(row["quantity"]) * closes[row["day"]] * cost_bp / 10000
              for row in path]
    values[-1] = path[-1]["equity"]  # The final mark already includes closing costs.
    for event in losses:
        wait = None
        for i in range(starts[event["loss_at"]], len(path)):
            if values[i] >= event["before_btc"]:
                wait = (path[i]["day"] + STEP - event["loss_at"]) / DAY
                break
        event["days_to_marked_recovery"] = wait
    eligible = [r for r in losses if r["available_days"] >= 90]
    marked = [r["days_to_marked_recovery"] for r in eligible]
    realized = [r["days_to_restore"] for r in eligible]
    return dict(median_marked_days_90d=horizon_median(marked, 90),
                median_realized_days_90d=horizon_median(realized, 90))


def run():
    OUT.mkdir(exist_ok=True)
    bars = load()
    lines = signals(bars, cta.load_bars())
    summary, ledger, events, drawdowns, equity = [], [], [], [], []
    early = [b for b in bars if b.day.date() < PERP_START]
    cases = [
        ("perp", bars, {}, (3, 10, 7, 0)),
        ("perp_delay_4h", bars, dict(lag_bars=1), (3, 10)),
        ("spot_recent", bars, dict(market="spot"), (3, 10)),
        ("spot_early", early, dict(market="spot", start=midnight(cta.SPOT_START)), (3, 10)),
        ("spot_full", bars, dict(market="spot", start=midnight(cta.SPOT_START)), (3, 10)),
    ]
    for sample, data, settings, costs in cases:
        closes = {b.day: b.spot_close if settings.get("market") == "spot" else b.perp_close
                  for b in data}
        for frame, signal in lines.items():
            for cost in costs:
                for name, cap, move in SIGNAL_CASES:
                    label = dict(sample=sample, timeframe=frame, cost_bp=cost, model=name)
                    trades, path = replay(data, signal, cap, move, cost, **settings)
                    totals = cta.stats(trades, path)
                    dd, episodes = account_recovery(path)
                    recovery, losses = loss_recovery(trades, path[-1]["day"] + STEP)
                    recovery.update(marked_recovery(losses, path, closes, cost))
                    summary.append(dict(**label, start=path[0]["day"], end=path[-1]["day"]+STEP,
                                        **{k: totals[k] for k in ("trades", "win_pct", "avg_exposure",
                                           "peak_entry_leverage", "gross", "carry", "fees", "net_btc",
                                           "return_pct", "max_dd_pct", "min_equity", "longest_losing_run",
                                           "best", "minus_best", "minus_best_two")}, **dd, **recovery))
                    if sample != "perp" or cost not in (3, 10):
                        continue
                    if frame == "H4" and cost == 3:
                        if not equity:
                            equity = [dict(time=path[0]["day"])] + [dict(time=r["day"]+STEP) for r in path]
                        equity[0][name] = 1.
                        for point, row in zip(equity[1:], path, strict=True):
                            point[name] = row["equity"]
                    events.extend(dict(**label, **e) for e in losses)
                    drawdowns.extend(dict(**label, **e) for e in episodes)
                    for trade in trades:
                        t = trade.copy()
                        final = t.pop("exit_at") == "close"
                        ledger.append(dict(**label, signal_bar=t.pop("signal_day"),
                                           signal_line=t.pop("macd"), entry=t.pop("entry_day"),
                                           exit=t.pop("exit_day") + (STEP if final else timedelta()),
                                           at_cutoff=final, bars=t.pop("days"), **t))
    for title, rows in (("summary", summary), ("equity", equity), ("trades", ledger),
                        ("losses", events), ("drawdowns", drawdowns)):
        write(f"h4_{title}.csv", rows, digits=12)


if __name__ == "__main__":
    run()
