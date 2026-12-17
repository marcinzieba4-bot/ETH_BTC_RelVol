"""Price a read-only weekly paper trade from live quotes or the saved example."""
import argparse
import json
from datetime import UTC, date, datetime, time, timedelta
from math import floor
from pathlib import Path
from statistics import median

from history import COLUMNS, deliveries, observe
from market import expiry_tag, snapshot
from research import WEEK, observations, returns
from surface import reconstruct
from strategy import ASSETS, BUFFER, WINDOW, bounds, entry, forecast, package, settle

EXAMPLE_EXPIRY = date(2026, 12, 25)


def recent_history(asof):
    """Reuse the bundled data, filling missing settled weeks before fetching quotes."""
    last = asof.date() - timedelta(days=(asof.weekday() - 4) % 7)
    if asof < datetime.combine(last, time(8), UTC):
        last -= WEEK
    cache = dict(observations())
    dates = [last - i * WEEK for i in range(WINDOW, 0, -1)]
    missing = [d for d in dates if d not in cache]
    if missing:
        prices = {a: deliveries(a, missing[0] + WEEK) for a in ASSETS}
        for d in missing:
            cache[d] = {}
            for a in ASSETS:
                price = prices[a].get(d + WEEK)
                if price is None:
                    raise ValueError(f"No {a} settlement published for {d + WEEK}")
                rows = observe(a, d, price)
                if not rows:
                    raise ValueError(f"Missing history for {a} on {d}")
                data = [dict(zip(COLUMNS, map(str, row))) for row in rows]
                cache[d][a] = {r["strike"]: r for r in reconstruct(data)}
    return [(d, cache[d]) for d in dates]


def sizing(quotes, max_risk, *, long_asset="ETH", require_tail=True):
    """Match dollar exposures within 5%, subject to risk, lot and displayed size."""
    index = {a: median(q["index"] for q in quotes if q["asset"] == a) for a in ASSETS}
    quotes = [dict(q, index=index[q["asset"]]) for q in quotes]
    limit = {}
    for a in ASSETS:
        def size(q):
            buy = (a == long_asset) == q["role"].startswith("atm")
            return q["ask_size" if buy else "bid_size"]
        limit[a] = min(size(q) for q in quotes if q["asset"] == a)
    for i in range(floor(limit["BTC"] * 10 + 1e-8), 0, -1):
        btc = i / 10
        target = btc * index["BTC"]
        eth = round(target / index["ETH"])
        if eth < 1 or eth > limit["ETH"] or abs(eth * index["ETH"] / target - 1) > .05:
            continue
        legs = package(quotes, {"BTC": btc, "ETH": eth}, long_asset=long_asset)
        cap, small = bounds(legs)
        cost = sum(entry(legs))
        # Up to two ITM legs per asset, reserving on 150% of entry index.
        reserve = .00015 * 2 * 1.5 * (target + eth * index["ETH"])
        loss = cap + cost + reserve
        if loss <= max_risk and (not require_tail or small > loss):
            return legs, reserve
    return None


