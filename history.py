"""Public Deribit observations used to reconstruct near-weekly option premiums."""
import argparse
import csv
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

from market import expiry_tag

API = "https://{}.deribit.com/api/v2/public/"
WEEK = timedelta(days=7)
COLUMNS = ["date", "asset", "settle", "timestamp", "index", "strike", "kind", "iv",
           "mark", "price", "side"]


def get(server, method, **params):
    url = API.format(server) + method + "?" + urlencode(params)
    for i in range(5):
        try:
            with urlopen(url, timeout=25) as response:
                return json.load(response)["result"]
        except (OSError, KeyError, ValueError):
            if i == 4:
                raise
            time.sleep(2**i)


def deliveries(asset, since):
    prices = {}
    offset = 0
    while True:
        response = get("www", "get_delivery_prices",
                       index_name=f"{asset.lower()}_usd", count=100, offset=offset)
        rows = response["data"]
        prices.update({date.fromisoformat(r["date"]): r["delivery_price"] for r in rows})
        offset += len(rows)
        if not rows or min(prices) <= since or offset >= response["records_total"]:
            return prices


def observe(asset, day, settlement):
    # Rolling window of the last 1,000 option prints before 09:00 UTC.
    # A busy morning may contribute less than an hour of transactions.
    start = int(datetime(day.year, day.month, day.day, 8, tzinfo=UTC).timestamp() * 1000)
    end = start + 3600000 - 1
    expiry = day + WEEK
    prefix = f"{asset}-{expiry_tag(expiry)}-"
    for host in ("history", "www"):
        trades = get(host, "get_last_trades_by_currency_and_time", currency=asset,
                     kind="option", start_timestamp=start, end_timestamp=end,
                     count=1000, sorting="desc")["trades"]
        if trades:
            break
    result = []
    for t in trades:
        if (not t["instrument_name"].startswith(prefix) or not start <= t["timestamp"] <= end
                or t.get("block_trade_id") or t.get("block_delayed") or not t.get("iv")):
            continue
        _, _, strike, kind = t["instrument_name"].split("-")
        result.append([day, asset, settlement, t["timestamp"], t["index_price"],
                       float(strike.replace("d", ".")), kind, t["iv"] / 100, t["mark_price"], t["price"],
                       t["direction"]])
    return result


def collect(start, last_expiry, path):
    assets = ["ETH", "BTC"]
    prices = {a: deliveries(a, start + WEEK) for a in assets}
    day = start + timedelta(days=(4 - start.weekday()) % 7)
    jobs = []
    while day + WEEK <= last_expiry:
        for a in assets:
            jobs.append((a, day, prices[a][day + WEEK]))
        day += WEEK
    with path.open("w", newline="") as out, ThreadPoolExecutor(2) as pool:
        writer = csv.writer(out)
        writer.writerow(COLUMNS)
        for job, rows in zip(jobs, pool.map(lambda x: observe(*x), jobs)):
            print(*job[:2], len(rows), flush=True)
            if not rows:
                raise ValueError(f"No usable trades for {job[:2]}. Check archive coverage.")
            writer.writerows(rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--start", type=date.fromisoformat, default=date(2024, 12, 13))
    p.add_argument("--last-expiry", type=date.fromisoformat, default=date(2026, 12, 11))
    p.add_argument("--out", type=Path, default=Path("prints.csv"))
    args = p.parse_args()
    collect(args.start, args.last_expiry, args.out)
