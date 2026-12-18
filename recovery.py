"""ETHBTC recovery orders targeting the prior net loss or a locked equity high."""
from datetime import UTC, datetime
from math import ceil, floor, isclose
from statistics import median

import cta
import h4
import recovery_data
from cta_data import DAY, PERP_START
from h4 import STEP
from research import OUT, write
from sizing import SIGNAL_CASES, next_multiplier

# First complete four-hour bar after six-decimal ETHBTC prints appeared.
FINE_GRID = datetime(2025, 5, 9, 12, tzinfo=UTC)


def recovery_price(qty, entry, carry, loss, fee, scale):
    """Solve signed price P&L + accrued funding - both fees = prior net loss.

    Round away from entry in the profitable direction. A nonpositive short
    buy-back price is unreachable. The fee is a fraction of actual turnover.
    """
    if not qty or loss <= 0 or entry <= 0 or not 0 <= fee < 1 or scale <= 0:
        raise ValueError("Invalid recovery target inputs")
    charge = fee * abs(qty)
    raw = (loss - carry + (qty + charge) * entry) / (qty - charge)
    ticks = ceil(raw * scale) if qty > 0 else floor(raw * scale)
    return ticks / scale


def simulate(bars, ranges, signal, cap, move, cost_bp, mode, fill="touch", *, scale_extra=None,
             exit_rule="loss"):
    """Run on contiguous perpetual H4 bars, using closed H4 or daily signals.

    hold keeps the original sign-change exit. wait closes and waits for a new
    sign. resume closes and immediately re-enters at base, paying both fills.
    Optional scale_extra(entry_time, drawdown) scales only the incremental
    exposure. With exit_rule="high", lock the prior closing high on the first
    loss. Partial wins hold the size rung until that high is restored net of fees.
    """
    if mode not in ("hold", "wait", "resume") or fill not in ("touch", "through", "open", "no_reserve"):
        raise ValueError("Unknown exit or fill rule")
    if exit_rule not in ("loss", "high") or (exit_rule == "high" and
            (mode != "resume" or move is not None or fill == "no_reserve")):
        raise ValueError("High recovery requires doubling and a funded base re-entry")
    if not 0 <= cost_bp < 10000 or cap < 1:
        raise ValueError("Invalid costs or cap")
    line, prior = signal
    fee = cost_bp / 10000
    # Profit must still cover the loss after an immediate new entry fee.
    # This raises the limit. The new trade itself books that fee just once.
    reserve = cta.BASE * fee if mode == "resume" and fill != "no_reserve" else 0.
    balance, multiple, last_loss = 1., 1., 0.
    peak, goal = 1., None
    peak_at, goal_at = bars[0].day, None
    position, blocked = None, 0
    trades, path = [], []

    def enter(price, stamp, reason):
        actual = multiple
        details = {}
        if scale_extra is not None:
            drawdown = max(0., 1 - balance / peak)
            factor = scale_extra(stamp, drawdown) if multiple > 1 else 1.
            if not 0 <= factor <= 1:
                raise ValueError("Incremental exposure factor must be in [0, 1]")
            actual = 1 + (multiple-1) * factor
            details = dict(raw_multiplier=multiple, entry_drawdown=drawdown, extra_factor=factor)
        if exit_rule == "high":
            details.update(recovery_high=goal, high_at=goal_at, raw_multiplier=multiple,
                           entry_balance=balance)
        size = cta.BASE * actual
        if trades and trades[-1]["exit_day"] == stamp and (
                reason == "base_reset" or trades[-1]["exit_at"] == "open"):
            trades[-1]["next_entry_fee"] = fee * size
        return dict(entry_day=stamp, entry_reason=reason, direction=direction,
                    signal_bar=signal_time, signal_line=value, price=price,
                    qty=direction*size/price, multiplier=actual, notional=size,
                    prior_loss=last_loss, carry=0., limit_price=None, **details)

    def close(price, stamp, reason, at):
        nonlocal position, balance, multiple, last_loss, goal, goal_at
        q = position["qty"]
        gross = q * (price - position["price"])
        costs = fee * abs(q) * (position["price"] + price)
        pnl = gross + position["carry"] - costs
        if reason == "target" and pnl < required_profit() - 1e-12:
            raise ArithmeticError("Target did not cover recovery and re-entry costs")
        balance += pnl
        trades.append(dict(**position, exit_day=stamp, exit_at=at, exit_reason=reason,
                           exit_price=price, days=(stamp-position["entry_day"])/DAY,
                           gross=gross, fees=costs, pnl=pnl, balance=balance, next_entry_fee=0.))
        if exit_rule == "loss":
            multiple = next_multiplier(multiple, pnl, cta.BASE, cap, move)
        elif reason != "cutoff":
            # Use only the historical high before the first loss. Keep it
            # fixed even when a reversal realizes only part of the deficit.
            if goal is None and pnl < 0:
                goal, goal_at = peak, peak_at
            fee_due = reserve if direction else 0.
            if goal is not None and balance - fee_due >= goal - 1e-12:
                goal, goal_at, multiple = None, None, 1.
            elif reason == "target":
                raise ArithmeticError("Recovery order fell short of the net high")
            elif pnl < 0:
                multiple = min(cap, 2 * multiple)
            # A positive or flat reversal below the goal keeps the raw rung.
        last_loss = max(0., -pnl)
        position = None

    def required_profit():
        if exit_rule == "high":
            return goal - balance + reserve if goal is not None else 0.
        return last_loss + reserve if last_loss else 0.

    for b in bars:
        now, op = b.day, b.perp_open
        signal_time = prior[now]
        if signal_time + STEP > now:
            raise ValueError("Signal is not yet available")
        value = line[signal_time]
        direction = cta.target("two_sided", value)
        if direction != blocked:
            blocked = 0
        if position:
            # Funding at the boundary belongs to the old position. A signal
            # exit cancels its pending target before the new bar's range is read.
            position["carry"] -= position["qty"] * b.funding_open
            if position["direction"] != direction:
                position["limit_price"] = None
                close(op, now, "signal", "open")
        if not position and direction and not blocked:
            position = enter(op, now, "signal")

        required = required_profit() if position and mode != "hold" else 0.
        if required > 0:
            scale = 1_000_000 if now >= FINE_GRID else 100_000
            price = recovery_price(position["qty"], position["price"], position["carry"],
                                   required, fee, scale)
            position["limit_price"] = price
            high, low = ranges[now]
            # 'through' requires one further tick before attributing a fill.
            trigger = (round(price*scale) + direction*(fill == "through")) / scale
            gap = direction * (op-trigger) >= 0
            extreme = high if direction > 0 else low
            if gap or (fill != "open" and direction * (extreme-trigger) >= 0):
                # The exact hit time is unknown. Use the end of the bucket
                # for elapsed time, and the precomputed limit for the price.
                stamp, execution = (now, op) if gap else (now+STEP, price)
                close(execution, stamp, "target", "open" if gap else "intrabar")
                if mode == "wait":
                    blocked = direction
                else:
                    position = enter(execution, stamp, "base_reset")

        marked = balance
        if position:
            if b is bars[-1]:
                close(b.perp_close, now+STEP, "cutoff", "close")
                marked = balance
            else:
                marked += (position["qty"] * (b.perp_close - position["price"])
                           + position["carry"] - fee * position["notional"])
        if marked >= peak:
            peak, peak_at = marked, now+STEP
        path.append(dict(day=now, equity=marked, notional=position["notional"] if position else 0.))
    if not isclose(balance, 1 + sum(t["pnl"] for t in trades), abs_tol=1e-11):
        raise ArithmeticError("Cash reconciliation failed")
    return trades, path


