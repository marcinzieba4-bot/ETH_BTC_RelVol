"""Binance ETHBTC perpetual trade-price ranges for each UTC four-hour bar.

The high and low describe observed prints only. They reveal neither the
sequence of trades inside a bar nor the volume available at a quoted price.
"""
import argparse
import csv
from datetime import UTC, datetime, timedelta
from math import isfinite
from pathlib import Path

import cta_data as source
import h4_data

DATA = Path("data/recovery_ranges.csv")
STEP = timedelta(hours=4)


def _reference(path=h4_data.DATA):
    expected = datetime.combine(source.PERP_START, datetime.min.time(), UTC)
    bars = {}
    with path.open() as stream:
        for row in csv.DictReader(stream):
            time = datetime.fromisoformat(row["time"])
            if time.date() < source.PERP_START:
                continue
            if row["time"] != expected.isoformat():
                raise ValueError(f"Expected perpetual bar at {expected}")
            bars[time] = float(row["perp_open"]), float(row["perp_close"])
            expected += STEP
    if not bars or expected.hour or expected > datetime.now(UTC):
        raise ValueError("Expected complete UTC days of perpetual data")
    return bars


def _validate(rows, reference):
    ranges = {}
    for (time, (op, close)), row in zip(reference.items(), rows, strict=True):
        if row["time"] != time.isoformat():
            raise ValueError(f"Expected range for {time}")
        high, low = float(row["high"]), float(row["low"])
        if not (isfinite(high) and 0 < low <= op <= high and low <= close <= high):
            raise ValueError(f"Invalid perpetual range at {time}")
        ranges[time] = high, low
    return ranges


def load(path=DATA) -> dict[datetime, tuple[float, float]]:
    """Return UTC bucket starts mapped to (high, low) without a network request."""
    with path.open() as stream:
        return _validate(csv.DictReader(stream), _reference())


def refresh(output=DATA):
    reference = _reference()
    end = max(reference).date() + source.DAY
    rows = []
    for ts, bar in source.pages(source.FUTURES, "klines", source.PERP_START, end, interval="4h"):
        time = datetime.fromtimestamp(ts / 1000, UTC)
        if bar[6] != ts + h4_data.H4 - 1 or bar[8] <= 0:
            raise ValueError(f"Incomplete or empty candle at {time}")
        if reference.get(time) != (float(bar[1]), float(bar[4])):
            raise ValueError(f"Perpetual open or close differs at {time}")
        rows.append(dict(time=time.isoformat(), high=bar[2], low=bar[3]))
    _validate(rows, reference)
    with output.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=("time", "high", "low"), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="Download perpetual ranges from Binance")
    if parser.parse_args().refresh:
        refresh()
    ranges = load()
    print(f"Verified {len(ranges)} perpetual ranges from {min(ranges)} to {max(ranges)}")
