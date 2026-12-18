"""Use Thursday's daily ETH/BTC MACD to select Friday option entries."""
from datetime import date, timedelta
from math import isfinite
from statistics import mean

import research
from strategy import BASE


def _signals(data, macd):
    """Require the exact previous UTC day even for weeks without a fill."""
    signals = {}
    for friday, _ in data:
        day = friday - timedelta(days=1)
        value = macd.get(day)
        if value is None or not isfinite(value):
            raise ValueError(f"Missing or invalid Thursday MACD for {day}")
        signals[friday] = (day, value)
    return signals


def _sizes(rows, cap, independent=False):
    """Each entry follows the last eligible trade's settlement, even across gaps."""
    sizes = {}
    for row in rows:
        key = row["long_asset"] if independent else "shared"
        size = sizes.get(key, 1)
        yield size
        sizes[key] = min(cap, size * 2) if row["pnl"] < 0 else 1


def _summarize(label, rows, sizes, signals):
    trades = []
    for row, size in zip(rows, sizes, strict=True):
        day, value = signals[row["entry"]]
        scaled = {k: row[k] * size for k in (
            "premium", "slippage", "trade_fees", "delivery_fees", "intrinsic", "pnl"
        )}
        trades.append(dict(**label, signal_date=day, macd=value, entry=row["entry"],
                           expiry=row["expiry"], multiplier=size, notional_per_side=BASE * size,
                           unit_pnl=row["pnl"], **scaled))
    result = dict(**label, n=len(trades), total_units=sum(sizes))
    if trades:
        stats = research.summary(label["variant"], trades)
        result.update(mean_multiplier=mean(sizes), peak_multiplier=max(sizes),
                      pnl_per_unit=stats["total_pnl"] / sum(sizes),
                      total_costs=sum(t["slippage"] + t["trade_fees"] + t["delivery_fees"]
                                      for t in trades))
        for key in ("total_pnl", "avg_pnl", "win_pct", "worst", "max_dd"):
            result[key] = stats[key]
    return result, trades


def _switch(winged, signals):
    """Choose one direction before each Friday entry, or neither at zero."""
    results, ledger = [], []
    for mapping, positive, negative in (("primary", "ETH", "BTC"), ("inverse", "BTC", "ETH")):
        rows = []
        for friday, (_, value) in sorted(signals.items()):
            if value == 0:
                continue
            long = positive if value > 0 else negative
            row = winged[long][friday]
            if not row["zero_sale"]:
                rows.append(dict(row, long_asset=long))
        for cap in (1, 2, 4):
            for counter in (("fixed",) if cap == 1 else ("shared", "independent")):
                sizes = list(_sizes(rows, cap, independent=counter == "independent"))
                label = dict(mapping=mapping, variant="Both wings", cap=cap, counter=counter)
                stats, trades = _summarize(label, rows, sizes, signals)
                for row, trade in zip(rows, trades, strict=True):
                    trade["long_asset"] = row["long_asset"]
                    trade["short_asset"] = "BTC" if row["long_asset"] == "ETH" else "ETH"
                for asset in ("ETH", "BTC"):
                    side = [t for t in trades if t["long_asset"] == asset]
                    stats[f"long_{asset}_n"] = len(side)
                    stats[f"long_{asset}_pnl"] = sum(t["pnl"] for t in side)
                    stats[f"long_{asset}_max_dd"] = research.summary(asset, side).get("max_dd", 0)
                results.append(stats)
                ledger.extend(trades)
    return results, ledger


def run(macd: dict[date, float]):
    """Write USD summaries and a trade ledger. One unit is $10k on each side.

    The matched fixed size is known only after the sample. It equalizes total
    notional traded with the doubling rule and is a descriptive benchmark.
    """
    data = list(research.observations())
    signals = _signals(data, macd)
    results, ledger = [], []
    winged = {}
    for long, short in (("ETH", "BTC"), ("BTC", "ETH")):
        for variant in ("Bare", f"{short} protected", "Both wings"):
            rows = research.evaluate(data, variant, long_asset=long)
            if variant == "Both wings":
                winged[long] = {r["entry"]: r for r in rows}
            filled = [r for r in rows if not r["zero_sale"]]
            groups = {
                "all": filled,
                "MACD < 0": [r for r in filled if signals[r["entry"]][1] < 0],
                "MACD >= 0": [r for r in filled if signals[r["entry"]][1] >= 0],
            }
            for regime, sample in groups.items():
                schedules = {"fixed": [1] * len(sample)}
                if variant == "Both wings":
                    for cap in (2, 4):
                        capped = list(_sizes(sample, cap))
                        schedules[f"cap{cap}"] = capped
                        schedules[f"matched{cap}"] = [mean(capped)] * len(sample) if capped else []
                for sizing, sizes in schedules.items():
                    label = dict(long_asset=long, short_asset=short, variant=variant,
                                 regime=regime, sizing=sizing)
                    stats, trades = _summarize(label, sample, sizes, signals)
                    results.append(stats)
                    ledger.extend(trades)
    research.OUT.mkdir(exist_ok=True)
    research.write("cta_options.csv", results)
    research.write("cta_options_weekly.csv", ledger, digits=12)
    switches, trades = _switch(winged, signals)
    research.write("cta_switch.csv", switches)
    research.write("cta_switch_weekly.csv", trades, digits=12)
    return results
