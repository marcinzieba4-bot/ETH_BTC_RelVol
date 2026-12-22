"""Reconstruct a forward and mark volatility at each observed strike."""
import argparse
import csv
from collections import defaultdict
from datetime import datetime, UTC
from math import erfc, log, sqrt
from pathlib import Path
from statistics import median

HOURS = 7 * 24 - 1
TERM = HOURS / (365 * 24)
CACHE = Path("data/weekly.csv")


def normal(x):
    return 0.5 * erfc(-x / sqrt(2))


def premium(forward, strike, vol, term, kind):
    """Black option value divided by forward, in units of underlying."""
    sign = 1 if kind == "C" else -1
    w = vol * sqrt(term)
    d1 = log(forward / strike) / w + w / 2
    return sign * (normal(sign*d1) - strike / forward * normal(sign*(d1-w)))


def invert(fn, lo, hi, target):
    """Bisection for increasing functions. Reject out-of-range observations."""
    if not fn(lo) < target < fn(hi):
        return None
    for _ in range(32):
        mid = (lo + hi) / 2
        if fn(mid) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def reconstruct(rows, *, years=TERM, band=.03):
    asof = int(datetime.fromisoformat(rows[0]["date"] + "T09:00:00").replace(
        tzinfo=UTC).timestamp() * 1000)
    latest = max(rows, key=lambda x: int(x["timestamp"]))
    basis = []
    vols = defaultdict(list)
    for row in rows:
        k, s, iv = (float(row[f]) for f in ("strike", "index", "iv"))
        kind = row["kind"]
        age = (asof - int(row["timestamp"])) / 1000
        if not (0 < age <= 3600 and s > 0 and k > 0 and iv > 0):
            raise ValueError(f"Bad observation: {row}")
        term = years + age / (86400 * 365)
        # Recover the forward associated with the *trade* IV first, then
        # invert the exchange mark at that forward for a mark IV.
        sign = 1 if kind == "C" else -1
        f = invert(lambda x: sign * premium(x, k, iv, term, kind),
                   s * (1-band), s * (1+band), sign * float(row["price"]))
        if f is None:
            continue
        v = invert(lambda x: premium(f, k, x, term, kind), .01, 5, float(row["mark"]))
        if v is None:
            continue
        if abs(k / s - 1) <= .10:
            basis.append(f / s)
        vols[k].append((v, kind, age))
    if not basis:
        raise ValueError("No usable near-money forward observations")
    index = float(latest["index"])
    forward = index * median(basis)
    for k, obs in sorted(vols.items()):
        yield dict(entry=latest["date"], asset=latest["asset"], index=index,
                   index_age_s=round((asof - int(latest["timestamp"])) / 1000, 3),
                   forward=round(forward, 5), settle=latest["settle"], strike=k,
                   iv=round(median(v for v, _, _ in obs), 8),
                   prints=len(obs), sides="".join(sorted({cp for _, cp, _ in obs})),
                   last_age_s=round(min(age for _, _, age in obs), 3))


def build(source, destination=CACHE):
    groups = defaultdict(list)
    with source.open() as inp:
        for row in csv.DictReader(inp):
            groups[row["date"], row["asset"]].append(row)
    data = [item for key in sorted(groups) for item in reconstruct(groups[key])]
    with destination.open("w", newline="") as out:
        writer = csv.DictWriter(out, list(data[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)
    print(f"{len(data)} strikes for {len(groups)} asset-weeks")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=Path("prints.csv"))
    p.add_argument("--out", type=Path, default=CACHE)
    args = p.parse_args()
    build(args.source, args.out)
