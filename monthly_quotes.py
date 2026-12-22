"""Cross historical top-of-book quotes on the first of each month."""
import argparse
import csv
from collections import defaultdict
from datetime import date
from pathlib import Path
from statistics import median

import monthly
import monthly_data
from research import OUT, write
from strategy import ASSETS, BASE

PRICES = Path("data/monthly_delivery.csv")


def books(source, deliveries=PRICES):
    with deliveries.open() as stream:
        prices = {date.fromisoformat(r["expiry"]): r for r in csv.DictReader(stream)}
    with source.open() as stream:
        yield from paired(csv.DictReader(stream), prices)


def paired(rows, prices):
    groups = defaultdict(lambda: defaultdict(list))
    for r in rows:
        groups[date.fromisoformat(str(r["entry"]))][r["asset"]].append(r)
    for day, assets in sorted(groups.items()):
        expiry = monthly_data.last_friday(day.year, day.month)
        if day.day != 1 or set(assets) != set(ASSETS):
            raise ValueError(f"Unpaired roll for {day}")
        book = {}
        for asset, options in assets.items():
            quotes = {}
            forward = median(float(r["forward"]) for r in options)
            index = float(options[0]["index"])
            for r in options:
                if (str(r["expiry"]) != expiry.isoformat() or float(r["index"]) != index
                        or min(float(r["age_s"]), float(r["index_age_s"])) < 0):
                    raise ValueError("Invalid snapshot")
                quotes[float(r["strike"]), r["kind"]] = {
                    k: float(r[k]) if r[k] != "" else None
                    for k in ("bid", "ask", "mark", "bid_size", "ask_size", "age_s")}
            book[asset] = dict(forward=forward, index=index,
                               settle=float(prices[expiry][asset]), quotes=quotes)
        yield day, expiry, book


def coverage(book, signal, name, width, hedge_width=None):
    """Check prices and displayed size without changing the selected strike."""
    if signal == "flat":
        return True, 0.
    supported, ages = [], []
    for asset, (kind, side) in monthly.positions(name, signal).items():
        chain = book[asset]
        for offset in ((width, hedge_width) if hedge_width else (width,)):
            strike = monthly.select(chain, kind, offset)
            q = chain["quotes"][strike, kind]
            if not (q["bid"] and q["ask"] and 0 < q["bid"] <= q["ask"]):
                raise ValueError("Missing or crossed selected quote")
            signed = -side if hedge_width and offset else side
            size = q["ask_size" if signed > 0 else "bid_size"]
            supported.append(size is not None and size >= BASE/chain["index"])
            ages.append(q["age_s"])
    return all(supported), max(ages)


def run(source):
    data = list(books(source))
    lines = monthly.signal_series()
    by_day = {d: book for d, _, book in data}
    summary, output = [], []
    for mapping, hedge in (("signal", None), ("signal", 10), ("reverse", None),
                           ("up", None), ("down", None)):
        sample = "quotes_spreads" if hedge else "quotes"
        widths = monthly.WIDTHS if mapping == "signal" and not hedge else (0,)
        trades = list(monthly.simulate(data, lines, costs=(0, 3), widths=widths, mapping=mapping,
                                       cross=True, hour=0, hedge_width=hedge))
        for t in trades:
            available, age = coverage(by_day[t["entry"]], t["signal"], t["structure"], t["otm_pct"], hedge)
            t.update(sample=sample, depth_ok=int(available), max_age_s=age)
            if mapping == "signal":
                output.append({k: t[k] for k in ("sample", "entry", "expiry", "signal", "structure", "otm_pct",
                                                "slip_bp", "pnl", "depth_ok", "max_age_s")})
        for row in monthly.summarize(trades, sample, mapping):
            group = [t for t in trades if all(t[k] == row[k] for k in ("structure","otm_pct","slip_bp"))]
            ok = [t for t in group if t["depth_ok"]]
            summary.append(dict(**row, depth_n=len(ok), depth_net=sum(t["pnl"] for t in ok),
                                max_age_s=max(t["max_age_s"] for t in group)))
    OUT.mkdir(exist_ok=True)
    write("monthly_quotes.csv", output, digits=10)
    write("monthly_quotes_summary.csv", summary, digits=10)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=Path("monthly_bbo.csv"))
    run(p.parse_args().source)
