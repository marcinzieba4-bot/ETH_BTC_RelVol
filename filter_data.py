"""Rebuild Binance ETHBTC H4 spot ranges on the exact frozen signal calendar."""
import argparse
import csv
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from math import isfinite
from pathlib import Path

import cta_data as source
import h4_data
from d1_update import SUPPLEMENT

DATA = Path("data/filter_ranges.csv")


def download(year_bounds):
    start, stop = year_bounds
    rows = []
    for ts, raw in source.pages(source.SPOT, "klines", start, stop, interval="4h"):
        if raw[8] <= 0:
            continue
        if ts % h4_data.H4 or not ts <= raw[6] < ts + h4_data.H4:
            raise ValueError(f"Bad candle timestamp {ts}")
        stamp = datetime.fromtimestamp(ts / 1000, UTC).isoformat()
        rows.append((stamp, *map(float, raw[1:5])))
    return rows


def build(path=DATA):
    bars = []
    for p in (h4_data.DATA, SUPPLEMENT):
        with p.open() as stream:
            bars.extend(csv.DictReader(stream))
    start = datetime.fromisoformat(bars[0]["time"]).date()
    stop = datetime.fromisoformat(bars[-1]["time"]).date() + source.DAY
    bounds = [start, *(date(y, 1, 1) for y in range(start.year + 1, stop.year + 1)
                       if date(y, 1, 1) < stop), stop]
    with ThreadPoolExecutor(3) as pool:
        prices = [row for year in pool.map(download, zip(bounds, bounds[1:])) for row in year]
    for b, (time, op, high, low, close) in zip(bars, prices, strict=True):
        if (time, op, close) != (b["time"], float(b["spot_open"]), float(b["spot_close"])):
            raise ValueError(f"Signal OHLC mismatch at {time}")
        if not (0 < low <= min(op, close) <= max(op, close) <= high and isfinite(high)):
            raise ValueError(f"Invalid range at {time}")
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["time", "high", "low"])
        writer.writerows((t, hi, lo) for t, _, hi, lo, _ in prices)
    print(f"Verified {len(prices)} OHLC bars from {prices[0][0]} to {prices[-1][0]}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=DATA)
    build(p.parse_args().out)
