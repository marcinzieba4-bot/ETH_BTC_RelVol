"""Compare resetting at the previous ETHBTC equity high with covering one loss."""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from statistics import median

import adaptive
import calmar
import cta
import h4
import recovery_data
from research import OUT, write
from cta_data import DAY, PERP_START

MODELS = ("double2", "double4", "vol_only")
EXITS = ("loss", "high")


def exposure(trades, cost):
    """Opening notional / current equity after paying the new entry cost."""
    balance, maximum, partial, longest = 1., 0., 0, 0
    streak = 0
    for t in trades:
        after_fee = balance - t["notional"] * cost / 10000
        maximum = max(maximum, t["notional"]/after_fee)
        streak = streak + 1 if t["multiplier"] > 1 else 0
        longest = max(longest, streak)
        balance = t["balance"]
        if t.get("recovery_high") is not None:
            net = balance - t["next_entry_fee"]
            if t["exit_reason"] == "target" and net < t["recovery_high"] - 1e-12:
                raise ArithmeticError("Net equity below the recovery high after re-entry")
            if t["exit_reason"] == "signal" and t["pnl"] > 0 and net < t["recovery_high"] - 1e-12:
                partial += 1
    return dict(max_entry_leverage=maximum, longest_enlarged_run=longest,
                positive_reversals_below_goal=partial)


def cycles(trades):
    """From the locked closing peak to an actual fee-covered reset or cutoff."""
    start = None
    for t in trades:
        goal = t.get("recovery_high")
        if goal is None:
            continue
        if start is None:
            start = t["entry_day"]
        done = t["exit_reason"] != "cutoff" and t["balance"] - t["next_entry_fee"] >= goal - 1e-12
        if done or t["exit_reason"] == "cutoff":
            yield dict(high_at=t["high_at"], high_btc=goal, sized_up_at=start,
                       reset_at=t["exit_day"] if done else None, end_time=t["exit_day"],
                       end_reason=t["exit_reason"], net_btc=t["balance"]-t["next_entry_fee"],
                       days_from_high=(t["exit_day"]-t["high_at"])/DAY,
                       days_sized_up=(t["exit_day"]-start)/DAY)
            start = None


def account(bars, data, model, cost, rule, fill="touch"):
    stats, trades = adaptive.run_window(bars, *data, model, cost, exit_rule=rule, fill=fill)
    if rule == "high":
        spans = list(cycles(trades))
        longest = max(spans, key=lambda span: span["days_from_high"], default=None)
        stats.update(cycles=len(spans), open_cycles=sum(r["reset_at"] is None for r in spans),
                     longest_high_to_reset_days=longest["days_from_high"] if longest else None,
                     longest_reset_open=int(longest["reset_at"] is None) if longest else None,
                     total_days_sized_up=sum(r["days_sized_up"] for r in spans))
    return dict(exit_rule=rule, **stats, **exposure(trades, cost)), trades


def market():
    bars = h4.load()
    signal = h4.signals(bars, cta.load_bars())["H4_slow"]
    sample = [b for b in bars if b.day.date() >= PERP_START]
    vol = adaptive.volatility(bars[-len(sample)-adaptive.SLOW-1:])
    return sample, recovery_data.load(), signal, vol


def initialize(inputs):
    global MARKET
    MARKET = inputs


