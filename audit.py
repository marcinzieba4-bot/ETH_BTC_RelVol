"""Offline diagnostics for the shared-sizing ETHBTC study. No parameter selection."""
from itertools import groupby, product
from math import sqrt
from statistics import correlation, median, stdev

import cta
import cta_options
import research
from sizing import SIGNAL_CASES


def ranks(values):
    """Average one-based rank for ties."""
    ordered = sorted(range(len(values)), key=values.__getitem__)
    result = [0.] * len(values)
    start = 1
    for _, indices in groupby(ordered, key=values.__getitem__):
        tied = list(indices)
        for i in tied:
            result[i] = start + (len(tied)-1)/2
        start += len(tied)
    return result


def loss_diagnostic(trades, cap):
    """Match average notional on post-loss days, then measure the residual."""
    pairs = [(old, new) for old, new in zip(trades, trades[1:]) if old["pnl"] < 0]
    if not pairs:
        raise ValueError("No entry following a loss")
    losses = [-old["pnl"] for old, _ in pairs]
    following = [new for _, new in pairs]
    returns = [t["pnl"] / t["notional"] for t in following]
    rho = None
    if len(set(losses)) > 1 and len(set(returns)) > 1:
        rho = correlation(ranks(losses), ranks(returns))

    # Notional changes only on entry. P&L including costs scales linearly,
    # so changing a positive position size does not change win/loss signs.
    days = sum(t["days"] for t in following)
    size = sum(t["notional"] * t["days"] for t in following) / days
    delta = [t["pnl"] - size * r for t, r in zip(following, returns)]
    best = max(range(len(following)), key=lambda i: following[i]["pnl"])
    net = sum(t["pnl"] for t in trades)
    return dict(trades=len(trades), after_loss=len(following), after_loss_days=days,
                loss_runs=sum(1 for loss, _ in groupby(trades[:-1], key=lambda t: t["pnl"] < 0)
                              if loss),
                after_loss_shorts=sum(t["direction"] < 0 for t in following),
                after_loss_short_days=sum(t["days"] for t in following if t["direction"] < 0),
                wins=sum(r > 0 for r in returns), median_return_pct=100*median(returns),
                recovered_last_loss=sum(t["pnl"] >= loss for t, loss in zip(following, losses)),
                at_cap=sum(t["multiplier"] == cap for t in following) if cap > 1 else None,
                rank_correlation=rho, return_pct=100*net, post_loss_control_btc=size,
                control_return_pct=100*(net-sum(delta)), advantage_points=100*sum(delta),
                best_post_loss_entry=following[best]["entry_day"],
                advantage_without_best_points=100*(sum(delta)-delta[best]))


def equity_changes(path):
    previous = 1.
    for row in path:
        yield row["day"], row["equity"] - previous
        previous = row["equity"]


