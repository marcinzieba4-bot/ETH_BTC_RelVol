"""ETHBTC signal-line trend and shared loss sizing. P&L is in BTC."""
import argparse
import csv
from dataclasses import dataclass
from datetime import UTC, date, datetime
from math import isfinite
from random import Random
from statistics import mean

import cta_options
from cta_data import DATA, DAY, PERP_START, SPOT, daily as fetch_daily
from research import OUT, write
from sizing import SIGNAL_CASES, next_multiplier

BASE = .25  # BTC per entry, starting account 1 BTC
SPOT_START = date(2019, 1, 1)


@dataclass(frozen=True)
class Bar:
    day: date
    spot_open: float
    spot_close: float
    perp_open: float | None
    perp_close: float | None
    funding_open: float | None
    funding_later: float | None


def load_bars(path=DATA):
    bars = []
    with path.open() as stream:
        for row in csv.DictReader(stream):
            d = date.fromisoformat(row.pop("day"))
            if bars and d != bars[-1].day + DAY:
                raise ValueError(f"Data gap or duplicate at {d}")
            values = {k: float(v) if v else None for k, v in row.items()}
            for k, v in values.items():
                if d < PERP_START and not k.startswith("spot"):
                    continue
                if v is None or not isfinite(v) or (not k.startswith("funding") and v <= 0):
                    raise ValueError(f"Invalid {k} on {d}")
            bars.append(Bar(d, **values))
    return bars


def macd_line(bars, fast=12, slow=26):
    """Spot MACD line keyed by the UTC start of each completed candle."""
    if not 0 < fast < slow:
        raise ValueError("Require positive fast period below slow period")
    f = s = bars[0].spot_close
    series = {}
    for bar in bars:
        f += 2 / (fast + 1) * (bar.spot_close - f)
        s += 2 / (slow + 1) * (bar.spot_close - s)
        series[bar.day] = f - s
    return series


def signal_line(bars, period=9, *, fast=12, slow=26):
    """EMA of the close-based MACD line, defaulting to (12, 26, 9)."""
    if period < 1:
        raise ValueError("Signal period must be positive")
    signal = {}
    value = 0.0  # Both price EMAs start at the first close.
    for day, raw in macd_line(bars, fast, slow).items():
        value += 2 / (period + 1) * (raw - value)
        signal[day] = value
    return signal


def target(rule, value):
    if rule == "short":
        return -int(value < 0)
    if rule == "two_sided":
        return int(value > 0) - int(value < 0)
    if rule == "long_below":
        return int(value < 0)
    if rule == "long_above":
        return int(value > 0)
    if rule == "hold_short":
        return -1
    if rule == "hold_long":
        return 1
    raise ValueError(f"Unknown rule {rule}")


def simulate(bars, macd, rule="short", cap=1, base=BASE, start=PERP_START,
             market="perp", cost_bp=7, lag=1, borrow=0.0, weekly=False, separate=False,
             recovery_move=None, *, interval=DAY, signal_dates=None):
    """Price a fixed quantity from one signal change to the next.

    At midnight funding belongs to the old position. Exit first, update
    the loss counter, then open the new position. No size changes within
    a trade. A flat period leaves the next multiplier unchanged. With
    separate=True, a loss only increases the next entry on the same side.

    For intraday replays, interval is the marking step and signal_dates
    maps each execution bar to the open time of a completed signal candle.
    In that mode the legacy "days" field counts active bars.
    """
    if market not in ("perp", "spot") or cap < 1 or lag < 1 or base <= 0 or cost_bp < 0:
        raise ValueError("Invalid execution or sizing settings")
    if separate and recovery_move is not None:
        raise ValueError("Loss-based sizing uses one shared account")
    if interval.total_seconds() <= 0 or (signal_dates is not None and lag != 1):
        raise ValueError("Invalid bar interval or overlapping lag specifications")
    sample = [b for b in bars if b.day >= start]
    if not sample or sample[0].day != start:
        raise ValueError("Start day unavailable")
    fee = cost_bp / 10_000
    equity, qty, carry = 1.0, 0.0, 0.0
    sizes = {-1: 1, 1: 1} if separate else {0: 1}
    trades, daily = [], []
    trade = None
    for i, b in enumerate(sample):
        op, close = (b.perp_open, b.perp_close) if market == "perp" else (b.spot_open, b.spot_close)
        if op is None or close is None:
            raise ValueError("Missing execution price")
        signal_day = signal_dates[b.day] if signal_dates is not None else b.day - lag * interval
        if signal_day + interval > b.day:
            raise ValueError("Signal candle has not closed")
        line = macd[signal_day]
        direction = target(rule, line)
        review = not weekly or b.day.weekday() == 4
        if market == "perp":
            carry -= qty * b.funding_open

        def finish(price, at):
            gross = qty * (price - trade["price"])
            fees = fee * abs(qty) * (trade["price"] + price)
            pnl = gross + carry - fees
            trades.append(dict(**trade, exit_day=b.day, exit_at=at, exit_price=price,
                               gross=gross, fees=fees, carry=carry, pnl=pnl))
            return pnl

        if review and trade and (direction != trade["direction"] or weekly):
            pnl = finish(op, "open")
            equity += pnl
            key = trade["direction"] if separate else 0
            sizes[key] = next_multiplier(trade["multiplier"], pnl, base, cap, recovery_move)
            trade, qty, carry = None, 0.0, 0.0
        if review and not trade and direction:
            multiple = sizes[direction if separate else 0]
            qty = direction * base * multiple / op
            trade = dict(entry_day=b.day, signal_day=signal_day, macd=line, direction=direction,
                         multiplier=multiple, notional=base*multiple, qty=qty, price=op, days=0)
        if trade:
            trade["days"] += 1
            if market == "perp":
                carry -= qty * b.funding_later
            elif qty < 0:
                # Include elapsed time through any gaps in the early spot proxy.
                span = sample[i+1].day - b.day if i+1 < len(sample) else interval
                carry -= abs(qty) * close * borrow / 365 * (span / DAY)
        marked = equity
        if trade:
            marked += qty * (close - trade["price"]) + carry - fee * abs(qty) * trade["price"]
            if b.day == sample[-1].day:
                equity += finish(close, "close")
                marked = equity
        daily.append(dict(day=b.day, spot_close=b.spot_close, macd=line, equity=marked,
                          notional=trade["notional"] if trade else 0, quantity=qty))
    return trades, daily


