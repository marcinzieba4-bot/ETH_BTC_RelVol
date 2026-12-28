"""Daily ETH/BTC MACD signal line: first at one constant size, then with recovery sizing.

Signal: 9-day EMA of EMA(12) - EMA(26) on the daily spot close. Long above zero, short
below, traded at the next 00:00 UTC open. Everything is in BTC on a 1 BTC account.

  fixed      0.25 BTC of ETH/BTC per trade, whatever happened before
  recovery   0.50 BTC after a loss, back to 0.25 at the first open after a daily close
             at the account's previous high. Never more than 0.50.

Execution prices and carry: spot with the ETHUSDT minus BTCUSDT perpetual funding until
May 2023 (5% a year against either side before 2020, when no funding files exist), then
the ETHBTC perpetual with its own funding. 10 bp per fill, enough for two legs.
"""
import csv
from collections import namedtuple
from concurrent.futures import ProcessPoolExecutor
from datetime import date, timedelta
from math import sqrt
from statistics import fmean, median, stdev

import cta
import h4
from cta_data import DAY, PERP_START
from research import write

START, COST, BASE, CAP, ASSUMED = date(2019, 1, 1), 10, cta.BASE, 2, .05
Day = namedtuple("Day", "day spot_close open close carry_midnight carry_later assumed")
PERIODS = (("Jun 2016 – 2018", date(2016, 6, 1), date(2019, 1, 1)), ("2019 – 2022", START, date(2023, 1, 1)),
           ("2023 – now", date(2023, 1, 1), None), ("2019 – now", START, None), ("2019 – May 2023", START, PERP_START))


def load(live=()):
    """Carry is in BTC per ETH held long. Live days follow the frozen files."""
    days = []
    with open("data/ethbtc_early.csv") as stream:
        for r in csv.DictReader(stream):
            o, c, known = float(r["open"]), float(r["close"]), r["net_funding_later"] != ""
            days.append(Day(date.fromisoformat(r["day"]), c, o, c, o * float(r["net_funding_midnight"]) if known else 0.,
                            c * float(r["net_funding_later"]) if known else 0., 0. if known else ASSUMED))
    days += [Day(b.day, b.spot_close, b.perp_open, b.perp_close, b.funding_open, b.funding_later, 0.) for b in cta.load_bars() if b.day >= PERP_START]
    days += live
    for a, b in zip(days, days[1:]):
        if b.day - a.day != DAY:
            raise ValueError(f"Gap before {b.day}")
    return days


def sizing(goal, multiple, peak, balance, pnl, cap):
    """Next size after a realized result. goal is the high that was lost, or None."""
    if cap == 1:
        return None, 1
    if goal is None and pnl < 0:
        goal = peak
    if goal is not None and balance >= goal:
        return None, 1
    return goal, min(cap, 2 * multiple) if pnl < 0 else multiple


def simulate(days, line, start=START, stop=None, cap=1, trim=True, cost_bp=COST, lag=1, base=BASE):
    """Return (trades, path). The last trade is open and carries no exit fee."""
    fee, balance, multiple, peak, goal, marked = cost_bp / 10000, 1., 1, 1., None, 1.
    trade, trades, path = None, [], []
    first = (start - days[0].day).days
    last = min(len(days), (stop - days[0].day).days) if stop else len(days)

    def close(d, reason):
        nonlocal balance, goal, multiple, trade
        gross, fees = trade["qty"] * (d.open - trade["price"]), fee * abs(trade["qty"]) * (trade["price"] + d.open)
        pnl = gross + trade["carry"] - fees
        balance += pnl
        trades.append(dict(trade, closed=d.day, exit=d.open, why_out=reason, gross=gross, fees=fees, pnl=pnl))
        goal, multiple = (None, 1) if reason == "high" else sizing(goal, multiple, peak, balance, pnl, cap)
        trade = None

    for i in range(first, last):
        d = days[i]
        side = cta.target("two_sided", line[days[i - lag].day])
        reason = "signal"
        if trade:
            trade["carry"] -= trade["qty"] * d.carry_midnight  # belongs to the old position
            if trade["side"] != side:
                close(d, "signal")
            elif trim and goal is not None and marked >= goal:
                close(d, reason := "high")
        if not trade and side:
            size = base * multiple
            trade = dict(opened=d.day, side=side, why_in=reason, size_x=multiple, notional=size, qty=side * size / d.open,
                         price=d.open, carry=0., goal=goal)
        marked = balance
        if trade:
            trade["carry"] -= trade["qty"] * d.carry_later + abs(trade["qty"]) * d.close * d.assumed / 365
            marked += trade["qty"] * (d.close - trade["price"]) + trade["carry"] - fee * trade["notional"]
        peak = max(peak, marked)
        path.append(dict(day=d.day, equity=marked, notional=trade["notional"] if trade else 0., side=trade["side"] if trade else 0,
                         size_x=trade["size_x"] if trade else 0, goal=goal, peak=peak, balance=balance))
    if trade:
        gross, fees = trade["qty"] * (d.close - trade["price"]), fee * trade["notional"]
        trades.append(dict(trade, closed=None, exit=d.close, why_out="open", gross=gross, fees=fees, pnl=gross + trade["carry"] - fees))
    if abs(path[-1]["equity"] - 1 - sum(t["pnl"] for t in trades)) > 1e-9:
        raise ArithmeticError("Trades do not add up to the account")
    return trades, path