def screen(quotes, expiry, dataset, max_risk, *, long_asset="ETH"):
    """The saved example is evaluated as of its original timestamp."""
    if {q["instrument"].split("-")[1] for q in quotes} != {expiry_tag(expiry)}:
        raise ValueError("Mismatched expiry")
    if expiry.weekday() != 4:
        raise ValueError("This test requires a Friday expiry")
    asof = datetime.fromtimestamp(max(q["timestamp"] for q in quotes) / 1000, UTC)
    start = datetime.combine(expiry - WEEK, time(9), UTC)
    active = start <= asof < start + timedelta(minutes=10)
    if asof >= datetime.combine(expiry, time(8), UTC):
        raise ValueError("Expired instrument")
    completed = [(d, returns(group)) for d, group in dataset
                 if datetime.combine(d + WEEK, time(8), UTC) <= asof]
    history_ok = (len(completed) >= WINDOW and
                  asof < datetime.combine(completed[-1][0] + 2 * WEEK, time(8), UTC))
    short_asset = "ETH" if long_asset == "BTC" else "BTC"
    ticket = sizing(quotes, max_risk, long_asset=long_asset)
    reasons = []
    if not ticket:
        # Show the price and stress scenarios on a rejected shape. This
        # fallback is diagnostic only and can never produce a candidate.
        ticket = sizing(quotes, max_risk, long_asset=long_asset, require_tail=False)
        if not ticket:
            return "SKIP. No balanced lot fits displayed size and risk budget."
        reasons.append(f"{long_asset} wing payout too small to cover stressed {short_asset} loss")
    legs, reserve = ticket
    cap, small = bounds(legs)
    debit, opening = entry(legs)
    cost = debit + opening
    side = {l.asset: abs(l.qty)*l.index for l in legs}
    reference = side["ETH"]
    if not active:
        reasons.append("Outside Friday 09:00–09:10 UTC")
    lines = [f"Observed {asof.isoformat(timespec='seconds')}  |  Expiry {expiry} 08:00 UTC",
             f"Illustrative risk budget ${max_risk:,.2f}  |  USD per asset {side['ETH']:,.2f} ETH / {side['BTC']:,.2f} BTC",
             "Asset  Quantity  Role          Strike    Coin price    USD debit"]
    for l in legs:
        lines.append(f"{l.asset:5} {l.qty:+9g}  {l.role:10}  {l.strike:8g}    {l.coin:10.5f}   {l.debit:10.2f}")
    net = f"Debit with fees ${cost:.2f}" if cost >= 0 else f"Credit after fees ${-cost:.2f}"
    premium = f"Premium ${debit:.2f}" if debit >= 0 else f"Premium credit ${-debit:.2f}"
    lines.extend(["", f"{premium}  |  Entry fees ${opening:.2f}  |  {net}",
                  f"{short_asset} intrinsic cap ${cap:.2f}  |  Smaller {long_asset} wing payout ${small:.2f}",
                  f"Worst expiry loss before delivery fees ${cap+cost:.2f}  |  With stress reserve ${cap+cost+reserve:.2f}"])
    if history_ok:
        payout = forecast(legs, [r for _, r in completed])
        ceiling = payout - reference * BUFFER
        limit = (f"Maximum debit including entry fees ${ceiling:.2f}" if ceiling >= 0
                 else f"Minimum credit after entry fees ${-ceiling:.2f}")
        expected = f"${payout:.2f}" if payout >= 0 else f"-${-payout:.2f}"
        lines.append(f"Prior {WINDOW} weeks imply {expected} after delivery fees. {limit}.")
        if cost > ceiling:
            reasons.append("Debit exceeds forecast less buffer" if ceiling >= 0 else "Insufficient credit")
    else:
        reasons.append("incomplete or stale historical window")
    strikes = {(l.asset, l.role): l.strike for l in legs}
    lines.extend(["", "Expiry P&L in USD after modeled fees. Rows are ETH prices, columns BTC.",
                  "  ETH/BTC" + "".join(f"{strikes['BTC', r]:>12g}" for r in ("wing_put", "atm_put", "wing_call"))])
    for erole in ("wing_put", "atm_put", "wing_call"):
        e = strikes["ETH", erole]
        row = f"{e:9g}"
        for brole in ("wing_put", "atm_put", "wing_call"):
            gross, delivery = settle(legs, {"ETH": e, "BTC": strikes["BTC", brole]})
            row += f"{gross-delivery-cost:12.2f}"
        lines.append(row)
    status = "SKIP. " + ". ".join(reasons) + "." if reasons else "PAPER CANDIDATE. Verify margin and fills."
    lines += ["", status]
    return "\n".join(lines)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--expiry", type=date.fromisoformat, help="Query Deribit for YYYY-MM-DD. Omit for offline replay.")
    p.add_argument("--risk", type=float, default=500, help="USD stress budget for a hypothetical position")
    p.add_argument("--reverse", action="store_true", help="Buy BTC, sell ETH and reverse the wings at the same strikes.")
    args = p.parse_args()
    if args.expiry:
        if args.expiry.weekday() != 4:
            p.error("Choose a Friday expiry.")
        dataset = recent_history(datetime.now(UTC))
        rows = snapshot(args.expiry)
    else:
        dataset = list(observations())
        rows = json.loads(Path("data/example.json").read_text())
    print(screen(rows, args.expiry or EXAMPLE_EXPIRY, dataset, args.risk,
                 long_asset="BTC" if args.reverse else "ETH"))