def periods(bars, line):
    """Compare the same spot proxy in two eras and measure BTC P&L risk."""
    summary, losses, annual, streaks = [], [], [], []
    earlier = [b for b in bars if b.day < cta.PERP_START]
    spot = dict(market="spot", cost_bp=5, borrow=.05)
    studies = [
        ("perp", bars, {}),
        ("spot_recent", bars, spot),
        ("spot_early", earlier, dict(spot, start=cta.SPOT_START)),
        ("spot_early_free_borrow", earlier, dict(spot, start=cta.SPOT_START, borrow=0.)),
        ("spot_full", bars, dict(spot, start=cta.SPOT_START)),
        ("spot_full_gross", bars, dict(spot, start=cta.SPOT_START, cost_bp=0, borrow=0.)),
    ]
    models = [(name, "two_sided", cap, move) for name, cap, move in SIGNAL_CASES]
    models += [(mode, mode, 1, None) for mode in ("hold_short", "short", "long_above")]
    for sample, prices, options in studies:
        for name, rule, cap, move in models:
            trades, path = cta.simulate(prices, line, rule, cap, recovery_move=move, **options)
            s = cta.stats(trades, path)
            changes = list(equity_changes(path))
            vol = stdev(x for _, x in changes)*sqrt(365)
            high = max(path, key=lambda p: p["equity"])
            runs = [list(group) for losing, group in groupby(trades, key=lambda t: t["pnl"] < 0)
                    if losing]
            worst = min(runs, key=lambda run: sum(t["pnl"] for t in run), default=[])
            summary.append(dict(sample=sample, model=name, start=path[0]["day"],
                                end=path[-1]["day"], trades=len(trades), return_pct=s["return_pct"],
                                max_dd_pct=s["max_dd_pct"], ann_pnl_vol_btc=vol,
                                return_at_5pct_pnl_vol=s["return_pct"] * .05 / vol,
                                highest_close=high["day"], peak_entry_leverage=s["peak_entry_leverage"],
                                worst_run_trades=len(worst),
                                worst_run_btc=sum(t["pnl"] for t in worst),
                                worst_run_start=worst[0]["entry_day"] if worst else None,
                                worst_run_end=worst[-1]["exit_day"] if worst else None))
            if rule != "two_sided":
                continue
            for trade in worst:
                streaks.append(dict(sample=sample, model=name, **{k: trade[k] for k in (
                    "entry_day", "exit_day", "direction", "notional", "gross", "fees", "carry", "pnl")}))
            losses.append(dict(sample=sample, model=name, exits="all", **loss_diagnostic(trades, cap)))
            if sample != "perp":
                continue
            # Final close is a study cutoff. Exclude it from an additional check.
            if trades[-1]["exit_at"] == "close":
                losses.append(dict(sample=sample, model=name, exits="signal_only",
                                   **loss_diagnostic(trades[:-1], cap)))
            for year, pairs in groupby(changes, key=lambda p: p[0].year):
                batch = list(pairs)
                value = sum(x for _, x in batch)
                annual.append(dict(model=name, year=year, days=len(batch),
                                   contribution_points=100*value,
                                   other_years_points=s["return_pct"]-100*value))
    return summary, losses, annual, streaks


def nearby(bars, line):
    """Local sensitivity. These settings share prices and most sign decisions."""
    rows = []
    for fast, slow, period in product(range(10, 15), range(24, 29), range(7, 12)):
        value, alt = 0., {}
        for day, raw in cta.macd_line(bars, fast, slow).items():
            value += 2 / (period+1) * (raw-value)
            alt[day] = value
        diff = sum(cta.target("two_sided", alt[b.day-cta.DAY]) !=
                   cta.target("two_sided", line[b.day-cta.DAY])
                   for b in bars if b.day >= cta.PERP_START)
        for name, cap, move in SIGNAL_CASES:
            if cap > 2:
                continue
            trades, path = cta.simulate(bars, alt, "two_sided", cap, recovery_move=move)
            s = cta.stats(trades, path)
            rows.append(dict(fast=fast, slow=slow, period=period, model=name, changed_days=diff,
                             trades=len(trades), return_pct=s["return_pct"], max_dd_pct=s["max_dd_pct"],
                             minus_two_best_pct=100*s["minus_best_two"]))
    return rows


def option_prints(line):
    """Use only the original observation window to select dates. Recompute sizes."""
    data = list(research.observations())
    signals = cta_options._signals(data, line)
    books = {}
    for asset in ("ETH", "BTC"):
        quotes = research.evaluate(data, "Both wings", long_asset=asset)
        books[asset] = {r["entry"]: r for r in quotes}
    eligible = {d: signal for d, signal in signals.items()
                if all(book[d]["actual_sides"] == 8 for book in books.values())}
    rows = []
    for group, dates in (("all", signals), ("eight_printed", eligible)):
        tests, _ = cta_options._switch(books, dates, use_signal_line=True)
        for test in tests:
            rows.append(dict(subset=group, **{k: test[k] for k in (
                "mapping", "sizing", "cap", "n", "total_units", "total_pnl", "max_dd")}))
    return rows


def run():
    bars = cta.load_bars()
    line = cta.signal_line(bars)
    research.OUT.mkdir(exist_ok=True)
    performance, conditional, annual, streaks = periods(bars, line)
    for name, rows in (("periods", performance), ("loss", conditional), ("years", annual),
                       ("streaks", streaks), ("nearby", nearby(bars, line)), ("options", option_prints(line))):
        research.write(f"audit_{name}.csv", rows, digits=10)


if __name__ == "__main__":
    run()
