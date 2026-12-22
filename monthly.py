"""Signal-directed monthly ETH and BTC inverse options, in USD at settlement."""
import csv
from collections import defaultdict
from datetime import date
from math import copysign, isclose
from pathlib import Path
from statistics import mean, median

import cta
import h4
import monthly_candles
import monthly_data
import surface
from research import OUT, write
from strategy import ASSETS, BASE, Leg, entry, settle

BOOK = 2 * BASE
STRUCTURES = ("short_pair", "call_pair")
WIDTHS = (0, 5, 10)


def positions(structure, signal):
    """Signed contract types per asset. 'up' means ETH outperforms BTC."""
    if structure not in STRUCTURES or signal not in ("up", "down"):
        raise ValueError("Invalid structure or signal")
    strong, weak = ASSETS if signal == "up" else ASSETS[::-1]
    favoured = ("P", -1) if structure == "short_pair" else ("C", 1)
    return {strong: favoured, weak: ("C", -1)}


def signal_series():
    # Key by the time the candle finishes, rather than its opening timestamp.
    macd = cta.signal_line(h4.load(), fast=72, slow=156, period=54)
    return {stamp+h4.STEP: value for stamp, value in macd.items()}


def roll_data(source=monthly_data.DATA, *, candles=False):
    """Load reconstructed strike marks or the near-ATM last-trade check."""
    groups = defaultdict(dict)
    with source.open() as stream:
        for r in csv.DictReader(stream):
            day, expiry = map(date.fromisoformat, (r["entry"], r["expiry"]))
            if (day != monthly_data.last_friday(day.year, day.month)
                    or expiry != monthly_data.next_month(day)):
                raise ValueError("Unexpected monthly calendar")
            asset = r["asset"]
            index, delivery, strike = (float(r[k]) for k in ("index", "settle", "strike"))
            forward = index if candles else float(r["forward"])
            chain = groups[day].setdefault(asset, dict(index=index, forward=forward,
                                                       settle=delivery, quotes={}))
            if (chain["index"], chain["forward"], chain["settle"]) != (index, forward, delivery):
                raise ValueError("Inconsistent strike observations")
            if candles:
                if not 0 < float(r["age_upper_s"]) <= 3600 or float(r["volume"]) <= 0:
                    raise ValueError("Invalid last trade")
                chain["quotes"][strike, r["kind"]] = dict(mark=float(r["coin"]), printed=True)
            else:
                for kind in ("C", "P"):
                    mark = surface.premium(forward, strike, float(r["iv"]), monthly_data.term(day, expiry), kind)
                    chain["quotes"][strike, kind] = dict(mark=mark, printed=kind in r["sides"])
    prior = None
    for day, book in sorted(groups.items()):
        if set(book) != set(ASSETS) or (prior and day != prior):
            raise ValueError(f"Unpaired or nonconsecutive entry {day}")
        for chain in book.values():
            if {kind for _, kind in chain["quotes"]} != {"C", "P"}:
                raise ValueError(f"Incomplete chain on {day}")
        prior = monthly_data.next_month(day)
        yield day, prior, book


def dvol_data(source=Path("data/monthly_dvol.csv")):
    """Theoretical spot strikes and flat 30-day index IV, without listed strikes."""
    with source.open() as stream:
        rows = list(csv.DictReader(stream))
    for before, after in zip(rows, rows[1:]):
        day, expiry = map(date.fromisoformat, (before["date"], after["date"]))
        if monthly_data.next_month(day) != expiry:
            raise ValueError("Missing DVOL month")
        book = {}
        for asset in ASSETS:
            key = asset.lower()+"_delivery"
            spot, delivery = float(before[key]), float(after[key])
            vol = float(before[asset.lower()+"_dvol"])
            quotes = {}
            for width in WIDTHS:
                for kind, sign in (("C", 1), ("P", -1)):
                    strike = spot*(1 + sign*width/100)
                    mark = surface.premium(spot, strike, vol, (expiry-day).days/365, kind)
                    quotes[strike, kind] = dict(mark=mark)
            book[asset] = dict(index=spot, forward=spot, settle=delivery, quotes=quotes)
        yield day, expiry, book


def select(chain, kind, width):
    forward = chain["forward"]
    sign = 1 if kind == "C" else -1
    strikes = [k for k, side in chain["quotes"] if side == kind]
    center = min(strikes, key=lambda k: (abs(k-forward), k))
    if not width:
        return center
    outside = [k for k in strikes if sign*(k-center) > 0 and sign*(k-forward) > 0]
    target = forward*(1 + sign*width/100)
    return min(outside, key=lambda k: (abs(k-target), k))