def stats(trades, daily):
    high, dd, dd_btc = 1.0, 0, 0
    for day in daily:
        high = max(high, day["equity"])
        dd = min(dd, day["equity"]/high - 1)
        dd_btc = min(dd_btc, day["equity"]-high)
    p = [t["pnl"] for t in trades]
    streak = longest = 0
    peak_leverage, balance = 0.0, 1.0
    for trade, x in zip(trades, p):
        leverage = trade["notional"] / balance if balance > 0 else float("inf")
        peak_leverage = max(peak_leverage, leverage)
        balance += x
        streak = streak + 1 if x < 0 else 0
        longest = max(longest, streak)
    return dict(trades=len(p), active_days=sum(t["days"] for t in trades),
                avg_exposure=mean(d["notional"] for d in daily),
                peak_entry=max(d["notional"] for d in daily), peak_entry_leverage=peak_leverage,
                gross=sum(t["gross"] for t in trades), carry=sum(t["carry"] for t in trades),
                fees=sum(t["fees"] for t in trades), net_btc=sum(p), return_pct=sum(p)*100,
                max_dd_pct=dd*100, max_dd_btc=dd_btc,
                win_pct=100*sum(x > 0 for x in p)/len(p) if p else None,
                worst=min(p, default=None), best=max(p, default=None),
                minus_best=sum(p)-max(p) if p else None,
                minus_best_two=sum(sorted(p)[:-2]) if len(p) >= 2 else None,
                longest_losing_run=longest,
                min_equity=min(1., min(d["equity"] for d in daily)))


def study(bars, macd):
    rows, ledger, daily = [], [], {}
    for rule in ("short", "two_sided", "long_below", "long_above", "hold_short", "hold_long"):
        for cap in ((1, 2, 4) if rule in ("short", "two_sided", "long_above") else (1,)):
            sizing = "fixed" if cap == 1 else f"cap{cap}"
            trades, path = simulate(bars, macd, rule, cap)
            result = stats(trades, path)
            rows.append(dict(rule=rule, sizing=sizing, **result))
            ledger.extend(dict(rule=rule, sizing=sizing, **t) for t in trades)
            if rule in ("short", "two_sided"):
                for r in path:
                    line = daily.setdefault(r["day"], {k:r[k] for k in ("day","spot_close","macd")})
                    line[f"{rule}_{sizing}"] = r["equity"]
            if cap > 1 and result["active_days"]:
                # Retrospective comparison, unavailable for live sizing.
                matched = result["avg_exposure"] * len(path) / result["active_days"]
                control = simulate(bars, macd, rule, base=matched)
                rows.append(dict(rule=rule, sizing=f"matched{cap}", **stats(*control)))
    write("cta_summary.csv", rows)
    write("cta_daily.csv", list(daily.values()), digits=12)
    write("cta_trades.csv", ledger, digits=12)


