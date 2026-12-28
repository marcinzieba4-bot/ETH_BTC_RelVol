"""The slow four-hour rule before the ETHBTC perpetual existed, on Binance spot prices.

1 Jan 2019 to 31 May 2023, 3 bp per fill. An earlier version charged every short 5% a year
to borrow. That was an assumption, and wrong for most of the period. This one uses the
ETHUSDT minus BTCUSDT perpetual funding published since January 2020 and keeps 5% a year,
against either side, only for 2019. The rule loses money both ways.
"""
import csv
import json
from dataclasses import replace
from datetime import UTC, date, datetime

import adaptive
import calmar
import cta
import h4
import live_data
import recovery
from cta_data import DAY
from h4 import STEP
from research import write

START, STOP, ASSUMED = datetime(2019, 1, 1, tzinfo=UTC), datetime(2023, 6, 1, tzinfo=UTC), .05


def ranges():
    result, cursor = {}, live_data.ms(START)
    while cursor < live_data.ms(STOP):
        rows = json.loads(live_data.fetch(f"{live_data.SPOT}&startTime={cursor}&limit=1000"))
        for r in rows:
            result[live_data.stamp(r[0])] = float(r[2]), float(r[3])
        cursor = rows[-1][0] + 1
    return result


def funding():
    with open("data/ethbtc_early.csv") as stream:
        return {date.fromisoformat(r["day"]): (float(r["net_funding_midnight"]), float(r["net_funding_later"]))
                for r in csv.DictReader(stream) if r["net_funding_later"]}


def proxy(bars, signal):
    """Spot bars in the simulator's perpetual format. A positive charge is paid by longs."""
    line, prior = signal
    net, sample, before, owed = funding(), [], None, 0.
    for b in bars:
        midnight, later = net.get(b.day.date(), (None, None))
        if midnight is None:
            side = cta.target("two_sided", line[prior[before.day]]) if before else 0
            charge = side * b.spot_open * ASSUMED / 365 * ((b.day - before.day) / DAY) if before else 0.
        else:
            # The daily file sums the 08:00 and 16:00 payments. An outage can skip a bar, so carry what is due.
            if before and before.day.date() != b.day.date():
                owed += midnight
            if before:
                owed += later / 2 * sum(before.day.hour < h <= b.day.hour for h in (8, 16) if before.day.date() == b.day.date())
            charge, owed = owed * b.spot_open, 0.
        sample.append(replace(b, perp_open=b.spot_open, perp_close=b.spot_close, funding_open=charge))
        before = b
    return sample


def run():
    bars = h4.load()
    signal = h4.signals(bars, cta.load_bars())["H4_slow"]
    sample = proxy([b for b in bars if START <= b.day < STOP], signal)
    hl, rows = ranges(), []
    for name, cap, mode, rule in (("double2 with recovery exit", 2, "resume", "high"), ("fixed", 1, "hold", "loss")):
        for until in (datetime(2023, 1, 1, tzinfo=UTC), STOP):
            trades, path = recovery.simulate([b for b in sample if b.day < until], hl, signal, cap, None, 3, mode, exit_rule=rule)
            perf = calmar.performance([1.] + [p["equity"] for p in path], (path[-1]["day"] + STEP - path[0]["day"]) / DAY)
            risk = adaptive.recovery_metrics(path, perf["max_dd_pct"])
            rows.append(dict(rule=name, start=START.date(), end_exclusive=until.date(), return_pct=100 * (path[-1]["equity"] - 1), **perf,
                             longest_below_high_days=risk["longest_drawdown_days"], trades=sum(t["exit_reason"] != "cutoff" for t in trades),
                             funding_btc=sum(t["carry"] for t in trades)))
    write("early_spot.csv", rows, digits=8)
    for r in rows:
        print({k: round(v, 2) if isinstance(v, float) else v for k, v in r.items()})


if __name__ == "__main__":
    run()