def batch(job):
    months, cost, model, rule = job
    sample, *data = MARKET
    rows, follow = [], []
    for bars in adaptive.windows(sample, months):
        outcome, _ = account(bars, data, model, cost, rule)
        rows.append(dict(horizon_months=months, **outcome))
        if months == 36 and cost == 3:
            # Follow drawdowns that began in the window, without forcing a
            # sale at its boundary. Later returns never enter the Calmar ratio.
            start, end = bars[0].day, bars[-1].day + h4.STEP
            extended = sample[(start-sample[0].day)//h4.STEP:]
            _, path = adaptive.simulate(extended, *data, model, cost, exit_rule=rule)
            follow.append(dict(start=start.date(), end_exclusive=end.date(), model=model,
                               cost_bp=cost, exit_rule=rule, **adaptive.follow_up(path, end)))
    return rows, follow


def summary(rows):
    for rule in EXITS:
        subset = [r for r in rows if r["exit_rule"] == rule]
        groups = defaultdict(list)
        for row in subset:
            groups[row["horizon_months"], row["cost_bp"], row["model"]].append(row)
        for stats in adaptive.summarize(subset):
            group = groups[stats["horizon_months"], stats["cost_bp"], stats["model"]]
            if rule == "high":
                timed = [r for r in group if r["longest_high_to_reset_days"] is not None]
                stats.update(accounts_with_cycle=len(timed),
                             median_longest_high_to_reset_days=median(
                                 r["longest_high_to_reset_days"] for r in timed) if timed else None,
                             longest_reset_open=sum(r["longest_reset_open"] for r in timed))
            yield dict(exit_rule=rule, **stats,
                       max_entry_leverage=max(r["max_entry_leverage"] for r in group),
                       max_longest_drawdown_days=max(r["longest_drawdown_days"] for r in group))


def matched(rows, follow):
    """Compare the two targets on identical start dates and sizing rules."""
    groups = defaultdict(lambda: defaultdict(dict))
    for r in rows:
        key = r["horizon_months"], r["cost_bp"], r["model"]
        groups[key][r["start"]][r["exit_rule"]] = r
    later = {(r["model"], r["start"], r["exit_rule"]): r for r in follow}
    for (months, cost, model), accounts in groups.items():
        changes = []
        for start, pair in accounts.items():
            hi, old = pair["high"], pair["loss"]
            delta = hi["calmar"] - old["calmar"]
            days = hi["longest_drawdown_days"] - old["longest_drawdown_days"]
            changes.append((delta, days))
        stats = dict(horizon_months=months, cost_bp=cost, model=model, starts=len(changes),
                     higher_calmar=sum(dc > 0 for dc, _ in changes),
                     shorter_observed=sum(dt < 0 for _, dt in changes),
                     both_observed=sum(dc > 0 and dt < 0 for dc, dt in changes),
                     median_calmar_change=median(dc for dc, _ in changes),
                     median_days_change=median(dt for _, dt in changes))
        if months == 36 and cost == 3:
            observed = []
            for start, (dc, _) in zip(accounts, changes, strict=True):
                hi, old = (later[model, start, rule] for rule in ("high", "loss"))
                if not (hi["longest_open"] or old["longest_open"]):
                    observed.append((dc, hi["longest_days"]-old["longest_days"]))
            stats.update(both_longest_completed=len(observed),
                         shorter_followed=sum(dt < 0 for _, dt in observed),
                         both_followed=sum(dc > 0 and dt < 0 for dc, dt in observed),
                         median_followed_days_change=median(dt for _, dt in observed) if observed else None)
        yield stats


def run():
    OUT.mkdir(exist_ok=True)
    inputs = market()
    sample, *data = inputs
    full, ledger, resets = [], [], []
    last = calmar.three_years_earlier(sample[-1].day+h4.STEP)
    latest = sample[(last-sample[0].day)//h4.STEP:]
    for cost in (3, 4, 10):
        for model in MODELS:
            for rule in EXITS:
                for segment in (sample, latest):
                    stats, trades = account(segment, data, model, cost, rule)
                    if segment is sample:
                        full.append(dict(fill="touch", **stats))
                        stress, _ = account(segment, data, model, cost, rule, "through")
                        full.append(dict(fill="through", **stress))
                    label = dict(start=stats["start"], cost_bp=cost, model=model, exit_rule=rule)
                    ledger.extend(dict(**label, **t) for t in trades)
                    resets.extend(dict(**label, **r) for r in cycles(trades))
    write("high_full.csv", full, digits=12)
    write("high_trades.csv", ledger, digits=12)
    write("high_cycles.csv", resets, digits=12)
    rows, follow = [], []
    with ProcessPoolExecutor(max_workers=4, initializer=initialize, initargs=(inputs,)) as pool:
        for months in (36, 24, 12):
            costs = (3, 4, 10) if months == 36 else (3,)
            jobs = [(months, cost, model, rule) for cost in costs for model in MODELS for rule in EXITS]
            for group, later in pool.map(batch, jobs):
                rows.extend(group)
                follow.extend(later)
            print(f"Finished {months} months", flush=True)
    write("high_starts.csv", rows, digits=10)
    write("high_summary.csv", list(summary(rows)), digits=10)
    write("high_pairs.csv", list(matched(rows, follow)), digits=10)
    write("high_followup.csv", follow, digits=10)


if __name__ == "__main__":
    run()