def split_stats(trades):
    """Attribute net BTC P&L to the long and short trades in one account."""
    result = {}
    for name, direction in (("long", 1), ("short", -1)):
        subset = [t for t in trades if t["direction"] == direction]
        days = sum(t["days"] for t in subset)
        exposure = sum(t["days"] * t["notional"] for t in subset)
        result[name + "_trades"] = len(subset)
        result[name + "_wins"] = sum(t["pnl"] > 0 for t in subset)
        result[name + "_days"] = days
        result[name + "_avg_size"] = exposure / days if days else 0
        result[name + "_btc"] = sum(t["pnl"] for t in subset)
    return result


def two_sided(bars, line):
    """Daily reversals, with comparisons on identical signals and costs."""
    scenarios = [("fixed", 1, False), ("shared2", 2, False), ("separate2", 2, True),
                 ("shared4", 4, False), ("separate4", 4, True)]
    longs = simulate(bars, line, "long_above")[1]
    shorts = simulate(bars, line, "short")[1]
    daily = [dict(day=l["day"], long_btc=l["equity"]-1, short_btc=s["equity"]-1)
             for l, s in zip(longs, shorts, strict=True)]
    summary, ledger = [], []
    for name, cap, separate in scenarios:
        trades, path = simulate(bars, line, "two_sided", cap, separate=separate)
        split = split_stats(trades)
        # Match time-weighted entry notionals separately for positive and
        # negative periods. This benchmark uses the whole sample in hindsight.
        control = sum(split[k+"_avg_size"] / BASE * daily[-1][k+"_btc"]
                      for k in ("long", "short"))
        summary.append(dict(sizing=name, **split, **stats(trades, path),
                            side_matched_net_btc=control))
        ledger.extend(dict(sizing=name, **t) for t in trades)
        for day, point in zip(daily, path, strict=True):
            day[name] = point["equity"]
    write("two_sided_summary.csv", summary, digits=10)
    write("two_sided_daily.csv", daily, digits=12)
    write("two_sided_trades.csv", ledger, digits=12)
    return summary


def order_check(trades, cap, trials=10000, recovery_move=None):
    """Shuffle whole trades within direction, holding long/short slots fixed."""
    rng = Random(20261217)
    returns = [(t["days"], t["pnl"]) for t in trades]
    days = sum(d for d, _ in returns)
    fixed = sum(p for _, p in returns)
    if not days:
        raise ValueError("No completed trades")

    def excess(order):
        size = 1
        gross_days = total = 0
        for d, pnl in order:
            gross_days += d * size
            total += size * pnl
            size = next_multiplier(size, pnl * size, BASE, cap, recovery_move)
        return total - fixed * gross_days / days

    observed = excess(returns)
    groups = {side: [r for t, r in zip(trades, returns) if t["direction"] == side]
              for side in (-1, 1)}
    exceed = 0
    for _ in range(trials):
        for pairs in groups.values():
            rng.shuffle(pairs)
        pool = {k: iter(v) for k, v in groups.items()}
        shuffled = (next(pool[t["direction"]]) for t in trades)
        exceed += excess(shuffled) >= observed - 1e-12
    return dict(observed_gain_btc=observed, shuffles=trials, as_good_pct=100*exceed/trials)


def checks(bars, line):
    cases = [
        ("perp baseline", {}, bars),
        ("perp 15 bp", dict(cost_bp=15), bars),
        ("perp extra 1d lag", dict(lag=2), bars),
        ("perp Friday to Friday", dict(weekly=True), bars),
        ("spot through May 2023", dict(market="spot", start=SPOT_START, cost_bp=5),
         [b for b in bars if b.day < PERP_START]),
        ("spot full", dict(market="spot", start=SPOT_START, cost_bp=5), bars),
        ("spot 5pct borrow", dict(market="spot", start=SPOT_START, cost_bp=5, borrow=.05), bars),
        ("spot extra 1d lag", dict(market="spot", start=SPOT_START, cost_bp=5, lag=2), bars),
    ]
    rows, order = [], []
    for label, kwargs, sample in cases:
        for rule in ("short", "two_sided"):
            for cap in (1, 2, 4):
                trades, path = simulate(sample, line, rule, cap, **kwargs)
                rows.append(dict(scenario=label, start=path[0]["day"], end=path[-1]["day"],
                                 rule=rule, cap=cap, **stats(trades, path), **split_stats(trades)))
                if label == "perp baseline" and cap == 1 and trades:
                    for m in (2, 4):
                        order.append(dict(rule=rule, cap=m, **order_check(trades, m)))
        for cap in (2, 4):
            trades, path = simulate(sample, line, "two_sided", cap, separate=True, **kwargs)
            rows.append(dict(scenario=label, start=path[0]["day"], end=path[-1]["day"],
                             rule="two_sided_separate", cap=cap, **stats(trades, path),
                             **split_stats(trades)))
    write("cta_checks.csv", rows)
    write("cta_order.csv", order)


