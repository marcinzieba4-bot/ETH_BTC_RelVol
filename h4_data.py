"""Binance ETHBTC four-hour candles. Use --verify for offline reconciliation.

The UTC timestamp is the start of the exchange's bucket. Earlier spot data
include 20 exchange-shortened buckets with trades, last on 29 Sep 2021.
Keep their actual first and last prices. Never synthesize missing prints.
"""
import argparse
import csv
from datetime import UTC, date, datetime
from math import isfinite
from pathlib import Path

import cta_data as source

DATA = Path("data/ethbtc_h4.csv")
HOUR = 3_600_000
H4 = 4 * HOUR
START = source.millis(date(2017, 7, 14)) + H4
PERP = source.millis(source.PERP_START)
FIELDS = ("time", "spot_open", "spot_close", "perp_open", "perp_close", "funding_open")

# Checked against the hourly tape. Sep 2017 has an exchange candle with zero
# trades. The remaining 16 windows have neither hourly nor 4h records.
OMITTED = {
    source.millis(date.fromisoformat(d)) + hour * HOUR
    for d, hours in {
        "2017-09-06": (16,), "2018-02-08": (4, 8, 12, 16, 20), "2018-02-09": (0, 4),
        "2018-06-26": (4, 8), "2018-07-04": (4,), "2018-11-14": (4,),
        "2019-03-12": (4,), "2019-05-15": (4, 8), "2019-08-15": (4,), "2020-02-19": (12,),
    }.items() for hour in hours
}


def _candles(server, start, end):
    candles = {}
    for ts, raw in source.pages(server, "klines", start, end, interval="4h"):
        if ts % H4 or not ts <= raw[6] < ts + H4:
            raise ValueError(f"Invalid four-hour window at {ts}")
        if raw[6] != ts + H4 - 1 and ts >= source.millis(date(2021, 10, 1)):
            raise ValueError(f"Unexpected shortened bucket at {ts}")
        if raw[8] > 0:
            candles[ts] = (float(raw[1]), float(raw[4]))
    return candles


def verify(rows, through=source.END, daily=source.DATA):
    """Validate both generated rows and the bundled CSV against the daily file."""
    end = source.millis(through + source.DAY)
    expected = [t for t in range(START, end, H4) if t not in OMITTED]
    days = {}
    for ts, row in zip(expected, rows, strict=True):
        time = datetime.fromtimestamp(ts / 1000, UTC)
        if time.isoformat() != row["time"]:
            raise ValueError(f"Expected UTC opening time {time}")
        if ts < PERP and any(row.get(k) for k in FIELDS[3:]):
            raise ValueError(f"Unexpected perpetual data at {time}")
        for key in FIELDS[1:3] if ts < PERP else FIELDS[1:5]:
            price = float(row[key])
            if not isfinite(price) or price <= 0:
                raise ValueError(f"Invalid {key} at {time}")
        if ts >= PERP:
            charge = float(row["funding_open"])
            if not isfinite(charge) or (time.hour % 8 and charge != 0):
                raise ValueError(f"Bad funding at {time}")
        days.setdefault(time.date().isoformat(), []).append(row)
    with daily.open() as stream:
        reference = {r["day"]: r for r in csv.DictReader(stream)}
    for d, bars in days.items():
        if d not in reference:
            raise ValueError(f"Missing daily reference on {d}. Refresh cta_data.py first.")
        expected_day = reference[d]
        for asset in (("spot", "perp") if d >= source.PERP_START.isoformat() else ("spot",)):
            for key, bar in ((asset + "_open", bars[0]), (asset + "_close", bars[-1])):
                if float(bar[key]) != float(expected_day[key]):
                    raise ValueError(f"Daily mismatch for {key} on {d}")
        if d >= source.PERP_START.isoformat():
            charges = [float(b["funding_open"]) for b in bars]
            if (charges[0] != float(expected_day["funding_open"])
                    or sum(charges[1:]) != float(expected_day["funding_later"])):
                raise ValueError(f"Daily funding mismatch on {d}")
    print(f"Verified {len(expected)} candles across {len(days)} UTC days through {through}")


def download(through=source.END, output=DATA):
    if not source.PERP_START <= through < datetime.now(UTC).date():
        raise ValueError("Choose a completed UTC day on or after June 1, 2023")
    end = through + source.DAY
    spot = _candles(source.SPOT, date(2017, 7, 1), end)
    perp = _candles(source.FUTURES, source.PERP_START, end)
    funding = source.funding(end)
    stop = source.millis(end)
    if perp.keys() != set(range(PERP, stop, H4)) or funding.keys() != set(range(PERP, stop, 2 * H4)):
        raise ValueError("Unexpected perpetual or funding timestamps")
    rows = []
    for ts, (op, close) in spot.items():
        row = dict(time=datetime.fromtimestamp(ts / 1000, UTC).isoformat(),
                   spot_open=op, spot_close=close)
        if ts >= PERP:
            row.update(perp_open=perp[ts][0], perp_close=perp[ts][1],
                       funding_open=funding.get(ts, 0.0))
        rows.append(row)
    verify(rows, through)
    with output.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--through", type=date.fromisoformat, default=source.END)
    parser.add_argument("--verify", action="store_true", help="Only check the bundled CSV")
    args = parser.parse_args()
    if args.verify:
        with DATA.open() as stream:
            verify(csv.DictReader(stream), args.through)
    else:
        download(args.through)