def metrics(trades, path):
    values = [1.] + [p["equity"] for p in path]
    high, at, dd, wait = 1., path[0]["day"] - DAY, 0., 0
    for p in path:
        if p["equity"] >= high:
            high, at = p["equity"], p["day"]
        dd, wait = min(dd, p["equity"] / high - 1), max(wait, (p["day"] - at).days)
    moves = [b - a for a, b in zip(values, values[1:])]
    years, last = len(path) / 365.25, values[-1]
    trends = []
    for t in trades:  # a cut back to normal size continues the same trend
        trends.append(t["pnl"]) if t["why_in"] == "signal" else trends.__setitem__(-1, trends[-1] + t["pnl"])
    done = [t for t in trades if t["closed"]]
    cagr = 100 * (last ** (1 / years) - 1) if last > 0 else -100.
    return dict(return_pct=100 * (last - 1), cagr_pct=cagr, max_dd_pct=100 * dd, calmar=cagr / -(100 * dd) if dd else 0.,
                sharpe=fmean(moves) / stdev(moves) * sqrt(365.25) if len(moves) > 1 and stdev(moves) else 0., longest_wait_days=wait, high=high, high_day=at.isoformat(),
                drawdown_now_pct=100 * (last / high - 1), trades=len(done), wins=sum(t["pnl"] > 0 for t in done), trends=len(trends),
                top_two_btc=sum(sorted(trends)[-2:]), rest_btc=sum(sorted(trends)[:-2]), avg_size_x=fmean(p["notional"] for p in path) / BASE,
                fees_btc=sum(t["fees"] for t in trades), carry_btc=sum(t["carry"] for t in trades))


RULES = (("fixed", dict(cap=1)), ("recovery", dict(cap=CAP)))
NAMED = (("signal line above zero", 12, 26, 9), ("MACD line above zero", 12, 26, 9), ("MACD line above signal line", 12, 26, 9))


def cell(job):
    kind, fast, slow, period = job
    days = load()
    line = cta.signal_line(days, period, fast=fast, slow=slow)
    if kind != NAMED[0][0]:
        raw = cta.macd_line(days, fast, slow)
        line = raw if kind == NAMED[1][0] else {d: raw[d] - line[d] for d in raw}
    row = dict(rule=kind, fast=fast, slow=slow, signal=period)
    for name, a, z in PERIODS[:4]:
        trades, path = simulate(days, line, a, z)
        row[name] = metrics(trades, path)["return_pct"]
    return row


def delayed(days, hour):
    """The same days, but every trade is done at this UTC hour (spot before June 2023)."""
    prices = {}
    for b in h4.load():
        prices.setdefault(b.day.date(), {})[b.day.hour] = b.spot_open if b.day.date() < PERP_START else b.perp_open
    result = []
    for d in days:
        p = prices.get(d.day)
        # An exchange outage moves the trade to the next candle, or to the day's last one.
        result.append(d._replace(open=p[min((h for h in p if h >= hour), default=max(p))]) if p else d)
    return result


def years(path):
    last, table = 1., {}
    for p in path:
        table.setdefault(p["day"].year, [last, 0.])[1] = last = p["equity"]
    return {y: 100 * (b / a - 1) for y, (a, b) in table.items()}