def trade(day, expiry, book, signal, structure, width, slip, *, cross=False, hedge_width=None):
    """Hold both legs to expiry. Cross observed quotes when supplied."""
    if slip < 0 or width < 0:
        raise ValueError("Negative slippage or strike offset")
    if hedge_width is not None and (width or hedge_width <= 0):
        raise ValueError("Protect ATM positions with positive wing widths")
    legs, quotes = [], []
    instructions = positions(structure, signal) if signal != "flat" else {}
    details = {}
    gross_debit = 0.
    for asset in ASSETS:
        chain = book[asset]
        prefix = asset.lower()+"_"
        details.update({prefix+"index": chain["index"], prefix+"settle": chain["settle"]})
        if not instructions:
            continue
        kind, side = instructions[asset]
        for offset in ((width, hedge_width) if hedge_width else (width,)):
            opposing = bool(hedge_width and offset)
            signed = -side if opposing else side
            k = select(chain, kind, offset)
            q = chain["quotes"][k, kind]
            quotes.append(q)
            ref = q["ask" if signed > 0 else "bid"] if cross else q["mark"]
            fill = ref + copysign(slip/10000, signed)
            if fill <= 0:
                raise ValueError(f"Nonpositive fill for {asset} {kind} {k} on {day}")
            role = ("wing_" if offset else "atm_") + ("put" if kind == "P" else "call")
            qty = signed * BASE / chain["index"]
            leg = Leg(asset, role, k, qty, chain["index"], fill)
            legs.append(leg)
            gross_debit += signed * BASE * q["mark"]
            key = prefix + ("hedge_" if opposing else "")
            payout, fee = leg.settle(chain["settle"])
            details.update({key+"leg": ("buy_" if signed > 0 else "sell_")+kind,
                            key+"strike": k, key+"qty": qty, key+"fill_coin": fill,
                            key+"pnl": payout-leg.debit-leg.trade_fee-fee})
    debit, entry_fees = entry(legs)
    intrinsic, delivery_fees = settle(legs, {a: book[a]["settle"] for a in ASSETS}) if legs else (0., 0.)
    gross = intrinsic - gross_debit
    costs = debit - gross_debit + entry_fees + delivery_fees
    pnl = intrinsic - debit - entry_fees - delivery_fees
    if not isclose(gross - costs, pnl, abs_tol=1e-8):
        raise ArithmeticError("Option cash flows did not reconcile")
    moves = {a: book[a]["settle"]/book[a]["index"] for a in ASSETS}
    if hedge_width:
        details["wing_pct"] = hedge_width
    return dict(entry=day, expiry=expiry, signal=signal, structure=structure, otm_pct=width,
                slip_bp=slip, pnl=pnl, gross_pnl=gross, costs=costs, premium_debit=debit,
                intrinsic=intrinsic, trade_fees=entry_fees, delivery_fees=delivery_fees,
                ethbtc_pct=100*(moves["ETH"]/moves["BTC"]-1),
                printed_sides=sum(q["printed"] for q in quotes)
                    if all("printed" in q for q in quotes) else None, **details)


def period_stats(rows):
    """USD equity on expiry dates only. Fixed gross notional, no size progression."""
    values = [r["pnl"] for r in rows]
    if not values:
        return dict(n=0)
    nav = peak = minimum = BOOK
    high_day = rows[0]["entry"]
    longest = 0
    worst_dd = 0.
    open_longest = False
    underwater = False
    for r in rows:
        nav += r["pnl"]
        minimum = min(minimum, nav)
        worst_dd = min(worst_dd, nav/peak-1)
        if underwater or nav < peak:
            days = (r["expiry"]-high_day).days
            if days >= longest:
                longest, open_longest = days, nav < peak
        underwater = nav < peak
        if not underwater:
            peak, high_day = nav, r["expiry"]
    days = (rows[-1]["expiry"]-rows[0]["entry"]).days
    growth = (nav/BOOK)**(365.25/days)-1 if minimum > 0 else None
    return dict(n=len(rows), net=sum(values), mean=mean(values), median=median(values),
                wins=sum(v>0 for v in values), worst=min(values), best=max(values),
                worst_expiry=rows[values.index(min(values))]["expiry"],
                ex_worst=sum(values)-min(values), ex_best=sum(values)-max(values),
                costs=sum(r["costs"] for r in rows), return_pct=100*(nav/BOOK-1),
                cagr_pct=100*growth if growth is not None else None, min_equity=minimum,
                max_dd_pct=100*worst_dd, calmar=growth/abs(worst_dd) if growth is not None and worst_dd else None,
                longest_drawdown_days=longest, longest_open=int(open_longest),
                end_below_peak_days=(rows[-1]["expiry"]-high_day).days)


