"""Compare ETHBTC reversal quantities with Binance's recorded ETH turnover.

Run after cta.py. The default uses the bundled opening windows. Pass --refresh
to fetch 15 one-minute perpetual candles per unique entry date. Volumes cover
all market participants and do not measure available order book depth.
"""
import argparse
import csv
from datetime import date
from decimal import Decimal
from pathlib import Path

from cta_data import FUTURES, get, millis

TRADES = Path("results/signal_trades.csv")
OPENING = Path("data/signal_opening.csv")
OUTPUT = Path("results/audit_fills.csv")


def opening(day, bars):
    """Aggregate UTC [00:00, 00:05) and [00:00, 00:15). Zero volume has no VWAP."""
    start = millis(date.fromisoformat(day))
    if [b[0] for b in bars] != [start + i * 60_000 for i in range(15)]:
        raise ValueError(f"Incomplete opening window on {day}")
    first = next((i for i, b in enumerate(bars) if b[8] > 0), None)
    row = dict(entry_day=day, first_trade_minute_utc=f"00:{first:02d}" if first is not None else "",
               first_price=bars[first][1] if first is not None else "")
    for window in (5, 15):
        volume = sum(Decimal(b[5]) for b in bars[:window])  # ETH
        quote = sum(Decimal(b[7]) for b in bars[:window])   # BTC
        if volume < 0 or quote < 0 or bool(volume) != bool(quote):
            raise ValueError(f"Invalid volume on {day}")
        row[f"volume{window}"] = volume
        row[f"vwap{window}"] = round(quote / volume, 12) if volume else ""
    return row


def audit(trades, windows):
    """Each sizing rule has its own previous signed ETH position."""
    previous = {}
    rows = []
    for trade in trades:
        name, day = trade["sizing"], trade["entry_day"]
        window = windows[day]
        if window["first_price"] and Decimal(window["first_price"]) != Decimal(trade["price"]):
            raise ValueError(f"Perpetual open differs from the first print on {day}")
        prior = previous.get(name)
        if prior and day <= prior["entry_day"]:
            raise ValueError(f"Out-of-order trade for {name} on {day}")
        old = Decimal(prior["qty"]) if prior and prior["exit_day"] == day else Decimal(0)
        new = Decimal(trade["qty"])
        turnover = abs(new - old)
        rows.append(dict(sizing=name, **window, modeled_open=trade["price"], old_qty=old,
                         new_qty=new, turnover_eth=turnover,
                         exceeds_5m=turnover > Decimal(window["volume5"]),
                         exceeds_15m=turnover > Decimal(window["volume15"])))
        previous[name] = trade
    return rows


def _write(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def run(refresh=False):
    with TRADES.open() as stream:
        trades = list(csv.DictReader(stream))
    days = sorted({t["entry_day"] for t in trades})
    if refresh:
        windows = {d: opening(d, get(FUTURES, "klines", interval="1m",
                                     startTime=millis(date.fromisoformat(d)), limit=15))
                   for d in days}
    else:
        with OPENING.open() as stream:
            windows = {r["entry_day"]: r for r in csv.DictReader(stream)}
        if set(days) - windows.keys():
            raise ValueError("Missing opening windows. Use python audit_fills.py --refresh")
    rows = audit(trades, windows)
    if refresh:
        _write(OPENING, list(windows.values()))
    _write(OUTPUT, rows)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="Download opening candles from Binance")
    results = run(parser.parse_args().refresh)
    for name in sorted({r["sizing"] for r in results}):
        group = [r for r in results if r["sizing"] == name]
        print(name, "exceeds 5m", sum(r["exceeds_5m"] for r in group),
              "exceeds 15m", sum(r["exceeds_15m"] for r in group), "entries", len(group))
