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


def _sizes(rows, cap):
    """Each entry follows the last eligible trade's settlement, even across gaps."""
    size = 1
    for row in rows:
        yield size
        size = min(cap, size * 2) if row["pnl"] < 0 else 1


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


def run(macd: dict[date, float]):
    """Write USD summaries and a trade ledger. One unit is $10k on each side.

    The matched fixed size is known only after the sample. It equalizes total
    notional traded with the doubling rule and is a descriptive benchmark.
    """
    data = list(research.observations())
    signals = _signals(data, macd)
    results, ledger = [], []
    for long, short in (("ETH", "BTC"), ("BTC", "ETH")):
        for variant in ("Bare", f"{short} protected", "Both wings"):
            rows = research.evaluate(data, variant, long_asset=long)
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
    return results
