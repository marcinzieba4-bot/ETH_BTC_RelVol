"""Early monthly Deribit quotes at 00:00:30 UTC on each first day.

Read only the beginning of Tardis's publicly available first-of-month samples.
The output contains pricing data for local analysis. Respect provider limits.
"""
import argparse
import csv
from datetime import UTC, date, datetime
from pathlib import Path
from monthly_data import last_friday
from history import deliveries
from urllib.request import Request, urlopen
import zlib

START = date(2019, 6, 1)
END = date(2022, 6, 1)
BASE = "https://datasets.tardis.dev/v1/deribit"
FIELDS = "entry expiry asset symbol strike kind index forward bid ask bid_size ask_size mark iv age_s index_age_s".split()


def read_prefix(day, feed, symbol, size, cache=None):
    url = f"{BASE}/{feed}/{day:%Y/%m/%d}/{symbol}.csv.gz"
    path = cache / f"{day}-{symbol}-{size}.gz" if cache else None
    if path and path.is_file():
        blob = path.read_bytes()
    else:
        request = Request(url, headers={"Range": f"bytes=0-{size-1}"})
        with urlopen(request, timeout=60) as response:
            blob = response.read(size)
        if path:
            path.write_bytes(blob)
    raw = zlib.decompressobj(31).decompress(blob)
    return csv.DictReader(raw.decode().splitlines()[:-1])


def snapshot(day, sample, cutoff, cache=None):
    # Microsecond timestamps. Require both receipt and exchange time by cutoff.
    feed, symbol, size = sample
    for _ in range(4):
        rows = {}
        for record in read_prefix(day, feed, symbol, size, cache):
            received = int(record["local_timestamp"])
            if received > cutoff:
                return rows
            if int(record["timestamp"]) <= cutoff:
                rows[record["symbol"]] = record
        size *= 4
    raise ValueError(f"Truncated sample for {day} {feed}")


def observations(day, cache=None, *, seconds=30):
    cutoff = int(day.timestamp() * 1e6) + seconds * 1_000_000
    expiry = day.replace(day=last_friday(day.year, day.month).day, hour=8)
    expiry_us = int(expiry.timestamp() * 1e6)
    book = snapshot(day, ("options_chain", "OPTIONS", 524288), cutoff, cache)
    indexes = snapshot(day, ("derivative_ticker", "PERPETUALS", 32768), cutoff, cache)
    for asset in ("BTC", "ETH"):
        ticker = indexes[f"{asset}-PERPETUAL"]
        for symbol, row in sorted(book.items()):
            if not symbol.startswith(asset+"-") or int(row["expiration"]) != expiry_us:
                continue
            yield dict(entry=day.date(), expiry=expiry.date(), asset=asset, symbol=symbol,
                       strike=float(row["strike_price"]), kind=symbol[-1],
                       index=ticker["index_price"], forward=row["underlying_price"],
                       bid=row["bid_price"], ask=row["ask_price"],
                       bid_size=row["bid_amount"], ask_size=row["ask_amount"],
                       mark=row["mark_price"], iv=float(row["mark_iv"])/100 if row["mark_iv"] else "",
                       age_s=(cutoff-int(row["timestamp"]))/1e6,
                       index_age_s=(cutoff-int(ticker["timestamp"]))/1e6)


def build(out, cache=None, start=START, end=END):
    if start.day != 1 or end.day != 1 or end < start:
        raise ValueError("Expected first-of-month dates in order")
    if cache:
        cache.mkdir(exist_ok=True, parents=True)
    day = datetime(start.year, start.month, 1, tzinfo=UTC)
    with out.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, FIELDS, lineterminator="\n")
        writer.writeheader()
        while day.date() <= end:
            rows = list(observations(day, cache))
            if {r["asset"] for r in rows} != {"BTC", "ETH"}:
                raise ValueError(f"Missing an asset on {day}")
            writer.writerows(rows)
            print(day.date(), len(rows), flush=True)
            day = day.replace(year=day.year+(day.month==12), month=day.month%12+1)


def settlement_file(out, start=START, end=END):
    prices = {a: deliveries(a, start) for a in ("ETH", "BTC")}
    with out.open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["expiry", "ETH", "BTC"])
        while start <= end:
            expiry = last_friday(start.year, start.month)
            writer.writerow([expiry, prices["ETH"][expiry], prices["BTC"][expiry]])
            start = start.replace(year=start.year+(start.month==12), month=start.month%12+1)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path("monthly_bbo.csv"))
    p.add_argument("--cache", type=Path)
    p.add_argument("--start", type=date.fromisoformat, default=START)
    p.add_argument("--end", type=date.fromisoformat, default=END)
    p.add_argument("--deliveries", type=Path)
    args = p.parse_args()
    build(args.out, args.cache, args.start, args.end)
    if args.deliveries:
        settlement_file(args.deliveries, args.start, args.end)
