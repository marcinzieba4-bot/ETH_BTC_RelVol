"""Fresh starts for slow H4 ETHBTC with volatility and drawdown sizing."""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from math import fsum, isclose, log, sqrt
from statistics import median, quantiles

import calmar
import cta
import h4
import recovery
import recovery_data
from cta_data import DAY, PERP_START
from research import OUT, write

MAIN = ("double2", "double4", "adaptive")
CONTROLS = ("vol_only", "dd_only")
FAST, SLOW = 14 * 6, 90 * 6


def volatility(bars, fast=FAST, slow=SLOW):
    """Population standard deviations of log returns available at each open."""
    if not 1 < fast < slow:
        raise ValueError("Invalid volatility windows")

    def sigma(xs):
        avg = fsum(xs) / len(xs)
        return sqrt(fsum((x-avg)**2 for x in xs) / len(xs))

    changes = [log(b.spot_close / a.spot_close) for a, b in zip(bars, bars[1:])]
    result = {}
    for i in range(slow+1, len(bars)):
        if bars[i].day - bars[i-slow-1].day != (slow+1)*h4.STEP:
            raise ValueError("Gap in volatility lookback")
        # changes[i-2] is the return ending on bar i-1. Exclude bar i.
        known = changes[i-1-slow:i-1]
        result[bars[i].day] = (sigma(known[-fast:]), sigma(known))
    return result


def factor(model, short_vol, long_vol, drawdown):
    """Reduce only the extra exposure above base size."""
    if model not in ("adaptive", *CONTROLS):
        raise ValueError("Unknown risk adjustment")
    vol = min(1., long_vol/short_vol) if short_vol else 1.
    dd = max(0., 1 - drawdown/.20)
    if model == "vol_only":
        return vol
    if model == "dd_only":
        return dd
    return vol * dd