def analyze(trades, path):
    stats = cta.stats(trades, path)
    risk, _ = h4.account_recovery(path)
    end = path[-1]["day"] + STEP
    recovery, events = h4.loss_recovery(trades, end, after_reentry=True)
    before, _ = h4.loss_recovery(trades, end)
    waits = [r["days_to_restore"] for r in events if r["available_days"] >= 90]
    targets = [t for t in trades if t["exit_reason"] == "target"]
    # One signal trade per regime, plus a possible base re-entry in resume.
    post_loss = [t for t in trades if t["prior_loss"] > 0]
    resets = [t for t in trades if t["entry_reason"] == "base_reset"]
    fields = ("trades", "return_pct", "max_dd_pct", "gross", "carry", "fees", "net_btc",
              "longest_losing_run", "peak_entry_leverage", "min_equity", "minus_best")
    metrics = {k: stats[k] for k in fields}
    metrics.update(before_reentry_30d_pct=before["restored_30d_pct"],
                   target_hits=len(targets), post_loss_entries=len(post_loss),
                   base_reentries=len(resets), base_reentry_net=sum(t["pnl"] for t in resets),
                   median_hit_days=median(t["days"] for t in targets) if targets else None,
                   median_realized_days_90d=h4.horizon_median(waits, 90),
                   **risk, **recovery)
    return metrics, events


def run():
    OUT.mkdir(exist_ok=True)
    bars = h4.load()
    signals = h4.signals(bars, cta.load_bars())
    sample = [b for b in bars if b.day.date() >= PERP_START]
    ranges = recovery_data.load()
    results, events = [], []
    for frame in ("H4", "D1"):
        signal = signals[frame]
        for cost in (3, 10):
            ledger = []
            for name, cap, move in SIGNAL_CASES:
                for mode in ("hold", "wait", "resume"):
                    fills = ["touch"] if mode == "hold" else ["touch", "through", "open"]
                    if mode == "resume":
                        fills.append("no_reserve")
                    for fill in fills:
                        label = dict(timeframe=frame, cost_bp=cost, model=name, mode=mode, fill=fill)
                        trades, path = simulate(sample, ranges, signal, cap, move, cost, mode, fill)
                        summary, losses = analyze(trades, path)
                        results.append(dict(**label, **summary))
                        if fill == "touch":
                            ledger.extend(dict(**label, **t) for t in trades)
                            events.extend(dict(**label, **e) for e in losses)
            write(f"recovery_trades_{frame.lower()}_{cost}bp.csv", ledger, digits=12)
    write("recovery_summary.csv", results, digits=12)
    write("recovery_losses.csv", events, digits=12)


if __name__ == "__main__":
    run()
