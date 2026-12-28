"""Extend the study's four-hour ETHBTC data from public Binance files.

The futures API is not reachable from every location, so perpetual candles come
from Binance's published daily files (data.binance.vision), which appear the next
morning UTC. Each file is checked against its published SHA-256. Spot candles
come from the public market-data API and are current to the last closed bar.

Official funding is published monthly. Until then each payment is estimated from
the published one-minute premium index and marked "est". It is replaced with the
official rate, marked "official", once the month's file exists.

data/ethbtc_h4.csv, the study's fixed sample, is never modified.
"""
import csv
import hashlib
import io
import json
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

BARS = Path("live/bars.csv")
FIELDS = ("time", "spot_open", "spot_close", "perp_open", "perp_high", "perp_low",
          "perp_close", "funding_open", "funding_src")
FIRST = datetime(2026, 12, 18, tzinfo=UTC)  # the day after the study's cutoff
STEP, DAY = timedelta(hours=4), timedelta(days=1)
FILES = "https://data.binance.vision/data/futures/um/"
SPOT = "https://data-api.binance.vision/api/v3/klines?symbol=ETHBTC&interval=4h"
CLAMP = .0005  # Binance's cap on the interest-minus-premium term. ETHBTC interest is zero.


def ms(t):
    return int(t.timestamp() * 1000)


def stamp(value):
    return datetime.fromtimestamp(int(value) / 1000, UTC)


def fetch(url, tries=4):
    """Bytes, or None when the file has not been published."""
    for n in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=30) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            if n == tries - 1:
                raise
        except OSError:
            if n == tries - 1:
                raise
        time.sleep(2 ** n)


def archive(path):
    """Rows of a published zip after verifying its checksum. None if unpublished."""
    body = fetch(FILES + path)
    if body is None:
        return None
    published = fetch(FILES + path + ".CHECKSUM")
    if published is None or published.split()[0].decode() != hashlib.sha256(body).hexdigest():
        raise ValueError(f"Checksum missing or wrong for {path}")
    with zipfile.ZipFile(io.BytesIO(body)) as z, z.open(z.namelist()[0]) as f:
        return [r for r in csv.reader(io.TextIOWrapper(f)) if r and r[0].isdigit()]


def daily_file(kind, interval, day):
    return archive(f"daily/{kind}/ETHBTC/{interval}/ETHBTC-{interval}-{day:%Y-%m-%d}.zip")


def spot_bars(start, now):
    """Closed spot candles from start, as {open time: (open, close)}."""
    bars, cursor = {}, ms(start)
    while True:
        rows = json.loads(fetch(f"{SPOT}&startTime={cursor}&limit=1000"))
        for r in rows:
            if r[6] < ms(now):
                if r[6] != r[0] + ms(FIRST + STEP) - ms(FIRST) - 1 or float(r[5]) <= 0:
                    raise ValueError(f"Irregular spot candle at {stamp(r[0])}")
                bars[stamp(r[0])] = float(r[1]), float(r[4])
        if len(rows) < 1000:
            return bars
        cursor = rows[-1][0] + 1


def estimate_rate(closes):
    """Binance's rule: time-weighted premium plus the clamped interest term."""
    n = len(closes)
    if n < 470:
        raise ValueError(f"Only {n} premium observations in a funding window")
    premium = sum((i + 1) * x for i, x in enumerate(closes)) / (n * (n + 1) / 2)
    return premium + max(-CLAMP, min(CLAMP, -premium))


def official_rates(month):
    """{scheduled time: rate} from the monthly file, or None before publication."""
    rows = archive(f"monthly/fundingRate/ETHBTC/ETHBTC-fundingRate-{month}.zip")
    if rows is None:
        return None
    slot = 8 * 3_600_000
    return {stamp(round(int(r[0]) / slot) * slot): float(r[2]) for r in rows}


def read(path=BARS):
    if not path.exists():
        return []
    with path.open() as stream:
        return list(csv.DictReader(stream))


