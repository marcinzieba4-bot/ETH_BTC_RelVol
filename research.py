"""Reproduce the weekly tests from the included reduced observations."""
import csv
from collections import defaultdict
from datetime import date, timedelta
from math import ceil, exp, log, pi, sqrt
from pathlib import Path
from statistics import mean, median, stdev

from market import select_strikes
from strategy import ASSETS, BASE, BUFFER, WINDOW, bounds, entry, forecast, package, settle
from surface import CACHE, TERM, premium

OUT = Path("results")
WEEK = timedelta(days=7)
VARIANTS = {
    # Protection, fraction of ETH wings sold
    "Bare": (False, 0),
    "BTC protected": (True, 0),
    "Half ETH wings": (True, .5),
    "Both wings": (True, 1),
}


REVERSE_VARIANTS = {
    "Bare": (False, 0),
    "ETH protected": (True, 0),
    "Half BTC wings": (True, .5),
    "Both wings": (True, 1),
}


def observations(path=CACHE):
    groups = defaultdict(lambda: defaultdict(dict))
    with path.open() as inp:
        for row in csv.DictReader(inp):
            d = date.fromisoformat(row["entry"])
            groups[d][row["asset"]][float(row["strike"])] = row
    if not groups:
        raise ValueError("Empty observations")
    prev = None
    for d, group in sorted(groups.items()):
        if d.weekday() != 4 or (prev and d != prev + WEEK) or set(group) != set(ASSETS):
            raise ValueError(f"Unpaired or nonweekly observations at {d}")
        yield d, group
        prev = d


def quotes_for(group, eth_width=.10, btc_width=.05):
    quotes = []
    for a, width in zip(ASSETS, (eth_width, btc_width)):
        chain = group[a]
        first = next(iter(chain.values()))
        f, spot = float(first["forward"]), float(first["index"])
        # Both call and put are modeled from the median mark IV at the same
        # strike. Require a print on at least one side, with no extrapolation.
        strikes = select_strikes({"P": chain, "C": chain}, f, width)
        for role, k in strikes.items():
            kind = "C" if role.endswith("call") else "P"
            vol = float(chain[k]["iv"])
            quotes.append(dict(asset=a, role=role, strike=k, index=spot, forward=f, iv=vol,
                               mark=premium(f, k, vol, TERM, kind),
                               printed=kind in chain[k]["sides"]))
    return quotes


def prices(group, key):
    return {a: float(next(iter(group[a].values()))[key]) for a in ASSETS}


def returns(group):
    s, t = prices(group, "index"), prices(group, "settle")
    return {a: t[a] / s[a] for a in ASSETS}


def vega_ratio(quotes):
    """BTC / ETH notional for equal absolute net vega of the winged packages."""
    vegas = dict.fromkeys(ASSETS, 0.0)
    for q in quotes:
        w = q["iv"] * sqrt(TERM)
        d1 = log(q["forward"] / q["strike"]) / w + w / 2
        sign = 1 if q["role"].startswith("atm") else -1
        vegas[q["asset"]] += sign * sqrt(TERM/(2*pi)) * exp(-d1**2 / 2)
    if min(vegas.values()) <= 0:
        raise ValueError("Cannot match vegas with positive position sizes")
    return vegas["ETH"] / vegas["BTC"]


def evaluate(dataset, variant, ew=.10, bw=.05, slip_bp=3, combo=False, ratio=1.0,
             *, long_asset="ETH"):
    variants = REVERSE_VARIANTS if long_asset == "BTC" else VARIANTS
    protect, sale = variants[variant]
    past, rows = [], []
    for d, group in dataset:
        quotes = quotes_for(group, ew, bw)
        s, t = prices(group, "index"), prices(group, "settle")
        scale = vega_ratio(quotes) if ratio == "vega" else ratio
        units = {"ETH": BASE / s["ETH"], "BTC": BASE * scale / s["BTC"]}
        legs = package(quotes, units, sale, protect, slip_bp, long_asset=long_asset)
        debit, opening = entry(legs, combo)
        model_debit, _ = entry(package(quotes, units, sale, protect, 0, long_asset=long_asset))
        expected = forecast(legs, past) if variant == "Both wings" else None
        edge = expected - debit - opening if expected is not None else None
        # This test is intentionally continuous at target notional. Risk and
        # quantity constraints for an actual ticket are separate in ticket.py.
        cash, delivery = settle(legs, t)
        pnl = cash - debit - opening - delivery
        traded = {(l.asset, l.role) for l in legs}
        row = dict(entry=d, expiry=d + WEEK, variant=variant, premium=debit,
                   slippage=debit - model_debit, trade_fees=opening, intrinsic=cash,
                   delivery_fees=delivery, pnl=pnl, forecast=expected, edge=edge,
                   signal=(edge >= BASE * BUFFER if edge is not None else None),
                   actual_sides=sum(q["printed"] for q in quotes if (q["asset"], q["role"]) in traded),
                   zero_sale=any(l.coin <= 0 for l in legs))
        if long_asset == "BTC":
            row.update(gross_pnl=cash-model_debit, costs=cash-model_debit-pnl)
        if variant == "Both wings":
            cap, minimum = bounds(legs)
            if long_asset == "BTC":
                row.update(eth_cap=cap, smaller_btc_cap=minimum)
            else:
                row.update(btc_cap=cap, smaller_eth_cap=minimum, vega_ratio=vega_ratio(quotes))
            row["worst_before_delivery"] = -cap - debit - opening
        for a in ASSETS:
            qs = {q["role"]: q for q in quotes if q["asset"] == a}
            row.update({a+"_spot": s[a], a+"_settle": t[a], a+"_iv": qs["atm_call"]["iv"],
                        a+"_lower": qs["wing_put"]["strike"], a+"_atm": qs["atm_call"]["strike"],
                        a+"_upper": qs["wing_call"]["strike"]})
        rows.append(row)
        past.append(returns(group))
    return rows


