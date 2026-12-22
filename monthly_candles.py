"""Rebuild the Deribit near-ATM last-trade check, July 2022 to October 2024.

Use only one-minute candles with positive volume between 08:00 and 09:00 UTC.
Closing prices can be stale and are not executable bid/ask quotes.
"""
import argparse
import csv
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, UTC, date
from pathlib import Path
from urllib.request import urlopen
from urllib.error import HTTPError

from market import expiry_tag
from monthly_data import next_month

API = "https://www.deribit.com/api/v2/public/get_tradingview_chart_data"
FIRST, LAST = date(2022, 7, 29), date(2024, 11, 29)
DATA = Path("data/monthly_candles.csv")


def prices(symbol, stamp, cache):
    target = cache / f"{stamp}_{symbol}.json"
    if not target.is_file():
        url = (f"{API}?instrument_name={symbol}&start_timestamp={stamp}"
               f"&end_timestamp={stamp+3599999}&resolution=1")
        for attempt in range(3):
            try:
                time.sleep(.2)
                with urlopen(url, timeout=15) as result:
                    payload = json.load(result)
                if "result" not in payload:
                    raise ValueError(payload)
                break
            except HTTPError as exc:
                if exc.code == 400:
                    data = json.loads(exc.read()).get("error", {})
                    if data.get("code") == -32602 and "instrument" in str(data).lower():
                        payload = {"result": {"status": "no_data"}}
                        break
                    raise
                if attempt == 2 or exc.code == 429:
                    raise
                time.sleep(2**attempt)
        target.write_text(json.dumps(payload["result"]))
    data = json.loads(target.read_text())
    if data["status"] != "ok":
        return []
    series = zip(data["ticks"], data["volume"], data["close"], data["high"], data["low"],
                 strict=True)
    return sorted((t, v, c, h, l) for t, v, c, h, l in series
                  if stamp <= t < stamp+3600000 and v > 0 and c > 0)


def observation(job, kind, strike, rank):
    entry, expiry, asset, index, settle, cache = job
    stamp = int(datetime(entry.year, entry.month, entry.day, 8, tzinfo=UTC).timestamp()*1000)
    symbol = f"{asset}-{expiry_tag(expiry)}-{strike}-{kind}"
    series = prices(symbol, stamp, cache)
    if series:
        t, _, c, _, _ = series[-1]
        return dict(entry=entry, expiry=expiry, asset=asset, kind=kind, symbol=symbol,
                   strike=strike, index=index, settle=settle, coin=c,
                   volume=round(sum(x[1] for x in series), 8),
                   last_minute=datetime.fromtimestamp(t/1000, UTC).strftime("%H:%M"),
                   age_upper_s=(stamp+3600000-t)//1000, minutes_traded=len(series),
                   high=max(x[3] for x in series), low=min(x[4] for x in series), rank=rank)


def sample(job):
    entry, _, asset, index, _, _ = job
    step = 1000 if asset == "BTC" else 100
    center = round(index/step)
    strikes = sorted([step*k for k in range(center-2, center+3)], key=lambda k: (abs(k-index), k))
    fallback = {}
    for rank, strike in enumerate(strikes[:3], start=1):
        if abs(strike/index-1) > .085:
            continue
        rows = []
        for kind in ("C", "P"):
            row = observation(job, kind, strike, rank)
            if row:
                rows.append(row)
                fallback.setdefault(kind, row)
        if len(rows) == 2:
            return rows
    # When no traded strike has both sides, choose nearest separately.
    if len(fallback) != 2:
        raise ValueError(f"Incomplete observations on {entry} for {asset}")
    return [fallback[kind] for kind in ("C", "P")]


def build(source, out, cache):
    with source.open() as stream:
        px = {date.fromisoformat(r["date"]): r for r in csv.DictReader(stream)}
    jobs = []
    day = FIRST
    while day < LAST:
        expiry = next_month(day)
        for asset in ("BTC", "ETH"):
            key = asset.lower()+"_delivery"
            jobs.append((day, expiry, asset, float(px[day][key]), float(px[expiry][key]), cache))
        day = expiry
    cache.mkdir(exist_ok=True, parents=True)
    with ThreadPoolExecutor(3) as pool:
        rows = [r for pair in pool.map(sample, jobs) for r in pair]
    with out.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=Path("data/monthly_dvol.csv"))
    p.add_argument("--out", type=Path, default=DATA)
    p.add_argument("--cache", type=Path, required=True)
    build(**vars(p.parse_args()))
