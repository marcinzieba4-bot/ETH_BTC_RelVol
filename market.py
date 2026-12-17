"""Read-only, two-sided Deribit inverse option quotes. All timestamps are UTC ms."""

import argparse
from datetime import UTC, date, datetime, time
import json
import math
from time import sleep, time as unix_time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen


def _public(method, **params):
    url = f"https://www.deribit.com/api/v2/public/{method}?{urlencode(params)}"
    for attempt in range(3):
        try:
            with urlopen(url, timeout=10) as response:
                body = json.load(response)
            break
        except HTTPError as exc:
            if exc.code != 429 or attempt == 2:
                raise
            sleep(float(exc.headers.get("Retry-After", 2**attempt)))
    if "error" in body:
        raise RuntimeError(f"Deribit {method} failed: {body['error']}")
    return body["result"]


def _nearest(strikes, target):
    return min(strikes, key=lambda k: (abs(k - target), k))


def select_strikes(chain, forward, width):
    puts, calls = chain["P"], chain["C"]
    common = puts.keys() & calls.keys()
    if not common:
        raise ValueError("No matching call and put for this expiry")
    atm = _nearest(common, forward)
    lower = [k for k in puts if k < min(atm, forward)]
    upper = [k for k in calls if k > max(atm, forward)]
    if not lower or not upper:
        raise ValueError("No strictly OTM wing on at least one side")
    return {
        "atm_put": atm, "atm_call": atm,
        "wing_put": _nearest(lower, atm * (1 - width)),
        "wing_call": _nearest(upper, atm * (1 + width)),
    }


def _listing(asset, tag):
    rows = _public("get_book_summary_by_currency", currency=asset, kind="option")
    chain = {"P": {}, "C": {}}
    for row in rows:
        name = row["instrument_name"]
        if name.startswith(f"{asset}-{tag}-"):
            _, _, strike, cp = name.split("-")
            chain[cp][float(strike.replace("d", "."))] = name
            forward = row["underlying_price"]
    if not chain["P"] or not chain["C"]:
        raise ValueError(f"No inverse option chain for {asset}-{tag}")
    return chain, forward


def _quote(leg):
    asset, role, strike, name = leg
    data = _public("ticker", instrument_name=name)
    if data["instrument_name"] != name or data["state"] != "open":
        raise ValueError(f"Missing or mismatched open instrument {name}")
    bid, ask = data.get("best_bid_price"), data.get("best_ask_price")
    bid_size, ask_size = data.get("best_bid_amount"), data.get("best_ask_amount")
    index, forward = data.get("index_price"), data.get("underlying_price")
    fields = (bid, ask, bid_size, ask_size, index, forward, data.get("timestamp"))
    if not all(v and math.isfinite(v) and v > 0 for v in fields) or bid > ask:
        raise ValueError(f"Missing or invalid two-sided quote for {name}")
    iv = data.get("mark_iv")
    return dict(asset=asset, role=role, instrument=name, strike=strike,
                index=index, forward=forward, bid=bid, ask=ask,
                bid_size=bid_size, ask_size=ask_size, timestamp=data["timestamp"],
                iv=iv / 100 if iv is not None else None)


def expiry_tag(expiry):
    month = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()[expiry.month - 1]
    return f"{expiry.day}{month}{expiry.year % 100:02d}"


def snapshot(expiry: date, eth_width: float = 0.10, btc_width: float = 0.05) -> list[dict]:
    """Fetch eight indicative quotes. Widths and IV are fractions, premiums are in coin.

    Choose listed strikes nearest the targets, breaking ties toward the lower strike.
    No order is placed. Quotes are separate observations and can move before execution.
    """
    widths = {"ETH": eth_width, "BTC": btc_width}
    if not all(0 < w < 1 for w in widths.values()):
        raise ValueError("Each wing width must be between 0 and 1, exclusive")
    if datetime.combine(expiry, time(8), UTC).timestamp() <= unix_time():
        raise ValueError("Expiry must be in the future")
    tag = expiry_tag(expiry)
    chains, legs = {}, []
    for asset, width in widths.items():
        chain, forward = _listing(asset, tag)
        chains[asset] = chain
        for role, strike in select_strikes(chain, forward, width).items():
            cp = "P" if role.endswith("put") else "C"
            legs.append((asset, role, strike, chain[cp][strike]))
    quotes = [_quote(leg) for leg in legs]
    now = unix_time() * 1000
    stamps = [q["timestamp"] for q in quotes]
    if max(stamps) - min(stamps) > 10_000 or any(abs(now - t) > 15_000 for t in stamps):
        raise ValueError("Stale or asynchronous quotes. Check the clock and retry.")
    for q in quotes:
        a = q["asset"]
        strikes = select_strikes(chains[a], q["forward"], widths[a])
        if strikes[q["role"]] != q["strike"]:
            raise ValueError(f"{a} forward moved during strike selection. Retry.")
    return quotes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("expiry", type=date.fromisoformat, help="YYYY-MM-DD")
    parser.add_argument("--eth-width", type=float, default=0.10)
    parser.add_argument("--btc-width", type=float, default=0.05)
    args = parser.parse_args()
    print(json.dumps(snapshot(args.expiry, args.eth_width, args.btc_width), indent=2))
