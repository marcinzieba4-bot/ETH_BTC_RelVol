"""First traded 15-minute ETHBTC perpetual window in each four-hour UTC bar."""
import argparse
import csv
import gzip
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, UTC
from decimal import Decimal
from pathlib import Path
from threading import Event
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

import cta_data as source
import h4_data
from d1_update import END, SUPPLEMENT

DATA = Path("data/filter_opening.csv")
TAPE = Path("data/filter_volume.csv.gz")
BAR = 15 * 60_000
STOP = source.millis(END + source.DAY)


def get(start, cache, halt):
    """Use at most 1,000 candles. Never retry a rate-limit response."""
    stop = min(start + 1000 * BAR, STOP)
    path = cache / f"{start}_{stop}.json" if cache else None
    if path and path.is_file():
        rows = json.loads(path.read_text())
    else:
        query = urlencode(dict(symbol="ETHBTC", startTime=start, endTime=stop-1,
                               limit=1000, interval="15m"))
        for attempt in range(4):
            if halt.is_set():
                return []
            try:
                with urlopen(source.FUTURES + "klines?" + query, timeout=30) as reply:
                    rows = json.load(reply)
                break
            except OSError as exc:
                if isinstance(exc, HTTPError) and exc.code in (429, 418):
                    halt.set()
                    raise
                if attempt == 3:
                    raise
                time.sleep(2**attempt)
        if path:
            path.write_text(json.dumps(rows, separators=(",", ":")))
    if [r[0] for r in rows] != list(range(start, stop, BAR)):
        raise ValueError(f"Missing or duplicate 15m candles in page starting {start}")
    return rows


def build(out=DATA, cache=None, tape=TAPE):
    if cache:
        cache.mkdir(parents=True, exist_ok=True)
    opens = {}
    for path in (h4_data.DATA, SUPPLEMENT):
        with path.open() as stream:
            for r in csv.DictReader(stream):
                if r["perp_open"]:
                    opens[r["time"]] = Decimal(r["perp_open"])
    pages = range(source.millis(source.PERP_START), STOP, 1000 * BAR)
    halt = Event()
    with ThreadPoolExecutor(3) as pool:
        batches = pool.map(lambda ts: get(ts, cache, halt), pages)
        bars = [b for page in batches for b in page]
    results, mismatches = [], []
    for (stamp, op), i in zip(opens.items(), range(0, len(bars), 16), strict=True):
        window = bars[i:i+16]
        start = window[0][0]
        if datetime.fromtimestamp(start/1000, UTC).isoformat() != stamp or len(window) != 16:
            raise ValueError(f"Bad H4 opening at {stamp}")
        r = next((b for b in window if b[8] > 0), None)
        if not r or r[6] != r[0]+BAR-1:
            raise ValueError(f"Unexpected time at {stamp}")
        eth, btc = Decimal(r[5]), Decimal(r[7])
        if min(eth, btc) <= 0 or not Decimal(r[3]) <= btc/eth <= Decimal(r[2]):
            raise ValueError(f"Bad volume at {stamp}")
        if Decimal(r[1]) != op:
            mismatches.append((stamp, op, Decimal(r[1])))
        results.append((stamp, eth, btc, (r[0] - start)//60_000))
    # The 1m and 15m archives agree on price and volume at this one timestamp.
    # Binance's 4h perpetual candle for the same opening has a different first price.
    if mismatches != [("2024-10-28T20:00:00+00:00", Decimal(".03618"), Decimal(".03602"))]:
        raise ValueError(f"Unexpected disagreement with H4 opens: {mismatches}")
    print("H4 vs 15m opening price discrepancies", mismatches)
    with out.open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["time", "volume_eth", "volume_btc", "delay_min"])
        writer.writerows(results)
    with tape.open("wb") as file, gzip.GzipFile(filename="", fileobj=file, mode="wb", mtime=0) as out:
        out.write(b"open_ms,volume_eth,volume_btc\n")
        for r in bars:
            out.write(f"{r[0]},{r[5]},{r[7]}\n".encode())
    print(f"{len(results)} openings, {sum(r[3] > 0 for r in results)} delayed windows")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=DATA)
    p.add_argument("--tape", type=Path, default=TAPE)
    p.add_argument("--cache", type=Path)
    build(**vars(p.parse_args()))
