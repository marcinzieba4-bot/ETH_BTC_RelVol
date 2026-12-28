"""Rebuild data/ethbtc_early.csv: daily ETH/BTC from March 2016 to May 2023.

Prices: Bitfinex until 13 July 2017 (Coinbase for the week Bitfinex was offline in
August 2016), then Binance spot from data/ethbtc_daily.csv. Net funding is the ETHUSDT
minus the BTCUSDT perpetual rate, the carry of long ETH / short BTC in equal dollars.
Those files start in January 2020. The midnight payment is kept apart because it
belongs to the position held into the boundary.
"""
import csv
import io
import json
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta

import cta
from cta_data import DAY, PERP_START
from live_data import fetch

OUT = "data/ethbtc_early.csv"
ARCHIVE = "https://data.binance.vision/data/futures/um/monthly/fundingRate/{0}/{0}-fundingRate-{1}.zip"


def exchange(url):
    """Bitfinex turns away Python's default client name, so say what this is."""
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "research-client"}), timeout=30) as response:
        return json.loads(response.read())


def utc_day(ms):
    return datetime.fromtimestamp(ms / 1000, UTC).date()


def funding(job):
    symbol, month = job
    z = zipfile.ZipFile(io.BytesIO(fetch(ARCHIVE.format(symbol, month))))
    rows = csv.reader(io.TextIOWrapper(z.open(z.namelist()[0])))
    return [(symbol, round(int(r[0]) / 3_600_000), float(r[-1])) for r in rows if r[0].isdigit()]


def main():
    spot = {b.day: (b.spot_open, b.spot_close) for b in cta.load_bars() if b.day < PERP_START}
    first = min(spot)
    old = exchange("https://api-pub.bitfinex.com/v2/candles/trade:1D:tETHBTC/hist?limit=5000&sort=1&start=1438387200000")
    prices = {utc_day(r[0]): (r[1], r[2]) for r in old if utc_day(r[0]) < first}
    gap = exchange("https://api.exchange.coinbase.com/products/ETH-BTC/candles?granularity=86400&start=2016-07-25T00:00:00Z&end=2016-08-20T00:00:00Z")
    for r in gap:
        prices.setdefault(utc_day(r[0] * 1000), (r[3], r[4]))
    prices.update(spot)
    months = [f"{y}-{m:02d}" for y in range(2020, 2024) for m in range(1, 13) if (y, m) < (2023, 6)]
    rates = {"ETHUSDT": {}, "BTCUSDT": {}}
    with ThreadPoolExecutor(12) as pool:
        for part in pool.map(funding, [(s, m) for s in rates for m in months]):
            for symbol, hour, rate in part:
                rates[symbol][hour] = rate
    if set(rates["ETHUSDT"]) != set(rates["BTCUSDT"]):
        raise ValueError("Funding times differ")
    net = {}
    for hour, rate in rates["ETHUSDT"].items():
        t = datetime.fromtimestamp(hour * 3600, UTC)
        net.setdefault(t.date(), [0., 0.])[t.hour > 0] += rate - rates["BTCUSDT"][hour]
    day = min(prices)
    with open(OUT, "w", newline="") as stream:
        w = csv.writer(stream, lineterminator="\n")
        w.writerow(("day", "open", "close", "net_funding_midnight", "net_funding_later"))
        while day < PERP_START:
            w.writerow((day, *prices[day], *(f"{x:.8g}" for x in net[day])) if day >= date(2020, 1, 1) else (day, *prices[day], "", ""))
            day += DAY
    print(f"{OUT}: {min(prices)} to {day - timedelta(days=1)}")


if __name__ == "__main__":
    main()