def validate(rows):
    for i, r in enumerate(rows):
        t = FIRST + i * STEP
        if r["time"] != t.isoformat():
            raise ValueError(f"Expected bar {t}, found {r['time']}")
        so, sc, op, hi, lo, cl = (float(r[k]) for k in FIELDS[1:7])
        if not (0 < lo <= min(op, cl) and max(op, cl) <= hi):
            raise ValueError(f"Invalid perpetual range at {t}")
        if abs(op / so - 1) > .03 or abs(cl / sc - 1) > .03:
            raise ValueError(f"Perpetual and spot differ by over 3% at {t}")
        if r["funding_src"] != "none" and t.hour % 8 or t.hour % 8 == 0 and r["funding_src"] not in ("est", "official"):
            raise ValueError(f"Unexpected funding label at {t}")
    if len(rows) % 6:
        raise ValueError("Only complete UTC days belong in the live file")
    return rows


def update(now=None, path=BARS):
    """Append each newly published UTC day. Return (rows, spot bars, notes)."""
    now = now or datetime.now(UTC)
    rows, notes = read(path), []
    spot = spot_bars(FIRST, now)
    day = FIRST + len(rows) // 6 * DAY
    missing = []
    while day + DAY <= now:
        missing.append(day)
        day += DAY
    premium_days = sorted({d for m in missing for d in (m - DAY, m)})
    with ThreadPoolExecutor(8) as pool:
        perp = dict(zip(missing, pool.map(lambda d: daily_file("klines", "4h", d), missing)))
        mark = dict(zip(missing, pool.map(lambda d: daily_file("markPriceKlines", "4h", d), missing)))
        prem = dict(zip(premium_days, pool.map(lambda d: daily_file("premiumIndexKlines", "1m", d), premium_days)))
    for d in missing:
        if not (perp[d] and mark[d] and prem[d] and prem[d - DAY]):
            notes.append(f"Perpetual files for {d:%Y-%m-%d} are not published yet")
            break
        candles = {stamp(r[0]): r for r in perp[d]}
        marks = {stamp(r[0]): float(r[1]) for r in mark[d]}
        closes = {stamp(r[0]): float(r[4]) for x in (d - DAY, d) for r in prem[x]}
        for k in range(6):
            t = d + k * STEP
            c, charge, src = candles[t], 0., "none"
            if t.hour % 8 == 0:
                window = [closes[m] for m in (t - (480 - i) * timedelta(minutes=1) for i in range(480)) if m in closes]
                charge, src = estimate_rate(window) * marks[t], "est"
            rows.append(dict(zip(FIELDS, map(str, (
                t.isoformat(), *spot[t], float(c[1]), float(c[2]), float(c[3]), float(c[4]),
                f"{charge:.12g}", src)))))
    # Swap in official funding once a month closes. The mark price stays the same source.
    for month in sorted({r["time"][:7] for r in rows if r["funding_src"] == "est"}):
        rates = official_rates(month) if month < f"{now:%Y-%m}" else None
        if rates is None:
            continue
        for r in rows:
            t = datetime.fromisoformat(r["time"])
            if r["time"][:7] == month and r["funding_src"] == "est":
                opening = daily_mark(t)
                r.update(funding_open=f"{rates[t] * opening:.12g}", funding_src="official")
        notes.append(f"Official funding applied for {month}")
    validate(rows)
    path.parent.mkdir(exist_ok=True)
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return rows, spot, notes


_marks = {}


def daily_mark(t):
    day = t.replace(hour=0)
    if day not in _marks:
        _marks[day] = {stamp(r[0]): float(r[1]) for r in daily_file("markPriceKlines", "4h", day)}
    return _marks[day][t]


if __name__ == "__main__":
    data, quotes, messages = update()
    print(f"{len(data)} live bars through {data[-1]['time'] if data else 'none'}, spot through {max(quotes)}", *messages, sep="\n")