def simulate(data, lines, *, costs=(3, 10), widths=WIDTHS, mapping="signal", cross=False, hour=8,
             hedge_width=None):
    for day, expiry, book in data:
        stamp = h4.midnight(day).replace(hour=hour)
        value = lines[stamp]
        signal = "up" if value > 0 else "down" if value < 0 else "flat"
        if mapping == "reverse" and signal != "flat":
            signal = "down" if signal == "up" else "up"
        elif mapping in ("up", "down"):
            signal = mapping
        elif mapping not in ("signal", "reverse"):
            raise ValueError("Unknown signal mapping")
        for slip in costs:
            for width in widths:
                for name in STRUCTURES:
                    yield dict(signal_close=stamp, signal_line=value,
                               **trade(day, expiry, book, signal, name, width, slip, cross=cross,
                                       hedge_width=hedge_width))


def summarize(rows, sample, mapping="signal"):
    grouped = defaultdict(list)
    for r in rows:
        grouped[r["structure"], r["otm_pct"], r["slip_bp"]].append(r)
    for (name, width, slip), group in grouped.items():
        fields = {}
        for sign in ("up", "down"):
            part = [r["pnl"] for r in group if r["signal"] == sign]
            fields.update({sign+"_n": len(part), sign+"_net": sum(part),
                           sign+"_mean": mean(part) if part else None})
        yield dict(sample=sample, mapping=mapping, structure=name, otm_pct=width, slip_bp=slip,
                   **period_stats(group), **fields)


def comparison(rows):
    """Side-by-side settlement ledger, one line per 3 bp ATM roll."""
    by_day = defaultdict(dict)
    for r in rows:
        if r["otm_pct"] == 0 and r["slip_bp"] == 3:
            by_day[r["entry"]][r["structure"]] = r
    equity = dict.fromkeys(STRUCTURES, BOOK)
    peak = equity.copy()
    for day, pair in sorted(by_day.items()):
        r = pair["short_pair"]
        row = dict(entry=day, expiry=r["expiry"], signal=r["signal"],
                   eth_pct=100*(r["eth_settle"]/r["eth_index"]-1),
                   btc_pct=100*(r["btc_settle"]/r["btc_index"]-1),
                   ethbtc_pct=r["ethbtc_pct"])
        for name in STRUCTURES:
            pnl = pair[name]["pnl"]
            equity[name] += pnl
            peak[name] = max(peak[name], equity[name])
            row.update({name+"_pnl": pnl, name+"_cumulative": equity[name]-BOOK,
                        name+"_dd_pct": 100*(equity[name]/peak[name]-1)})
        yield row


def run():
    OUT.mkdir(exist_ok=True)
    lines = signal_series()
    summary = []
    for sample, raw, filename in (
        ("monthly", roll_data(), "monthly_trades.csv"),
        ("candles", roll_data(monthly_candles.DATA, candles=True), "monthly_candles.csv"),
        ("dvol", dvol_data(), "monthly_proxy.csv"),
    ):
        data = list(raw)
        widths = (0,) if sample == "candles" else WIDTHS
        trades = list(simulate(data, lines, widths=widths))
        write(filename, trades, digits=10)
        summary.extend(summarize(trades, sample))
        if sample == "monthly":
            write("monthly_comparison.csv", list(comparison(trades)), digits=4)
        if sample != "candles":
            hedged = list(simulate(data, lines, widths=(0,), hedge_width=10))
            summary.extend(summarize(hedged, sample+"_spreads"))
            if sample == "monthly":
                write("monthly_spreads.csv", hedged, digits=10)
        for mapping in ("up", "down", "reverse"):
            bench = list(simulate(data, lines, costs=(3,), widths=(0,), mapping=mapping))
            summary.extend(summarize(bench, sample, mapping))
    write("monthly_summary.csv", summary, digits=10)


if __name__ == "__main__":
    run()