def summary(name, rows):
    p = [r["pnl"] for r in rows]
    if not p:
        return dict(variant=name, n=0)
    total = peak = dd = 0.0
    for x in p:
        total += x
        peak = max(peak, total)
        dd = min(dd, total - peak)
    return dict(variant=name, n=len(p), premium=mean(r["premium"] for r in rows),
                entry_fees=mean(r["trade_fees"] for r in rows),
                delivery=mean(r["delivery_fees"] for r in rows),
                intrinsic=mean(r["intrinsic"] for r in rows),
                avg_pnl=mean(p), total_pnl=total, win_pct=100 * sum(x > 0 for x in p)/len(p),
                worst=min(p), best=max(p), worst_5pct_mean=mean(sorted(p)[:ceil(.05*len(p))]),
                max_dd=dd, se_iid=stdev(p)/sqrt(len(p)) if len(p)>1 else None)


def write(name, rows, *, digits=6):
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with (OUT/name).open("w", newline="") as out:
        writer = csv.DictWriter(out, fields, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: round(v, digits) if isinstance(v, float) else v for k, v in row.items()})


def reverse_summary(name, rows):
    """Report just the observations with positive modeled sale prices."""
    filled = [r for r in rows if not r["zero_sale"]]
    result = summary(name, filled)
    if filled:
        result.update(gross_pnl=mean(r["gross_pnl"] for r in filled),
                      slippage=mean(r["slippage"] for r in filled),
                      costs=mean(r["costs"] for r in filled),
                      worst_expiry=min(filled, key=lambda r: r["pnl"])["expiry"])
    return result


def reverse_study(data):
    runs = {v: evaluate(data, v, long_asset="BTC") for v in REVERSE_VARIANTS}
    swapped = evaluate(data, "Both wings", ew=.05, bw=.10, long_asset="BTC")
    runs["Swapped widths"] = [dict(r, variant="Swapped widths") for r in swapped]
    write("reverse_weekly.csv", [r for rows in runs.values() for r in rows])
    stats = [reverse_summary(v, rows) for v, rows in runs.items()]
    for v in ("Bare", "Both wings"):
        rows = runs[v]
        mid = len(rows)//2
        stats.extend([reverse_summary(v + ", first half", rows[:mid]),
                      reverse_summary(v + ", second half", rows[mid:])])
    full = runs["Both wings"]
    stats.append(reverse_summary("Both wings, signal only", [r for r in full if r["signal"]]))
    stats.append(reverse_summary("Both wings, all eight printed", [r for r in full if r["actual_sides"] == 8]))
    write("reverse_summary.csv", stats)
    cases = []
    for v in ("Bare", "ETH protected", "Both wings"):
        for cost in (0, 3, 6):
            for combo in ([False] if v == "Bare" else [False, True]):
                rows = evaluate(data, v, slip_bp=cost, combo=combo, long_asset="BTC")
                label = f"{v}, {cost} bp per leg, combo={combo}"
                cases.append(reverse_summary(label, rows))
    write("reverse_costs.csv", cases)


def run():
    OUT.mkdir(exist_ok=True)
    data = list(observations())
    runs = {v: evaluate(data, v) for v in VARIANTS}
    write("weekly.csv", [r for rows in runs.values() for r in rows])
    stats = [summary(v, rows) for v, rows in runs.items()]
    full = runs["Both wings"]
    ratios = [r["ETH_iv"] / r["BTC_iv"] for r in full]
    cheap_iv = [r for i, r in enumerate(full)
                if i >= WINDOW and ratios[i] < median(ratios[i-WINDOW:i])]
    stats.extend([summary("Both, first half", full[:len(full)//2]),
                  summary("Both, second half", full[len(full)//2:]),
                  summary("Both, after warmup", full[WINDOW:]),
                  summary("Both, signal only", [r for r in full if r["signal"]]),
                  summary("Both, IV ratio below trailing median", cheap_iv),
                  summary("Both, all eight printed", [r for r in full if r["actual_sides"] == 8])])
    write("summary.csv", stats)
    cases = []
    for ew in (.075, .10, .125):
        for bw in (.04, .05, .06):
            rows = evaluate(data, "Both wings", ew, bw)
            cases.append(summary(f"ETH {ew:.1%} BTC {bw:.0%}", [r for r in rows if not r["zero_sale"]]))
    for cost in (0, 3, 6):
        for combo in (False, True):
            rows = [r for r in evaluate(data, "Both wings", slip_bp=cost, combo=combo)
                    if not r["zero_sale"]]
            label = f"{cost} bp per leg, combo={combo}"
            cases.append(summary(label, rows))
            cases.append(summary(label + ", signal only", [r for r in rows if r["signal"]]))
    cases.append(summary("Match net vega", evaluate(data, "Both wings", ratio="vega")))
    for ratio in (.75, 1.25):
        cases.append(summary(f"BTC size {ratio:.0%}", evaluate(data, "Both wings", ratio=ratio)))
    write("sensitivity.csv", cases)
    reverse_study(data)
    print((OUT/"summary.csv").read_text())
    print("Long BTC / short ETH")
    print((OUT/"reverse_summary.csv").read_text())


if __name__ == "__main__":
    run()
