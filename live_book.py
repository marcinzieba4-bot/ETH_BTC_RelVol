"""The published ETH/BTC Trend model book, its live journal and today's signal.

Rules (fixed on 18 Dec 2026, see EQUITY_HIGH.md): slow four-hour MACD signal line
(72, 156, 54) on spot ETHBTC, long above zero and short below zero on the Binance
ETHBTC perpetual, 0.25 BTC per 1 BTC of starting capital, doubled once after a
loss until the previous equity high is restored, 3 bp per fill plus funding.

The journal is append-only. nav.csv keeps what was recorded on the day. When later
data (usually official funding) change a recorded day, revisions.csv says by how much.
"""
import csv
import json
from datetime import UTC, date, datetime
from math import sqrt
from pathlib import Path
from statistics import fmean, stdev

import adaptive
import calmar
import cta
import h4
import live_data
import recovery
import recovery_data
from cta_data import DAY, PERP_START
from h4 import STEP

LIVE = Path("live")
FROZEN = date(2026, 12, 17)      # last day the rules were chosen on
PUBLISHED = date(2026, 12, 28)   # earlier forward days were filled in on this date
MODEL, CAP, COST = "double2", 2, 3
NAV = ("date", "equity_btc", "day_pct", "forward_pct", "direction", "size_x", "eth_btc", "funding", "recorded_at")
SIGNALS = ("run_at", "bar_close", "eth_btc", "signal_line", "signal", "book_through", "book_position",
           "size_x", "entry", "target", "level_7d", "action")
REVISIONS = ("date", "recorded_btc", "recomputed_btc", "noted_at")
SIDE = {1: "LONG", -1: "SHORT", 0: "FLAT"}


def market(rows, spot):
    """Study sample plus live bars. Spot-only bars after the last perpetual day feed the signal."""
    base = h4.load()
    ranges = recovery_data.load()
    live = []
    for r in rows:
        t = datetime.fromisoformat(r["time"])
        live.append(cta.Bar(t, *(float(r[k]) for k in ("spot_open", "spot_close", "perp_open", "perp_close", "funding_open")), 0.))
        ranges[t] = float(r["perp_high"]), float(r["perp_low"])
    full = base + live
    latest = [cta.Bar(t, *spot[t], None, None, None, None) for t in sorted(spot) if t > full[-1].day]
    signal = full + latest
    for a, b in zip(signal[-len(live) - len(latest) - 1:], signal[-len(live) - len(latest):]):
        if b.day - a.day != STEP:
            raise ValueError(f"Gap in spot candles before {b.day}")
    return full, signal, ranges


def emas(bars, spans=(72, 156, 54)):
    """Final (fast, slow, signal) state of the same recursion as cta.signal_line."""
    f = s = bars[0].spot_close
    g = 0.
    kf, ks, kg = (2 / (n + 1) for n in spans)
    for b in bars:
        f += kf * (b.spot_close - f)
        s += ks * (b.spot_close - s)
        g += kg * (f - s - g)
    return f, s, g


def step(state, price, spans=(72, 156, 54)):
    f, s, g = state
    kf, ks, kg = (2 / (n + 1) for n in spans)
    f += kf * (price - f)
    s += ks * (price - s)
    return f, s, g + kg * (f - s - g)


def held(state, price, bars):
    for _ in range(bars):
        state = step(state, price)
    return state[2]


def flip_level(state, bars):
    """Price that puts the signal line at zero if held from now for this many bars."""
    at0, at1 = held(state, 0., bars), held(state, 1., bars)
    return -at0 / (at1 - at0)


def bars_to_flip(state, price, limit=360):
    side = cta.target("two_sided", state[2])
    for n in range(1, limit + 1):
        state = step(state, price)
        if cta.target("two_sided", state[2]) != side:
            return n
    return None


