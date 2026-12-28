"""The published rule before the ETHBTC perpetual existed, on Binance spot prices.

1 Jan 2019 to 31 May 2023. Shorts pay 5% a year to borrow, both sides 3 bp per
fill. Spot highs and lows are downloaded, everything else is in data/. This period
was never used to choose the rule. Run once: the result does not change.
"""
import json
from dataclasses import replace
from datetime import UTC, datetime

import cta
import h4
import live_book
import live_data
from cta_data import DAY
from research import write

START, STOP, BORROW = datetime(2019, 1, 1, tzinfo=UTC), datetime(2023, 6, 1, tzinfo=UTC), .05


def ranges():
    result, cursor = {}, live_data.ms(START)
    while cursor < live_data.ms(STOP):
        rows = json.loads(live_data.fetch(f"{live_data.SPOT}&startTime={cursor}&limit=1000"))
        for r in rows:
            result[live_data.stamp(r[0])] = float(r[2]), float(r[3])
        cursor = rows[-1][0] + 1
    return result


def proxy(bars, signal, borrow=BORROW):
    """Spot bars in the simulator's perpetual format. Only a held short pays borrow."""
    line, prior = signal
    sample, before = [], None
    for b in bars:
        charge = 0.
        if before and line[prior[before.day]] < 0:
            # Funding belongs to the position held into the boundary. Negative means shorts pay.
            charge = -b.spot_open * borrow / 365 * ((b.day - before.day) / DAY)
        sample.append(replace(b, perp_open=b.spot_open, perp_close=b.spot_close, funding_open=charge))
        before = b
    return sample


def run():
    bars = h4.load()
    signal = h4.signals(bars, cta.load_bars())["H4_slow"]
    sample = proxy([b for b in bars if START <= b.day < STOP], signal)
    hl = ranges()
    rows, curves = [], {}
    for name, options in (("published", {}), ("fixed", dict(cap=1, mode="hold", rule="loss"))):
        trades, path = live_book.run(sample, hl, signal, **options)
        curves[name] = {p["day"].date(): p["equity"] for p in path}
        rows.append(dict(rule=name, start=START.date(), end_exclusive=STOP.date(), **live_book.metrics(path, trades)))
    write("early_spot.csv", rows, digits=8)
    days = sorted(curves["published"])
    write("early_equity.csv", [dict(date=d, equity_btc=curves["published"][d], fixed_btc=curves["fixed"][d])
                               for i, d in enumerate(days) if i % 7 == 0 or d == days[-1]], digits=6)
    for r in rows:
        print({k: round(v, 2) if isinstance(v, float) else v for k, v in r.items()})


if __name__ == "__main__":
    run()