def windows(sample, months):
    """Every UTC midnight start with an entire calendar horizon of data."""
    if months not in (12, 24, 36):
        raise ValueError("Expected 12, 24 or 36 months")
    end = sample[-1].day + h4.STEP
    for i in range(0, len(sample), 6):
        start = sample[i].day
        try:
            stop = start.replace(year=start.year+months//12)
        except ValueError:  # February 29
            stop = start.replace(year=start.year+months//12, day=28)
        if stop > end:
            break
        yield sample[i:i + (stop-start)//h4.STEP]


def recovery_metrics(path, max_dd_pct):
    """Measure from the last high. An open spell contributes its observed age."""
    risk, episodes = h4.account_recovery(path)
    if not episodes:
        return dict(**risk, longest_open=0, deepest_open=0, deepest_days=0., trough_days=0.)
    # If two episodes tie, flag the ongoing one as censored.
    longest = max(episodes, key=lambda e: (e["days"], e["recovered_at"] is None))
    deepest = min(episodes, key=lambda e: (e["depth_pct"], e["recovered_at"] is not None))
    for label, item in (("longest", longest), ("deepest", deepest)):
        risk[label+"_open"] = int(item["recovered_at"] is None)
        risk[label+"_peak"] = item["peak_time"]
        risk[label+"_recovered"] = item["recovered_at"]
    if not isclose(max_dd_pct, deepest["depth_pct"], abs_tol=1e-10):
        raise ArithmeticError("Peak and drawdown calculations disagree")
    # Row i is marked at the end of bar i. Include the first bar after the peak.
    first = (deepest["peak_time"]-path[0]["day"]) // h4.STEP
    stop = (deepest["end_time"]-path[0]["day"]) // h4.STEP
    low = min(path[first:stop], key=lambda row: row["equity"])
    risk["deepest_trough"] = low["day"] + h4.STEP
    risk["trough_days"] = (deepest["end_time"]-risk["deepest_trough"])/DAY
    risk["deepest_days"] = deepest["days"]
    risk["longest_depth_pct"] = longest["depth_pct"]
    return risk


def simulate(bars, ranges, signal, vol, model, cost, *, exit_rule="loss", fill="touch"):
    if model not in MAIN + CONTROLS:
        raise ValueError("Unknown model")
    cap = 2 if model == "double2" else 4

    def adjust(stamp, dd):
        return factor(model, *vol[stamp], dd)

    scale = None if model in ("double2", "double4") else adjust
    return recovery.simulate(bars, ranges, signal, cap, None, cost, "resume", fill,
                             scale_extra=scale, exit_rule=exit_rule)


def run_window(bars, ranges, signal, vol, model, cost, *, exit_rule="loss", fill="touch"):
    trades, path = simulate(bars, ranges, signal, vol, model, cost, exit_rule=exit_rule, fill=fill)
    start, stop = bars[0].day, bars[-1].day+h4.STEP
    values = [1.] + [p["equity"] for p in path]
    stats = calmar.performance(values, (stop-start)/DAY)
    risk = recovery_metrics(path, stats["max_dd_pct"])
    result = dict(start=start.date(), end_exclusive=stop.date(), cost_bp=cost, model=model,
                  **stats, **risk, return_pct=100*(values[-1]-1), trades=len(trades),
                  target_hits=sum(t["exit_reason"] == "target" for t in trades),
                  max_multiple=max(t["multiplier"] for t in trades),
                  opening_losses=next((i for i, t in enumerate(trades) if t["pnl"] >= 0), len(trades)),
                  **calmar.trend_results(trades))
    return result, trades


def summarize(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["horizon_months"], row["cost_bp"], row["model"]].append(row)
    for (months, cost, model), group in groups.items():
        stats = dict(horizon_months=months, cost_bp=cost, model=model, starts=len(group))
        for key in ("calmar", "max_dd_pct", "longest_drawdown_days", "deepest_days", "trough_days",
                    "open_drawdown_days", "underwater_pct", "closes_down_at_least_10_pct"):
            values = [r[key] for r in group]
            stats["median_"+key] = median(values)
            deciles = quantiles(values, n=10, method="inclusive")
            stats["p10_"+key], stats["p90_"+key] = deciles[0], deciles[-1]
        stats.update(longest_open=sum(r["longest_open"] for r in group),
                     deepest_open=sum(r["deepest_open"] for r in group),
                     below_peak_365d=sum(r["longest_drawdown_days"] >= 365 for r in group),
                     negative=sum(r["calmar"] < 0 for r in group),
                     worst_calmar=min(r["calmar"] for r in group),
                     worst_dd_pct=min(r["max_dd_pct"] for r in group))
        yield stats


def comparisons(rows):
    """Compare observed durations, also splitting out pairs with both maxima complete."""
    pairs = defaultdict(dict)
    for row in rows:
        pairs[row["horizon_months"], row["cost_bp"], row["start"]][row["model"]] = row
    counts = {}
    for (months, cost, _), group in pairs.items():
        a = group["adaptive"]
        for other in ("double2", "double4"):
            b = group[other]
            score = counts.setdefault((months, cost, other), dict(
                horizon_months=months, cost_bp=cost, benchmark=other, starts=0,
                higher_calmar=0, shorter_observed=0, equal_observed=0, longer_observed=0,
                higher_and_shorter_observed=0, higher_and_no_longer_observed=0,
                both_longest_completed=0, higher_and_shorter_both_completed=0))
            better = a["calmar"] > b["calmar"]
            delta = a["longest_drawdown_days"] - b["longest_drawdown_days"]
            complete = not (a["longest_open"] or b["longest_open"])
            score["starts"] += 1
            score["higher_calmar"] += better
            score["shorter_observed"] += delta < 0
            score["equal_observed"] += delta == 0
            score["longer_observed"] += delta > 0
            score["higher_and_shorter_observed"] += better and delta < 0
            score["higher_and_no_longer_observed"] += better and delta <= 0
            score["both_longest_completed"] += complete
            score["higher_and_shorter_both_completed"] += complete and better and delta < 0
    return list(counts.values())


def market():
    bars = h4.load()
    signal = h4.signals(bars, cta.load_bars())["H4_slow"]
    sample = [b for b in bars if b.day.date() >= PERP_START]
    history = bars[-len(sample)-SLOW-1:]
    vols = {days: volatility(history, fast=days*6) for days in (7, 14, 28)}
    return sample, recovery_data.load(), signal, vols


def initialize(inputs):
    global MARKET
    MARKET = inputs


def batch(job):
    months, cost, model, lookback = job
    sample, ranges, signal, vols = MARKET
    rows = []
    for bars in windows(sample, months):
        stats, _ = run_window(bars, ranges, signal, vols[lookback], model, cost)
        rows.append(dict(horizon_months=months, lookback_days=lookback, **stats))
    return rows


def follow_up(path, stop):
    """Continue existing drawdowns through the remaining data without a forced sale."""
    _, episodes = h4.account_recovery(path)
    eligible = [e for e in episodes if e["peak_time"] < stop]
    if not eligible:
        return dict(longest_days=0., longest_open=0, below_high_at_stop=0)
    longest = max(eligible, key=lambda e: (e["days"], e["recovered_at"] is None))
    last = eligible[-1]
    ongoing = last["recovered_at"] is None or last["recovered_at"] > stop
    return dict(longest_days=longest["days"], longest_open=int(longest["recovered_at"] is None),
                longest_peak=longest["peak_time"], longest_recovered=longest["recovered_at"],
                below_high_at_stop=int(ongoing), outstanding_peak=last["peak_time"] if ongoing else None,
                recovered_after_stop=last["recovered_at"] if ongoing else None)


def follow_batch(model):
    sample, ranges, signal, vols = MARKET
    rows = []
    for bars in windows(sample, 36):
        start, stop = bars[0].day, bars[-1].day + h4.STEP
        segment = sample[(start - sample[0].day) // h4.STEP:]
        _, path = simulate(segment, ranges, signal, vols[14], model, 3)
        rows.append(dict(start=start.date(), end_exclusive=stop.date(), cost_bp=3, model=model,
                         **follow_up(path, stop)))
    return rows


def run():
    OUT.mkdir(exist_ok=True)
    inputs = market()
    sample, ranges, signal, vols = inputs
    full, ledger = [], []
    last_start = calmar.three_years_earlier(sample[-1].day+h4.STEP)
    latest = sample[(last_start-sample[0].day)//h4.STEP:]
    for cost in (3, 4, 10):
        for model in MAIN + CONTROLS:
            for segment in (sample, latest):
                result, trades = run_window(segment, ranges, signal, vols[14], model, cost)
                if segment is sample:
                    full.append(result)
                for trade in trades:
                    row = dict(start=result["start"], cost_bp=cost, model=model, **trade)
                    if trade["prior_loss"] > 0:
                        row["vol14"], row["vol90"] = vols[14][trade["entry_day"]]
                    ledger.append(row)
    write("adaptive_full.csv", full, digits=12)
    write("adaptive_trades.csv", ledger, digits=12)

    rows, sensitivity = [], []
    jobs = [(months, cost, model, 14) for months in (36, 24, 12)
            for cost in ((3, 4, 10) if months == 36 else (3, 10))
            for model in MAIN + CONTROLS]
    checks = [(36, 3, model, days) for days in (7, 28) for model in ("adaptive", "vol_only")]
    with ProcessPoolExecutor(max_workers=4, initializer=initialize, initargs=(inputs,)) as pool:
        for group in pool.map(batch, jobs + checks):
            lookback = group[0]["lookback_days"]
            if lookback == 14:
                rows.extend(group)
            if group[0]["horizon_months"] == 36 and group[0]["cost_bp"] == 3:
                sensitivity.extend(dict(lookback_days=lookback, **summary) for summary in
                                   summarize(group) if summary["model"] in ("adaptive", "vol_only"))

        follow = [r for group in pool.map(follow_batch, MAIN + CONTROLS) for r in group]

    write("adaptive_followup.csv", follow, digits=10)
    write("adaptive_starts.csv", rows, digits=10)
    write("adaptive_summary.csv", list(summarize(rows)), digits=10)
    write("adaptive_pairs.csv", comparisons(rows), digits=10)
    write("adaptive_lookback.csv", sensitivity, digits=10)


if __name__ == "__main__":
    run()