def run(sample, ranges, signal, cap=CAP, mode="resume", rule="high", cost=COST):
    trades, path = recovery.simulate(sample, ranges, signal, cap, None, cost, mode, exit_rule=rule)
    last = trades[-1]
    if last["exit_reason"] == "cutoff":
        # The simulator closes at the end of the data. The position is still open here,
        # so mark it like every other bar: entry fee paid, exit fee not yet due.
        path[-1]["equity"] += cost / 10000 * abs(last["qty"]) * last["exit_price"]
    return trades, path


def closes(path):
    """Equity at each UTC day's end."""
    return {p["day"].date(): p["equity"] for p in path if (p["day"] + STEP).hour == 0}


def metrics(path, trades):
    values = [1.] + [p["equity"] for p in path]
    days = (path[-1]["day"] + STEP - path[0]["day"]) / DAY
    perf = calmar.performance(values, days)
    risk = adaptive.recovery_metrics(path, perf["max_dd_pct"])
    daily = [1.] + list(closes(path).values())
    returns = [b / a - 1 for a, b in zip(daily, daily[1:])]
    done = [t for t in trades if t["exit_reason"] != "cutoff"]
    trends = calmar.trend_results(trades)
    return dict(perf, return_pct=100 * (values[-1] - 1), sharpe=fmean(returns) / stdev(returns) * sqrt(365.25),
                longest_below_high_days=risk["longest_drawdown_days"], drawdown_now_pct=risk["end_drawdown_pct"],
                days_below_high_now=risk["open_drawdown_days"], trades=len(done), trends=trends["trends"],
                wins=sum(t["pnl"] > 0 for t in done), targets=sum(t["exit_reason"] == "target" for t in done),
                top_two_trends_btc=trends["top_two_trends_btc"], rest_btc=trends["net_ex_top_two_trends_btc"],
                fees_btc=sum(t["fees"] for t in trades), funding_btc=sum(t["carry"] for t in trades))


def since(day_equity, start):
    """Return since the close before `start`."""
    before = [v for d, v in day_equity.items() if d < start]
    return 100 * (list(day_equity.values())[-1] / (before[-1] if before else 1.) - 1)


