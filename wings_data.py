"""Refresh the extra observations for the full monthly call spread history."""
import argparse
import csv
from datetime import date
from pathlib import Path

import h4
import monthly
import monthly_bbo
import monthly_candles
import monthly_quotes

QUOTES = Path("data/wings_quotes.csv")  # Derived results only
WINGS = Path("data/wings_calls.csv")
JULY = date(2022, 7, 1)


def save(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def wing(atm, cache):
    """Scan outward from the grid strike closest to 110% of the index."""
    day, expiry = map(date.fromisoformat, (atm["entry"], atm["expiry"]))
    asset, index = atm["asset"], float(atm["index"])
    job = day, expiry, asset, index, float(atm["settle"]), cache
    step = 1000 if asset == "BTC" else 100
    floor = max(index, float(atm["strike"]))
    candidates = range(int(floor // step)+1, int(1.20*index // step)+1)
    strikes = sorted((step*k for k in candidates), key=lambda k: (abs(k-1.10*index), k))
    for rank, strike in enumerate(strikes[:5], start=1):
        row = monthly_candles.observation(job, "C", strike, rank)
        if row:
            return row
    raise ValueError(f"No traded upper call for {asset} on {day}")


def calls(cache):
    cache.mkdir(exist_ok=True, parents=True)
    with monthly_candles.DATA.open() as stream:
        rows = [wing(r, cache) for r in csv.DictReader(stream) if r["kind"] == "C"]
    save(WINGS, rows)


def early(cache):
    """Keep local quote data private. Export portfolio results and coverage."""
    cache.mkdir(exist_ok=True, parents=True)
    with monthly_quotes.PRICES.open() as stream:
        prices = {date.fromisoformat(r["expiry"]): r for r in csv.DictReader(stream)}
    with Path("data/monthly_dvol.csv").open() as stream:
        july = next(r for r in csv.DictReader(stream) if r["date"] == "2022-07-29")
        prices[date(2022, 7, 29)] = {a: july[a.lower()+"_delivery"] for a in monthly.ASSETS}
    lines = monthly.signal_series()
    results = []
    day = monthly_bbo.START
    while day <= JULY:
        # The available July prefix covers 16.7 seconds of the option chain.
        seconds = 15 if day == JULY else 30
        stamp = h4.midnight(day)
        snapshot = monthly_bbo.observations(stamp, cache, seconds=seconds)
        _, expiry, book = next(monthly_quotes.paired(snapshot, prices))
        signal = "up" if lines[stamp] > 0 else "down" if lines[stamp] < 0 else "flat"
        sufficient, age = monthly_quotes.coverage(book, signal, "call_pair", 0, 10)
        t = monthly.trade(day, expiry, book, signal, "call_pair", 0, 3, cross=True, hedge_width=10)
        results.append(dict(entry=day, expiry=expiry, seconds=seconds, signal=signal,
                            pnl=t["pnl"], costs=t["costs"], depth_ok=int(sufficient), max_age_s=age))
        day = day.replace(year=day.year+(day.month == 12), month=day.month % 12+1)
    save(QUOTES, results)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", choices=("calls", "quotes"))
    p.add_argument("--cache", type=Path, required=True)
    args = p.parse_args()
    (calls if args.source == "calls" else early)(args.cache)
