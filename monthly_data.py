"""Reconstruct Deribit inverse option marks for consecutive monthly expiries."""
import argparse
import calendar
import csv
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import history
import surface
from market import expiry_tag

DATA = Path("data/monthly.csv")
FIRST = date(2024, 11, 29)
LAST = date(2026, 11, 27)


def last_friday(year, month):
    end = date(year, month, calendar.monthrange(year, month)[1])
    return end - timedelta(days=(end.weekday()-4) % 7)


def next_month(day):
    return last_friday(day.year + (day.month == 12), day.month % 12 + 1)


def term(day, expiry):
    """Friday 09:00 entry to next month's last Friday at 08:00 UTC."""
    return ((expiry-day).days*24 - 1) / (365*24)


def prints(asset, day, expiry, delivery):
    start = int(datetime(day.year, day.month, day.day, 8, tzinfo=UTC).timestamp()*1000)
    end = start + 3600000 - 1
    prefix = f"{asset}-{expiry_tag(expiry)}-"
    rows = []
    # Page backwards to cover the hour, including busy expiry mornings.
    cursor = end
    seen = set()
    while cursor >= start:
        info = history.get("history", "get_last_trades_by_currency_and_time", currency=asset,
                           kind="option", start_timestamp=start, end_timestamp=cursor,
                           count=1000, sorting="desc")
        trades = info["trades"]
        if not trades:
            break
        for t in trades:
            if (t["trade_id"] in seen or not t["instrument_name"].startswith(prefix)
                    or not start <= t["timestamp"] <= end or t.get("block_trade_id")
                    or t.get("block_delayed") or not t.get("iv") or not t.get("mark_price")):
                continue
            seen.add(t["trade_id"])
            _, _, strike, kind = t["instrument_name"].split("-")
            rows.append(dict(date=day.isoformat(), asset=asset, settle=delivery,
                             timestamp=t["timestamp"], index=t["index_price"],
                             strike=float(strike.replace("d", ".")), kind=kind,
                             iv=t["iv"]/100, mark=t["mark_price"], price=t["price"]))
        if not info["has_more"]:
            break
        earliest = min(t["timestamp"] for t in trades)
        if earliest >= cursor:
            raise ValueError(f"Unable to paginate {asset} on {day}")
        cursor = earliest
    if not rows:
        raise ValueError(f"No {asset} trades on {day} for {expiry}")
    return rows


def observe(job):
    asset, day, expiry, delivery = job
    raw = prints(*job)
    strikes = [dict(expiry=expiry, **s)
               for s in surface.reconstruct(raw, years=term(day, expiry), band=.06)]
    print(day, asset, len(raw), sum(r["prints"] for r in strikes), len(strikes), flush=True)
    return strikes


def build(first=FIRST, last=LAST, output=DATA):
    if (first != last_friday(first.year, first.month) or last != last_friday(last.year, last.month)
            or last <= first or last >= datetime.now(UTC).date()):
        raise ValueError("Supply two ordered, completed monthly Fridays")
    assets = ("ETH", "BTC")
    prices = {a: history.deliveries(a, next_month(first)) for a in assets}
    jobs = []
    day = first
    while day < last:
        expiry = next_month(day)
        jobs.extend((asset, day, expiry, prices[asset][expiry]) for asset in assets)
        day = expiry
    with ThreadPoolExecutor(2) as pool:
        rows = [r for group in pool.map(observe, jobs) for r in group]
    with output.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first", type=date.fromisoformat, default=FIRST)
    parser.add_argument("--last", type=date.fromisoformat, default=LAST)
    parser.add_argument("--output", type=Path, default=DATA)
    build(**vars(parser.parse_args()))