def signal_study(bars, line):
    """Single account with strictly sequential long and short trades."""
    raw = macd_line(bars)
    daily, summary, ledger = [], [], []
    for name, cap, move in SIGNAL_CASES:
        trades, path = simulate(bars, line, "two_sided", cap, recovery_move=move)
        result = stats(trades, path)
        if name == "fixed":
            daily = [dict(day=r["day"], spot_close=r["spot_close"], signal_day=r["day"]-DAY,
                          macd_line=raw[r["day"]-DAY], signal_line=r["macd"],
                          direction=target("two_sided", r["macd"])) for r in path]
        for day, point in zip(daily, path, strict=True):
            day[name] = point["equity"]
        # Constant entry size with equal BTC-notional days, known only in hindsight.
        active = result["active_days"]
        matched = result["avg_exposure"] * len(path) / active if active else BASE
        control = stats(*simulate(bars, line, "two_sided", base=matched))
        summary.append(dict(sizing=name, cap=cap, reference_move=move,
                            **split_stats(trades), **result,
                            matched_size=matched, matched_return_pct=control["return_pct"],
                            matched_dd_pct=control["max_dd_pct"]))
        previous = None
        for trade in trades:
            record = trade.copy()
            record["signal_line"] = record.pop("macd")
            ledger.append(dict(sizing=name, previous_net_btc=previous, **record))
            previous = trade["pnl"]
    write("signal_summary.csv", summary, digits=10)
    write("signal_daily.csv", daily, digits=12)
    write("signal_trades.csv", ledger, digits=12)
    return summary


def signal_checks(bars, line):
    """Apply the same rules across timing, cost, sizing and historical variants."""
    cases = [
        ("perp baseline", {}, bars),
        ("perp 15 bp", dict(cost_bp=15), bars),
        ("perp extra 1d lag", dict(lag=2), bars),
        ("perp Friday to Friday", dict(weekly=True), bars),
        ("spot through May 2023", dict(market="spot", start=SPOT_START, cost_bp=5, borrow=.05),
         [b for b in bars if b.day < PERP_START]),
    ]
    rows = []
    for label, kwargs, sample in cases:
        for name, cap, move in SIGNAL_CASES:
            trades, path = simulate(sample, line, "two_sided", cap, recovery_move=move, **kwargs)
            rows.append(dict(scenario=label, start=path[0]["day"], end=path[-1]["day"],
                             sizing=name, cap=cap, reference_move=move, **stats(trades, path)))
    for name, cap, default in SIGNAL_CASES:
        if default is None:
            continue
        for move in (.025, .10):
            trades, path = simulate(bars, line, "two_sided", cap, recovery_move=move)
            rows.append(dict(scenario="perp reference move", start=path[0]["day"],
                             end=path[-1]["day"], sizing=name, cap=cap,
                             reference_move=move, **stats(trades, path)))

    fixed, _ = simulate(bars, line, "two_sided")
    order = [dict(sizing=name, **order_check(fixed, cap, recovery_move=move))
             for name, cap, move in SIGNAL_CASES if cap > 1]
    write("signal_checks.csv", rows, digits=10)
    write("signal_order.csv", order, digits=10)


def signal(bars):
    value = signal_line(bars)[bars[-1].day]
    both = {1: "long", 0: "flat", -1: "short"}[target("two_sided", value)]
    return (f"{bars[-1].day} UTC spot close {bars[-1].spot_close:.8f}, "
            f"MACD signal line (12,26,9) {value:+.10f}. "
            f"{bars[-1].day + DAY} UTC target {both} ETH/BTC.")


def latest():
    """Update only the spot indicator in memory, ignoring any live daily candle."""
    today = datetime.now(UTC).date()
    bars = [b for b in load_bars() if b.day < today]
    start = bars[-1].day + DAY
    if start < today:
        quotes = fetch_daily(SPOT, start, today)
        while start < today:
            op, close = quotes[start]
            bars.append(Bar(start, op, close, None, None, None, None))
            start += DAY
    return signal(bars)


def run_legacy():
    OUT.mkdir(exist_ok=True)
    bars = load_bars()
    line = macd_line(bars)
    study(bars, line)
    two_sided(bars, line)
    checks(bars, line)
    cta_options.run(line)
    print((OUT/"cta_summary.csv").read_text())
    print("Two-sided daily performance by sizing rule")
    print((OUT/"two_sided_summary.csv").read_text())


def run():
    OUT.mkdir(exist_ok=True)
    bars = load_bars()
    line = signal_line(bars)
    signal_study(bars, line)
    signal_checks(bars, line)
    cta_options.run_signal(line)
    print((OUT/"signal_summary.csv").read_text())
    print(signal(bars))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--latest", action="store_true", help="Show the last complete UTC signal only")
    actions.add_argument("--legacy", action="store_true", help="Recreate earlier raw MACD studies")
    args = parser.parse_args()
    if args.latest:
        print(latest())
    elif args.legacy:
        run_legacy()
    else:
        run()
