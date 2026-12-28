"""The published ETH/BTC Trend model book, its live journal and today's signal.

Rules (daily.py, fixed on 28 Dec 2026): daily MACD line, EMA(12) - EMA(26), on spot
ETHBTC, long above zero and short below zero, traded at the next 00:00 UTC open, 10 bp per fill
plus funding. Two accounts of 1 BTC:

  fixed      0.25 BTC per trade, always
  recovery   0.50 BTC after a loss, until the account closes a day at its previous high

"history" is one continuous backtest from 1 Jan 2019. "live" starts fresh on 29 Dec 2026,
the first day nobody had seen when the rule was chosen, so it is what a new follower gets.

The journal is append-only. nav.csv keeps what was recorded on the day. When later data
(usually official funding) change a recorded day, revisions.csv says by how much.
"""
import csv
import json
from datetime import UTC, date, datetime
from pathlib import Path

import cta
import daily
import live_data
from cta_data import DAY

LIVE = Path("live")
LIVE_START = date(2026, 12, 29)
SPANS = 12, 26
NAV = ("date", "fixed_btc", "recovery_btc", "fixed_day_pct", "recovery_day_pct", "direction", "recovery_size_x", "eth_btc", "funding", "recorded_at")
SIGNALS = ("run_at", "day", "eth_btc", "macd_line", "signal", "level_tonight", "level_7d", "action")
REVISIONS = ("date", "account", "recorded_btc", "recomputed_btc", "noted_at")
SIDE = {1: "LONG", -1: "SHORT", 0: "FLAT"}
FAR = 15  # percent. A flip that needs a bigger one-day move is not worth an alert.


def market(rows, spot):
    """(days with perpetual prices, the same plus newer closed days at spot prices)."""
    grouped = {}
    for r in rows:
        grouped.setdefault(date.fromisoformat(r["time"][:10]), []).append(r)
    live = []
    for d, bars in grouped.items():
        if [r["time"][11:13] for r in bars] != ["00", "04", "08", "12", "16", "20"]:
            raise ValueError(f"Incomplete day {d}")
        charges = [float(r["funding_open"]) for r in bars]
        live.append(daily.Day(d, float(bars[-1]["spot_close"]), float(bars[0]["perp_open"]), float(bars[-1]["perp_close"]), charges[0], sum(charges[1:]), 0.))
    book = daily.load(live)
    signal, d = list(book), book[-1].day + DAY
    while (last := datetime(d.year, d.month, d.day, 20, tzinfo=UTC)) in spot:
        close = spot[last][1]
        signal.append(daily.Day(d, close, spot[last.replace(hour=0)][0], close, 0., 0., 0.))
        d += DAY
    return book, signal


def emas(bars, spans=SPANS):
    """Final (fast, slow) averages of the same recursion as cta.macd_line."""
    state = bars[0].spot_close, bars[0].spot_close
    for b in bars:
        state = step(state, b.spot_close, spans)
    return state


def step(state, price, spans=SPANS):
    return tuple(x + 2 / (n + 1) * (price - x) for x, n in zip(state, spans))


def macd(state):
    return state[0] - state[1]


def held(state, price, bars):
    for _ in range(bars):
        state = step(state, price)
    return macd(state)


def flip_level(state, bars):
    """Price that puts the MACD line at zero if every close from now is there."""
    at0, at1 = held(state, 0., bars), held(state, 1., bars)
    return -at0 / (at1 - at0)


def days_to_flip(state, price, limit=60):
    side = cta.target("two_sided", macd(state))
    for n in range(1, limit + 1):
        state = step(state, price)
        if cta.target("two_sided", macd(state)) != side:
            return n
    return None


def since(equity, start):
    """Return since the close before start."""
    before = [v for d, v in equity.items() if d < start]
    return 100 * (list(equity.values())[-1] / (before[-1] if before else 1.) - 1)


