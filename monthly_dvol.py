"""Rebuild Deribit monthly delivery and DVOL observations for an IV proxy.

Two public endpoints on https://www.deribit.com/api/v2/public/ supply data.
get_delivery_prices lists the official delivery index average in USD.
get_volatility_index_data uses UTC *bucket opens* as timestamps. The close
of the 07:00 hourly candle is the latest completed value for the 08:00 roll.
DVOL is a 30-day index, not an observed expiry-specific option premium.
"""
import argparse
import calendar
import csv
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from math import isfinite
from pathlib import Path

from history import deliveries, get

START = date(2021, 3, 26)  # DVOL index series begins 24 March 2021
END = date(2026, 11, 27)
CACHE = Path("data/monthly_dvol.csv")
HOUR_MS = 3_600_000


def roll_dates(start=START, end=END):
    day = start
    while day <= end:
        last = day.replace(day=calendar.monthrange(day.year, day.month)[1])
        friday = last - timedelta(days=(last.weekday() - 4) % 7)
        if start <= friday <= end:
            yield friday
        day = last + timedelta(days=1)


def dvol(asset, day):
    cutoff = int(datetime(day.year, day.month, day.day, 8, tzinfo=UTC).timestamp() * 1000)
    data = get("www", "get_volatility_index_data", currency=asset, resolution=3600,
               start_timestamp=cutoff-HOUR_MS, end_timestamp=cutoff-1)["data"]
    candles = [row for row in data if row[0] == cutoff-HOUR_MS]
    if len(candles) != 1 or not 0 < candles[0][4] < 1000:
        raise ValueError(f"No valid 07:00 DVOL candle for {asset} on {day}")
    return round(candles[0][4] / 100, 8)


def collect(asset, dates):
    prices = deliveries(asset, dates[0])
    rows = {}
    for day in dates:
        delivery = float(prices[day])
        if not isfinite(delivery) or delivery <= 0:
            raise ValueError(f"Bad {asset} delivery on {day}")
        rows[day] = (delivery, dvol(asset, day))
    return rows


def build(path=CACHE, start=START, end=END):
    dates = list(roll_dates(start, end))
    if not dates or end >= datetime.now(UTC).date():
        raise ValueError("Choose one or more completed monthly rolls")
    with ThreadPoolExecutor(2) as pool:
        eth, btc = pool.map(lambda asset: collect(asset, dates), ("ETH", "BTC"))
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["date", "eth_delivery", "eth_dvol", "btc_delivery", "btc_dvol"])
        writer.writerows((day, *eth[day], *btc[day]) for day in dates)
    print(f"{len(dates)} paired 08:00 UTC rolls from {dates[0]} to {dates[-1]}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=CACHE)
    p.add_argument("--start", type=date.fromisoformat, default=START)
    p.add_argument("--end", type=date.fromisoformat, default=END)
    args = p.parse_args()
    build(args.out, args.start, args.end)
