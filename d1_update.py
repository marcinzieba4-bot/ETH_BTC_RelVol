"""Daily ETHBTC signal line from 2023. Keep the older frozen studies reproducible."""
import argparse
import csv
from datetime import UTC, date, datetime
from pathlib import Path

import calmar
import cta
import cta_data as source
import h4
import h4_data
import monthly
import monthly_data
import wings
from research import OUT, write
from sizing import SIGNAL_CASES

START = date(2023, 1, 1)
END = date(2026, 12, 27)
SUPPLEMENT = Path("data/d1_december_bars.csv")
OPTIONS = Path("data/d1_december_options.csv")


def refresh_bars():
    first = source.END + source.DAY
    stop = END + source.DAY
    spot = h4_data._candles(source.SPOT, first, stop)
    perp = h4_data._candles(source.FUTURES, first, stop)
    charges = {}
    for ts, r in source.pages(source.FUTURES, "fundingRate", first, stop):
        slot = round(ts / 28_800_000)*28_800_000
        if slot in charges or abs(ts-slot) > 60_000 or not r["markPrice"]:
            raise ValueError(f"Bad funding record {ts}")
        charges[slot] = float(r["fundingRate"])*float(r["markPrice"])
    grid = range(source.millis(first), source.millis(stop), h4_data.H4)
    if set(grid) != spot.keys() or set(grid) != perp.keys() or set(grid[::2]) != charges.keys():
        raise ValueError("Incomplete December candles or funding")
    for server, prices in ((source.SPOT, spot), (source.FUTURES, perp)):
        daily = source.daily(server, first, stop)
        for t in grid[::6]:
            d = datetime.fromtimestamp(t/1000, UTC).date()
            if daily[d] != (prices[t][0], prices[t+5*h4_data.H4][1]):
                raise ValueError(f"Daily and H4 opens or closes disagree on {d}")
    with SUPPLEMENT.open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(h4_data.FIELDS)
        for t in grid:
            writer.writerow([datetime.fromtimestamp(t/1000, UTC).isoformat(),
                             *spot[t], *perp[t], charges.get(t, 0.)])


def load():
    bars, daily = h4.load(), cta.load_bars()
    with SUPPLEMENT.open() as stream:
        for i, row in enumerate(csv.DictReader(stream), 1):
            t = datetime.fromisoformat(row.pop("time"))
            if t != bars[-1].day + h4.STEP:
                raise ValueError(f"Gap or overlap at {t}")
            bars.append(cta.Bar(t, **{k: float(v) for k, v in row.items()}, funding_later=0.))
            if i % 6 == 0:
                first, last = bars[-6], bars[-1]
                daily.append(cta.Bar(t.date(), first.spot_open, last.spot_close, first.perp_open,
                                     last.perp_close, first.funding_open,
                                     sum(r.funding_open for r in bars[-5:])))
    if daily[-1].day != END or bars[-1].day+h4.STEP != h4.midnight(END+source.DAY):
        raise ValueError("Missing or incomplete final day")
    return bars, daily


def direct(bars, daily):
    signal = h4.signals(bars, daily)["D1"]
    summary, annual, ledger = [], [], []
    for market, start in (("perp", source.PERP_START), ("spot", START), ("spot", source.PERP_START)):
        for name, cap, move in SIGNAL_CASES:
            trades, path = h4.replay(bars, signal, cap, move, 3, market, h4.midnight(start))
            result = cta.stats(trades, path)
            duration, _ = h4.account_recovery(path)
            perf = calmar.performance([1.] + [r["equity"] for r in path], len(path)/6)
            key = dict(market=market, sizing=name, start=start)
            result["active_days"] /= 6
            summary.append(dict(**key, end=END, wins=sum(t["pnl"] > 0 for t in trades),
                                **result, **duration, calmar=perf["calmar"], cagr_pct=perf["cagr_pct"]))
            for t in trades:
                ledger.append(dict(**key, **{**t, "days": t["days"]/6}))
            close = {}
            for r in path:
                close[r["day"].year] = r["equity"]
            prev = 1.
            for year, value in close.items():
                annual.append(dict(**key, year=year, return_pct=100*(value/prev-1),
                                   net_btc=value-prev, equity_btc=value))
                prev = value
    return summary, annual, ledger


def options(bars, daily):
    line = cta.signal_line(daily)
    # At 08:00, use only the last fully closed daily candle.
    d1 = {h4.midnight(d+source.DAY).replace(hour=8): v for d, v in line.items()}
    slow = {t+h4.STEP: v for t, v in cta.signal_line(bars, fast=72, slow=156, period=54).items()}
    marks = list(monthly.roll_data())+list(monthly.roll_data(OPTIONS))
    summary, ledger = [], []
    for label, series in (("D1", d1), ("H4_slow", slow)):
        trades = list(wings.candles(series))+list(wings.spreads(marks, series, "marks"))
        selected = [r for r in trades if r["entry"] >= START]
        summary.append(wings.stats(label, selected))
        ledger.extend(dict(timeframe=label, **r) for r in wings.path(selected))
    return summary, ledger


def run():
    bars, daily = load()
    summary, annual, trades = direct(bars, daily)
    comparisons, spreads = options(bars, daily)
    OUT.mkdir(exist_ok=True)
    for name, rows in (("summary", summary), ("annual", annual), ("trades", trades),
                       ("wings", comparisons), ("wing_trades", spreads)):
        write(f"d1_2023_{name}.csv", rows, digits=10)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--refresh", action="store_true", help="Download supplementary December inputs")
    if p.parse_args().refresh:
        refresh_bars()
        monthly_data.build(date(2026, 11, 27), date(2026, 12, 25), OPTIONS)
    run()