def periods(equity, through):
    year_ago = through.replace(year=through.year - 1, day=min(through.day, 28) if through.month == 2 else through.day)
    return dict(mtd=since(equity, through.replace(day=1)), qtd=since(equity, through.replace(month=3 * ((through.month - 1) // 3) + 1, day=1)),
                ytd=since(equity, through.replace(month=1, day=1)), last_12m=since(equity, year_ago + DAY), all=since(equity, daily.START))


def account(trades, path):
    """Where a 1 BTC account stands after its last marked day."""
    last, t = path[-1], trades[-1]
    m = daily.metrics(trades, path)
    out = dict(equity_btc=last["equity"], return_pct=m["return_pct"], max_dd_pct=m["max_dd_pct"], high=m["high"], drawdown_now_pct=m["drawdown_now_pct"], days=len(path),
               size_x=t["size_x"], notional_btc=t["notional"], eth=abs(t["qty"]), direction=t["side"], opened=t["opened"].isoformat(), entry=t["price"],
               mark=t["exit"], open_pnl_btc=t["pnl"], restore=None)
    if last["goal"] is not None:
        # The daily close that puts the account back at its high. The next open is then traded at normal size.
        out["restore"] = t["price"] + (last["goal"] - last["balance"] - t["carry"] + t["fees"]) / t["qty"]
    return out


def words(d):
    return f"{d.day} {d:%b %Y}"


def upcoming(bars, line):
    """The recovery account right after the next open, taking that open at the last close.

    The published accounts end a day earlier. Spot prices fill the gap, so this is an estimate.
    """
    last = bars[-1]
    ahead = daily.Day(last.day + DAY, last.spot_close, last.spot_close, last.spot_close, 0., 0., 0.)
    if ahead.day < LIVE_START:
        return None
    trades, path = daily.simulate([*bars, ahead], line, LIVE_START, cap=daily.CAP)
    t = trades[-1]
    return dict(account(trades, path), cut=t["opened"] == ahead.day and t["why_in"] == "high")


def plan(signal, r):
    """What the rules say to do, in words. r is the recovery account after the next open."""
    side, other = signal["name"], SIDE[-signal["side"]]
    day = date.fromisoformat(signal["day"])
    if signal["turned"]:
        text = (f"TRADE: the signal turned {side} at the {words(day)} close. Close the {other} and open {side} ETH/BTC, 0.25 BTC per 1 BTC of capital, "
                f"at the {words(day + DAY)} 00:00 UTC open. If you are late, trade now.")
    elif day + DAY < LIVE_START:
        text = f"{side} ETH/BTC, 0.25 BTC per 1 BTC of capital. The live accounts open it on {words(LIVE_START)} at 00:00 UTC."
    else:
        text = f"Hold {side} ETH/BTC, 0.25 BTC per 1 BTC of capital."
    move = 100 * (signal["level_tonight"] / signal["eth_btc"] - 1)
    if abs(move) <= FAR:
        text += (f" The next close turns it {other} if ETH/BTC ends the day {'below' if side == 'LONG' else 'above'} {signal['level_tonight']:.5f} "
                 f"({'+' if move > 0 else '−'}{abs(move):.1f}%).")
    else:
        text += " The next daily close cannot realistically turn it."
    if r and signal["turned"] and day + DAY > LIVE_START:
        text += f" Recovery account: open {daily.BASE * r['size_x']:.2f} BTC."
    elif r and r["cut"]:
        text += " Recovery account: this close restored its high, so go back to 0.25 BTC now."
    if r and r["size_x"] > 1:
        text += (f" {'Keep that size' if signal['turned'] else 'Recovery account: 0.50 BTC'} until a daily close {'above' if r['direction'] > 0 else 'below'} "
                 f"about {r['restore']:.5f} restores its high.")
    return text


def build(rows, spot, now=None):
    now = now or datetime.now(UTC)
    book, bars = market(rows, spot)
    line = cta.macd_line(bars)
    last, state = bars[-1], emas(bars)
    if abs(macd(state) - line[last.day]) > 1e-15:
        raise ArithmeticError("Signal recursion disagrees with the study's MACD line")
    side = cta.target("two_sided", macd(state))
    start = last.day
    for b in reversed(bars):
        if cta.target("two_sided", line[b.day]) != side:
            break
        start = b.day
    price, through = last.spot_close, book[-1].day
    signal = dict(side=side, name=SIDE[side], value=macd(state), day=last.day.isoformat(), eth_btc=price, since=(start + DAY).isoformat(), turned=start == last.day,
                  rising=macd(state) > line[last.day - DAY], level_tonight=flip_level(state, 1), level_7d=flip_level(state, 7),
                  moves=[dict(move_pct=m, price=price * (1 + m / 100), days=days_to_flip(state, price * (1 + m / 100)))
                         for m in ((-3, -5, -10, -15) if side > 0 else (3, 5, 10, 15))])
    history = {rule: daily.simulate(book, line, **options) for rule, options in daily.RULES}
    live = {rule: daily.simulate(book, line, LIVE_START, **options) for rule, options in daily.RULES} if through >= LIVE_START else None
    equity = {rule: {p["day"]: p["equity"] for p in path} for rule, (_, path) in history.items()}
    out = dict(rule="daily MACD line, EMA(12) - EMA(26), above or below zero", through=through.isoformat(), generated_at=now.isoformat(timespec="seconds"), signal=signal,
               live_start=LIVE_START.isoformat(), live={rule: account(*run) for rule, run in live.items()} if live else None,
               performance={rule: periods(e, through) for rule, e in equity.items()},
               stats={rule: daily.metrics(*run) for rule, run in history.items()},
               estimated_funding_from=next((r["time"][:10] for r in rows if r["funding_src"] == "est"), None))
    out["recovery_next"] = upcoming(bars, line)
    out["action"] = plan(signal, out["recovery_next"])
    return out, history, live, book


# ---------------------------------------------------------------- journal
def read(name):
    p = LIVE / name
    if not p.exists():
        return []
    with p.open() as stream:
        return list(csv.DictReader(stream))


def save(name, fields, rows):
    LIVE.mkdir(exist_ok=True)
    with (LIVE / name).open("w", newline="") as stream:
        w = csv.DictWriter(stream, fields, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def journal(out, live, marks, funding):
    """Append new days and this run's signal. Never rewrite a recorded line."""
    stamp = out["generated_at"]
    nav, revisions = read("nav.csv"), read("revisions.csv")
    paths = {rule: {p["day"].isoformat(): p for p in path} for rule, (_, path) in live.items()} if live else {}
    known = {(r["date"], rule): float(r[f"{rule}_btc"]) for r in nav for rule, _ in daily.RULES}
    known.update({(r["date"], r["account"]): float(r["recomputed_btc"]) for r in revisions})
    fresh = 0
    for (d, rule), value in known.items():
        now_value = paths[rule][d]["equity"]
        if abs(now_value - value) > 1e-6:
            revisions.append(dict(date=d, account=rule, recorded_btc=f"{value:.8f}", recomputed_btc=f"{now_value:.8f}", noted_at=stamp))
            fresh += 1
    before = {rule: 1. for rule in paths}
    for d in paths.get("fixed", ()):
        now_at = {rule: paths[rule][d] for rule in paths}
        if (d, "fixed") not in known:
            nav.append(dict(date=d, **{f"{rule}_btc": f"{p['equity']:.8f}" for rule, p in now_at.items()},
                            **{f"{rule}_day_pct": f"{100 * (p['equity'] / before[rule] - 1):.4f}" for rule, p in now_at.items()},
                            direction=SIDE[now_at["fixed"]["side"]], recovery_size_x=now_at["recovery"]["size_x"], eth_btc=marks[d],
                            funding=funding.get(d, "official"), recorded_at=stamp))
        before = {rule: p["equity"] for rule, p in now_at.items()}
    save("nav.csv", NAV, nav)
    save("revisions.csv", REVISIONS, revisions)
    signals, s = read("signals.csv"), out["signal"]
    if not signals or signals[-1]["day"] != s["day"]:
        signals.append(dict(run_at=stamp, day=s["day"], eth_btc=s["eth_btc"], macd_line=f"{s['value']:.9f}", signal=s["name"],
                            level_tonight=f"{s['level_tonight']:.6f}", level_7d=f"{s['level_7d']:.6f}", action=out["action"]))
    save("signals.csv", SIGNALS, signals)
    out["revisions_this_run"] = fresh


WHY = {"open": "open", "signal": "signal turned", "high": "previous high restored"}


def ledger(name, trades):
    return [dict(account=name, opened=t["opened"].isoformat(), side=SIDE[t["side"]], why_in="signal" if t["why_in"] == "signal" else "back to normal size",
                 size_x=t["size_x"], notional_btc=t["notional"], eth=f"{abs(t['qty']):.4f}", entry=t["price"], closed=t["closed"].isoformat() if t["closed"] else "",
                 exit=t["exit"] if t["closed"] else "", why_out=WHY[t["why_out"]], price_pnl_btc=f"{t['gross']:.8f}", funding_btc=f"{t['carry']:.8f}",
                 fees_btc=f"{t['fees']:.8f}", net_btc=f"{t['pnl']:.8f}") for t in trades]


def main(now=None):
    rows, spot, notes = live_data.update(now)
    out, history, live, book = build(rows, spot, now)
    funding = {}
    for r in rows:
        if r["funding_src"] == "est":
            funding[r["time"][:10]] = "est"
    journal(out, live, {d.day.isoformat(): d.close for d in book[-400:]}, funding)
    out["notes"] = notes
    (LIVE / "state.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    trades = [r for rule, (t, _) in history.items() for r in ledger(rule, t)] + [r for rule, (t, _) in (live or {}).items() for r in ledger(f"live {rule}", t)]
    save("trades.csv", list(trades[0]), trades)
    prices = {d.day: d.close for d in book}
    save("equity.csv", ("date", "fixed_btc", "recovery_btc", "eth_btc", "side"),
         [dict(date=a["day"].isoformat(), fixed_btc=f"{a['equity']:.6f}", recovery_btc=f"{b['equity']:.6f}", eth_btc=prices[a["day"]], side=a["side"])
          for a, b in zip(history["fixed"][1], history["recovery"][1])])
    return out


if __name__ == "__main__":
    b = main()
    print(json.dumps(b, indent=1, ensure_ascii=False))