def periods(day_equity, through):
    """Percent returns in BTC to the last marked day."""
    year_ago = through.replace(year=through.year - 1, day=min(through.day, 28) if through.month == 2 else through.day)
    return dict(mtd=since(day_equity, through.replace(day=1)),
                qtd=since(day_equity, through.replace(month=3 * ((through.month - 1) // 3) + 1, day=1)),
                ytd=since(day_equity, through.replace(month=1, day=1)), last_12m=since(day_equity, year_ago + DAY),
                forward=since(day_equity, FROZEN + DAY), all=since(day_equity, PERP_START))


def months(day_equity):
    table, previous, last = {}, 1., None
    for d, v in day_equity.items():
        if last and (d.year, d.month) != (last.year, last.month):
            previous = day_equity[last]
        table.setdefault(d.year, {})[d.month] = 100 * (v / previous - 1)
        last = d
    return table


def plan(book, now_side, spot_now):
    """What the rules say to do, in words."""
    p = book["position"]
    side = SIDE[now_side]
    if p["direction"] != now_side:
        return (f"Signal turned {side}: close the {SIDE[p['direction']]} and open {side} ETH/BTC at the next four-hour open. "
                "The book records the fill when tomorrow's perpetual prices are published.")
    if p["target"] and (spot_now - p["target"]) * p["direction"] >= 0:
        return f"ETH/BTC is through the {p['target']:.6f} target: the enlarged position closes and reopens at normal size."
    if p["target"]:
        return f"Hold {side} at double size with a take-profit order at {p['target']:.6f}, then reopen at normal size."
    return f"Hold {side} at normal size. No order to place until the signal line crosses zero."


def build(rows, spot, now=None):
    now = now or datetime.now(UTC)
    full, signal_bars, ranges = market(rows, spot)
    line = cta.signal_line(signal_bars, fast=72, slow=156, period=54)
    prior = {b.day: a.day for a, b in zip(signal_bars, signal_bars[1:])}
    sample = [b for b in full if b.day.date() >= PERP_START]
    signal = line, prior
    trades, path = run(sample, ranges, signal)
    fixed_trades, fixed_path = run(sample, ranges, signal, cap=1, mode="hold", rule="loss")
    eq, fixed = closes(path), closes(fixed_path)
    through = sample[-1].day.date()

    bar = signal_bars[-1]
    state = emas(signal_bars)
    if abs(state[2] - line[bar.day]) > 1e-15:
        raise ArithmeticError("Signal recursion disagrees with the study's signal line")
    side = cta.target("two_sided", state[2])
    # When did the current direction start?
    start = bar.day
    for b in reversed(signal_bars):
        if cta.target("two_sided", line[b.day]) != side:
            break
        start = b.day

    held_trade = trades[-1] if trades[-1]["exit_reason"] == "cutoff" else None
    if held_trade:
        t = held_trade
        position = dict(direction=t["direction"], size_x=t["multiplier"], notional_btc=t["notional"], eth=abs(t["qty"]),
                        entry=t["price"], opened=t["entry_day"].isoformat(), entry_reason=t["entry_reason"],
                        mark=t["exit_price"], open_pnl_btc=t["pnl"] + COST / 10000 * abs(t["qty"]) * t["exit_price"],
                        target=t["limit_price"], recovery_high=t["recovery_high"])
    else:
        position = dict(direction=0, size_x=0, notional_btc=0., eth=0., entry=None, opened=None, entry_reason=None,
                        mark=sample[-1].perp_close, open_pnl_btc=0., target=None, recovery_high=None)
    price = bar.spot_close
    moves = [dict(move_pct=m, price=price * (1 + m / 100), days=(n * 4 / 24 if (n := bars_to_flip(state, price * (1 + m / 100))) else None))
             for m in ((-3, -5, -10, -15) if side > 0 else (3, 5, 10, 15))]
    days_before = sum(d <= FROZEN for d in eq)
    book = dict(
        through=through.isoformat(), generated_at=now.isoformat(timespec="seconds"), equity_btc=eq[through],
        position=position,
        signal=dict(side=side, name=SIDE[side], value=state[2], bar_close=(bar.day + STEP).isoformat(), eth_btc=price,
                    since=(start + STEP).isoformat(), level_7d=flip_level(state, 42),
                    rising=state[2] > line[signal_bars[-7].day], moves=moves),
        performance=periods(eq, through), fixed_performance=periods(fixed, through), forward_days=len(eq) - days_before,
        stats=metrics(path, trades), fixed_stats=metrics(fixed_path, fixed_trades), months=months(eq),
        estimated_funding_from=next((r["time"][:10] for r in rows if r["funding_src"] == "est"), None))
    book["action"] = plan(book, side, price)
    return book, trades, sample, eq, fixed


# ---------------------------------------------------------------- journal
def read(name):
    p = LIVE / name
    if not p.exists():
        return []
    with p.open() as stream:
        return list(csv.DictReader(stream))


def save(name, fields, rows):
    LIVE.mkdir(exist_ok=True)
    with (LIVE / name).open("w", newline="") as stream:
        w = csv.DictWriter(stream, fields, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def journal(book, trades, eq, rows, sample_close):
    """Append new days and this run's signal. Never rewrite a recorded line."""
    stamp = book["generated_at"]
    nav, revisions = read("nav.csv"), read("revisions.csv")
    known = {r["date"]: float(r["equity_btc"]) for r in nav}
    known.update({r["date"]: float(r["recomputed_btc"]) for r in revisions})
    fresh = 0
    for d, value in known.items():
        now_value = eq[date.fromisoformat(d)]
        if abs(now_value - value) > 1e-6:
            revisions.append(dict(date=d, recorded_btc=f"{value:.8f}", recomputed_btc=f"{now_value:.8f}", noted_at=stamp))
            fresh += 1
    funding = {}
    for r in rows:
        funding.setdefault(r["time"][:10], set()).add(r["funding_src"])
    days = sorted(eq)
    for before, d in zip(days, days[1:]):
        if d <= FROZEN or d.isoformat() in known:
            continue
        end = datetime(d.year, d.month, d.day, tzinfo=UTC) + DAY
        t = next((t for t in trades if t["entry_day"] < end and (t["exit_day"] >= end or t["exit_reason"] == "cutoff")), None)
        nav.append(dict(date=d.isoformat(), equity_btc=f"{eq[d]:.8f}", day_pct=f"{100 * (eq[d] / eq[before] - 1):.4f}",
                        forward_pct=f"{100 * (eq[d] / eq[FROZEN] - 1):.4f}", direction=SIDE[t["direction"] if t else 0],
                        size_x=t["multiplier"] if t else 0, eth_btc=sample_close[d],
                        funding="est" if "est" in funding[d.isoformat()] else "official", recorded_at=stamp))
    save("nav.csv", NAV, nav)
    save("revisions.csv", REVISIONS, revisions)
    signals = read("signals.csv")
    s, p = book["signal"], book["position"]
    if not signals or (signals[-1]["bar_close"], signals[-1]["book_through"]) != (s["bar_close"], book["through"]):
        signals.append(dict(run_at=stamp, bar_close=s["bar_close"], eth_btc=s["eth_btc"], signal_line=f"{s['value']:.9f}",
                            signal=s["name"], book_through=book["through"], book_position=SIDE[p["direction"]],
                            size_x=p["size_x"], entry=p["entry"], target=p["target"] or "",
                            level_7d=f"{s['level_7d']:.6f}", action=book["action"]))
    save("signals.csv", SIGNALS, signals)
    ledger = [dict(opened=t["entry_day"].isoformat(), side=SIDE[t["direction"]], why_in="signal" if t["entry_reason"] == "signal" else "back to normal size",
                   size_x=t["multiplier"], notional_btc=t["notional"], eth=f"{abs(t['qty']):.4f}", entry=t["price"],
                   closed="" if t["exit_reason"] == "cutoff" else t["exit_day"].isoformat(),
                   exit="" if t["exit_reason"] == "cutoff" else t["exit_price"],
                   why_out={"cutoff": "open", "target": "previous high restored", "signal": "signal turned"}[t["exit_reason"]],
                   price_pnl_btc=f"{t['gross']:.8f}", funding_btc=f"{t['carry']:.8f}", fees_btc=f"{t['fees']:.8f}",
                   net_btc=f"{t['pnl']:.8f}") for t in trades]
    save("trades.csv", list(ledger[0]), ledger)
    book["revisions_this_run"] = fresh
    return book


def main(now=None):
    rows, spot, notes = live_data.update(now)
    book, trades, sample, eq, fixed = build(rows, spot, now)
    marks = {r["time"][:10]: r["perp_close"] for r in rows if r["time"][11:13] == "20"}
    journal(book, trades, eq, rows, {date.fromisoformat(d): v for d, v in marks.items()})
    book["notes"] = notes
    (LIVE / "state.json").write_text(json.dumps(book, indent=1, ensure_ascii=False) + "\n")
    ratio = {b.day.date(): b.perp_close for b in sample}
    sides = {}
    for t in trades:
        d = t["entry_day"].date()
        while d <= (t["exit_day"] - STEP).date():
            sides[d] = t["direction"]
            d += DAY
    save("equity.csv", ("date", "equity_btc", "fixed_btc", "eth_btc", "side"),
         [dict(date=d.isoformat(), equity_btc=f"{eq[d]:.6f}", fixed_btc=f"{fixed[d]:.6f}", eth_btc=ratio[d],
               side=sides.get(d, 0)) for d in sorted(eq)])
    return book, trades


if __name__ == "__main__":
    b, _ = main()
    print(json.dumps({k: b[k] for k in ("through", "equity_btc", "position", "signal", "performance", "action", "stats", "fixed_stats")}, indent=1))
