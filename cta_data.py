"""Public Binance ETHBTC UTC daily candles and event-by-event perpetual carry."""
import argparse
import csv
import json
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

DAY = timedelta(days=1)
END = date(2026, 12, 17)
PERP_START = date(2023, 6, 1)
SPOT = "https://data-api.binance.vision/api/v3/"
FUTURES = "https://fapi.binance.com/fapi/v1/"
DATA = Path("data/ethbtc_daily.csv")


def millis(d):
    return int(datetime(d.year, d.month, d.day, tzinfo=UTC).timestamp() * 1000)


def get(server, method, **kwargs):
    url = server + method + "?" + urlencode(dict(symbol="ETHBTC", **kwargs))
    for n in range(4):
        try:
            with urlopen(url, timeout=30) as resp:
                return json.load(resp)
        except OSError:
            if n == 3:
                raise
            time.sleep(2**n)


def pages(server, method, start, end, **kwargs):
    cursor = millis(start)
    while cursor <= millis(end)-1:
        rows = get(server, method, startTime=cursor, endTime=millis(end)-1,
                   limit=1000, **kwargs)
        if not rows:
            break
        for row in rows:
            ts = int(row["fundingTime"] if method == "fundingRate" else row[0])
            if ts < cursor or ts >= millis(end):
                raise ValueError(f"Bad timestamp on {method}: {ts}")
            yield ts, row
            cursor = ts + 1


def daily(server, start, end):
    return {datetime.fromtimestamp(t/1000, UTC).date(): (float(r[1]), float(r[4]))
            for t, r in pages(server, "klines", start, end, interval="1d")}


def funding(end):
    # Early records have no mark. Use the first mark of the corresponding hour.
    rows = list(pages(FUTURES, "fundingRate", PERP_START, end))
    missing = [ts for ts, r in rows if not r["markPrice"]]
    marks = {}
    if missing:
        stop = datetime.fromtimestamp(max(missing)/1000, UTC).date()+DAY
        marks = {ts: float(r[1]) for ts, r in pages(
            FUTURES, "markPriceKlines", PERP_START, stop, interval="8h")}
    events = {}
    for ts, r in rows:
        scheduled = round(ts / 28_800_000) * 28_800_000
        if abs(ts - scheduled) > 60_000 or scheduled in events:
            raise ValueError(f"Unexpected funding schedule at {ts}")
        mark = float(r["markPrice"]) if r["markPrice"] else marks[scheduled]
        events[scheduled] = float(r["fundingRate"]) * mark
    print(f"{len(events)} funding events, {len(missing)} marks from candle opens")
    return events


def download(through=END, output=DATA):
    if not PERP_START <= through < datetime.now(UTC).date():
        raise ValueError("Choose a completed UTC day on or after June 1, 2023")
    end = through + DAY
    spot = daily(SPOT, date(2017, 7, 1), end)
    perp = daily(FUTURES, PERP_START, end)
    events = funding(end)
    d = min(spot)
    data = []
    while d < end:
        row = dict(day=d, spot_open=spot[d][0], spot_close=spot[d][1])
        if d >= PERP_START:
            charges = [events[millis(d)+h*3_600_000] for h in (0, 8, 16)]
            row.update(perp_open=perp[d][0], perp_close=perp[d][1],
                       funding_open=charges[0], funding_later=charges[1]+charges[2])
        data.append(row)
        d += DAY
    with output.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, list(data[-1]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)
    print(f"Saved {len(data)} days from {min(spot)} to {through} in {output}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--through", type=date.fromisoformat, default=END)
    download(p.parse_args().through)