def study():
    days = load()
    line = cta.signal_line(days)
    rows = []
    variants = RULES + (("double until the signal turns", dict(cap=CAP, trim=False)), ("recovery, up to 4x", dict(cap=4)),
                        ("fixed, one day late", dict(cap=1, lag=2)), ("recovery, one day late", dict(cap=CAP, lag=2)),
                        ("fixed, 20 bp", dict(cap=1, cost_bp=20)), ("recovery, 20 bp", dict(cap=CAP, cost_bp=20)))
    for name, a, z in PERIODS:
        for rule, options in variants:
            rows.append(dict(period=name, start=a, rule=rule, **metrics(*simulate(days, line, a, z, **options))))
            if rule == "recovery":  # is it the timing of the doubling, or just a bigger position?
                same = BASE * rows[-1]["avg_size_x"]
                rows.append(dict(period=name, start=a, rule="fixed, recovery's average size", **metrics(*simulate(days, line, a, z, base=same))))
    write("daily_periods.csv", rows, digits=6)

    jobs = [(NAMED[0][0], f, s, g) for f in (5, 8, 12, 16, 20, 30) for s in (20, 26, 35, 50, 75, 100) if s > 1.4 * f for g in (3, 5, 9, 14, 20, 30)]
    with ProcessPoolExecutor() as pool:
        grid = list(pool.map(cell, jobs + list(NAMED[1:]), chunksize=6))
    write("daily_grid.csv", grid, digits=4)

    delay = []
    for hour in range(0, 24, 4):
        late = delayed(days, hour)
        for rule, options in RULES:
            delay.append(dict(trade_hour_utc=hour, rule=rule, **{name: metrics(*simulate(late, line, a, z, **options))["return_pct"]
                                                               for name, a, z in PERIODS[1:4]}))
    write("daily_delay.csv", delay, digits=4)

    # Two accounts: June 2016 to 2018 and January 2019 onward.
    early = {rule: simulate(days, line, *PERIODS[0][1:], **options)[1] for rule, options in RULES}
    main_run = {rule: simulate(days, line, **options) for rule, options in RULES}
    write("daily_early_equity.csv", [dict(date=a["day"], fixed_btc=a["equity"], recovery_btc=b["equity"], eth_btc=days[(a["day"] - days[0].day).days].close, side=a["side"])
                                     for i, (a, b) in enumerate(zip(early["fixed"], early["recovery"])) if i % 7 == 0 or i == len(early["fixed"]) - 1], digits=6)
    write("daily_years.csv", [dict(year=y, fixed=f, recovery=years(source["recovery"])[y])
                              for source in (early, {k: v[1] for k, v in main_run.items()}) for y, f in years(source["fixed"]).items()], digits=4)
    write("daily_trades.csv", [dict(rule=rule, **{k: v for k, v in t.items() if k != "goal"}) for rule in main_run for t in main_run[rule][0]], digits=8)

    starts = []
    for year in range(2019, 2025):
        for month in range(1, 13):
            a = date(year, month, 1)
            z = a + timedelta(days=730)
            row = dict(start=a)
            for rule, options in RULES:
                m = metrics(*simulate(days, line, a, z, **options))
                row.update({f"{rule}_{k}": m[k] for k in ("return_pct", "max_dd_pct", "longest_wait_days")})
            starts.append(row)
    write("daily_starts.csv", starts, digits=4)

    for r in rows:
        if r["rule"] in dict(RULES) or r["period"] == "2019 – now":
            print(f'{r["period"]:17}{r["rule"]:32}{r["return_pct"]:8.1f}%  dd {r["max_dd_pct"]:6.1f}%  wait {r["longest_wait_days"]:5}  sharpe {r["sharpe"]:5.2f}')
    print({p[0]: f'{sum(g[p[0]] > 0 for g in grid[:len(jobs)])}/{len(jobs)} settings positive' for p in PERIODS[:4]}, *grid[len(jobs):], sep="\n")
    print(*delay, sep="\n")
    pick = lambda k: [s[k] for s in starts]  # noqa: E731
    print({k: round(median(pick(k)), 1) for k in starts[0] if k != "start"}, "worst dd", min(pick("fixed_max_dd_pct")), min(pick("recovery_max_dd_pct")),
          "longer wait", sum(s["recovery_longest_wait_days"] > s["fixed_longest_wait_days"] for s in starts))


if __name__ == "__main__":
    study()
