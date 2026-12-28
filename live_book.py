"""The published ETH/BTC Trend model accounts, their live journal and the current signal.

Rules (h4_filter.py, fixed on 28 Dec 2026): four-hour candles of spot ETHBTC, signal line
of MACD 12/26/9 and EMA300. Long when the line is above zero and the close above the EMA,
short when both are below, otherwise flat. Traded at the next open, 3 bp per fill plus
funding. Two accounts of 1 BTC:

  martingale   0.25 BTC, doubled after each losing trade up to 1 BTC, back to 0.25 after a profit
  fixed        0.25 BTC per trade, always

"history" runs from 1 Jan 2023. "live" starts fresh on 29 Dec 2026, the first day nobody
had seen when the rule was chosen, so it is what a new follower gets.

Perpetual prices are published the next morning. Accounts in the journal use only those.
Until then "now" continues them with spot prices, to know the size of the next trade.

The journal is append-only. nav.csv keeps what was recorded on the day. When later data
(usually official funding) change a recorded day, revisions.csv says by how much.
"""
import csv
import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np

import h4_filter as f
import live_data

LIVE = Path("live")
LIVE_START, HISTORY = np.datetime64("2026-12-29", "s"), np.datetime64("2023-01-01", "s")
SETTING, RULES = (*f.FAST, f.EMA), {"martingale": f.CAP, "fixed": 1}
STEP, DAY = np.timedelta64(4, "h"), np.timedelta64(1, "D")
NAV = ("date", "martingale_btc", "fixed_btc", "martingale_day_pct", "fixed_day_pct", "position", "martingale_size_btc", "eth_btc", "funding", "recorded_at")
SIGNALS = ("run_at", "candle_close", "eth_btc", "signal_line", "ema300", "signal", "long_above", "short_below", "martingale_btc", "action")
REVISIONS = ("date", "account", "recorded_btc", "recomputed_btc", "noted_at")
SIDE = {1: "LONG", -1: "SHORT", 0: "FLAT"}
FAR = 5  # percent. A bigger move within one candle is too rare to announce.


def words(t, clock=True):
    d = t.astype("datetime64[s]").item()
    return f"{d.day} {d:%b %Y}" + (f", {d:%H:%M} UTC" if clock else "")


def iso(t):
    return str(t) + "+00:00"


def market(rows, spot):
    """(candles with perpetual prices, the same plus newer closed candles at spot prices)."""
    book = f.load(rows)
    newer = sorted((np.datetime64(t.replace(tzinfo=None), "s"), *prices) for t, prices in spot.items() if t.replace(tzinfo=None) > book.time[-1].item())
    if not newer:
        return book, book
    time, op, close = (np.array(x) for x in zip(*newer))
    if (np.diff(np.append(book.time[-1], time)) != STEP).any():
        raise ValueError(f"Gap in spot candles after {book.time[-1]}")
    none = np.zeros(len(time))
    return book, f.Market(*(np.append(a, b) for a, b in zip(book, (time, close, close, none, none, op))))


# ---------------------------------------------------------------- signal
def averages(closes):
    """Last value of the fast, slow and signal averages and of the EMA300."""
    fast, slow = f.ema(closes, f.FAST[0]), f.ema(closes, f.FAST[1])
    return fast[-1], slow[-1], f.signal_line(closes, *f.FAST)[-1], f.ema(closes, f.EMA)[-1]


def step(state, price):
    fast, slow, line, trend = state
    fast, slow, trend = (x + 2 / (n + 1) * (price - x) for x, n in ((fast, f.FAST[0]), (slow, f.FAST[1]), (trend, f.EMA)))
    return fast, slow, line + 2 / (f.FAST[2] + 1) * (fast - slow - line), trend


def held(state, price, candles):
    for _ in range(candles):
        state = step(state, price)
    return state


def side_of(state, price):
    line, above = np.sign(state[2]), np.sign(price - state[3])
    return int(line) if line == above else 0


def levels(state, candles):
    """(long above, short below) if every close from now is at one price. In between is flat.

    A price held above an average keeps the average below it, so the EMA300 test is today's value.
    """
    at0, at1 = held(state, 0., candles)[2], held(state, 1., candles)[2]
    zero = -at0 / (at1 - at0)
    return max(zero, state[3]), min(zero, state[3])


# ---------------------------------------------------------------- accounts
def after(pnl, cap):
    """Size of the next trade, in BTC, given all closed trades."""
    return f.BASE * float(f.multiples(np.append(pnl, 0.), cap)[-1])


def account(m, result, cap):
    """Where a 1 BTC account stands at the last candle's close."""
    t, last = result.trades, float(result.equity[-1])
    high = max(1., float(result.equity.max()))
    out = dict(equity_btc=last, return_pct=100 * (last - 1), drawdown_now_pct=100 * (last / high - 1), side=0, size_btc=0., opened=None, entry=None, mark=float(m.close[-1]),
               open_pnl_btc=0., next_btc=f.BASE, closed=0, losses=0, close_call=False)
    if not t:
        return out
    done = t["pnl"][~t["open"]]
    out.update(next_btc=after(done, cap), closed=len(done), losses=int(np.argmax(np.append(done[::-1] >= 0, True))))
    if len(done):
        k = len(done) - 1
        out["close_call"] = bool(abs(t["pnl"][k] / t["size"][k]) < .001)
    if t["open"][-1]:
        out.update(side=int(t["side"][-1]), size_btc=float(t["size"][-1]), opened=iso(t["opened"][-1]), entry=float(t["entry"][-1]), open_pnl_btc=float(t["pnl"][-1]))
    return out


def ahead(full):
    """One more candle that opens at the last close, to see what the next open brings."""
    price = full.close[-1]
    return f.Market(*(np.append(a, b) for a, b in zip(full, (full.time[-1] + STEP, price, price, 0., 0., price))))


def day_ends(m, values, start):
    """{day: account} at each UTC midnight."""
    time = m.time[np.searchsorted(m.time, start):]
    keep = time.astype("datetime64[h]").astype(int) % 24 == 20
    return {str(t)[:10]: float(v) for t, v in zip(time[keep], values[keep])}


def since(equity, start):
    """BTC gained since the close before start, per 100 BTC the account began with."""
    before = [v for d, v in equity.items() if d < start]
    return 100 * (list(equity.values())[-1] - (before[-1] if before else 1.))


def periods(equity):
    d = date.fromisoformat(list(equity)[-1])
    year_ago = d.replace(year=d.year - 1, day=min(d.day, 28) if d.month == 2 else d.day) + timedelta(1)
    return dict(mtd=since(equity, f"{d:%Y-%m}-01"), qtd=since(equity, f"{d.year}-{3 * ((d.month - 1) // 3) + 1:02d}-01"), ytd=since(equity, f"{d.year}-01-01"),
                last_12m=since(equity, year_ago.isoformat()), all=since(equity, "2000"))


# ---------------------------------------------------------------- words
def sizes(now):
    a, b = (now[k]["size_btc"] or now[k]["next_btc"] for k in ("martingale", "fixed"))
    return f"{a:.2f} BTC per 1 BTC of starting capital" + ("" if a == b else f" with the martingale, {b:.2f} BTC at fixed size")


def outlook(signal):
    """What the next close would have to be to change the signal."""
    price, high, low = signal["eth_btc"], signal["long_above"], signal["short_below"]
    options = {1: (("flat", "below", high), ("short", "below", low)), -1: (("flat", "above", low), ("long", "above", high)), 0: (("long", "above", high), ("short", "below", low))}[signal["side"]]
    near = [f"{name} {way} {level:.5f} ({'+' if level > price else '−'}{abs(100 * (level / price - 1)):.1f}%)" for name, way, level in options if abs(level / price - 1) <= FAR / 100]
    clock = signal["next_close"][11:16]
    return f" At the next close, {clock} UTC: {', '.join(near)}." if near else f" The next close, {clock} UTC, is unlikely to change it."


def plan(signal, now):
    """What the rules say to do, in words."""
    side, before, closed = signal["name"], signal["before"], words(np.datetime64(signal["candle_close"][:19]))
    if now is None:
        text = (f"The signal is {side}. The live accounts start on {words(LIVE_START)}. "
                + ("They open nothing while the signal is flat, and the first trade is" if side == "FLAT" else f"They open {side} then, with") + " 0.25 BTC per 1 BTC of starting capital.")
    elif signal["turned"] or signal["starting"] and side != "FLAT":
        close = f"Close the {before}" if before != "FLAT" and not signal["starting"] else ""
        first = f"TRADE: the signal turned {side} at the {closed} close. " if signal["turned"] else f"TRADE: the live accounts start with the signal {side}. "
        if side == "FLAT":
            text = first + (f"{close} now and stay flat. " if close else "Stay flat. ") + f"The next trade is {sizes(now)}."
        else:
            text = first + (f"{close} and open" if close else "Open") + f" {side} ETH/BTC now, {sizes(now)}."
    elif side == "FLAT":
        text = f"Stay flat. The next trade is {sizes(now)}."
    else:
        text = f"Hold {side} ETH/BTC, {sizes(now)}."
    if now and now["martingale"]["close_call"] and (signal["turned"] or side == "FLAT"):
        text += " The last trade ended close to break-even, so go by your own fills: double if it lost, start again at 0.25 BTC if it won."
    return text + outlook(signal)


# ---------------------------------------------------------------- one run
def build(rows, spot, now=None, seen=None):
    """seen is the last logged signal from an earlier candle, so a missed run still reports its trade."""
    stamp = (now or datetime.now(UTC)).isoformat(timespec="seconds")
    book, full = market(rows, spot)
    side = f.decide(full, SETTING)
    state, price, closed = averages(full.signal), float(full.signal[-1]), full.time[-1] + STEP
    if side_of(state, price) != side[-1]:
        raise ArithmeticError("Signal recursion disagrees with the study's rule")
    before = seen or SIDE[int(side[-2])]
    turns = np.flatnonzero(np.diff(side))
    high, low = levels(state, 1)
    signal = dict(side=int(side[-1]), name=SIDE[int(side[-1])], before=before, turned=before != SIDE[int(side[-1])], starting=bool(closed == LIVE_START), candle_close=iso(closed),
                  next_close=iso(closed + STEP), eth_btc=price, since=iso(full.time[turns[-1] + 1] + STEP), signal_line=float(state[2]), ema300=float(state[3]), long_above=float(high), short_below=float(low),
                  rising=bool(state[2] > f.signal_line(full.signal[:-1], *f.FAST)[-1]),
                  if_held=[dict(hours=4 * n, long_above=float(a), short_below=float(b)) for n in (1, 3, 6, 18, 42) for a, b in [levels(state, n)]])
    history = {rule: f.run(book, side, HISTORY, cap=cap) for rule, cap in RULES.items()}
    ends = {rule: day_ends(book, r.equity, HISTORY) for rule, r in history.items()}
    live = {rule: f.run(book, side, LIVE_START, cap=cap) for rule, cap in RULES.items()} if book.time[-1] >= LIVE_START else None
    longer = ahead(full)
    current = {rule: account(longer, f.run(longer, side, LIVE_START, cap=cap), cap) for rule, cap in RULES.items()} if longer.time[-1] >= LIVE_START else None
    out = dict(rule="four-hour MACD 12/26/9 signal line and EMA300, flat when they disagree", through=str(book.time[-1])[:10], generated_at=stamp, signal=signal, live_start=str(LIVE_START)[:10],
               live={rule: account(book, r, RULES[rule]) for rule, r in live.items()} if live else None, now=current,
               performance={rule: periods(e) for rule, e in ends.items()}, stats={rule: f.metrics(book, r, HISTORY) for rule, r in history.items()},
               estimated_funding_from=next((r["time"][:10] for r in rows if r["funding_src"] == "est"), None))
    out["action"] = plan(signal, current)
    return out, history, live, book, side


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


def holding(m, side, start):
    """{day: position held in the day's last candle}."""
    return day_ends(m, np.append(0, side)[np.searchsorted(m.time, start):len(m.time)], start)


def journal(out, live, book, side, funding):
    """Append new days and this candle's signal. Never rewrite a recorded line."""
    stamp = out["generated_at"]
    nav, revisions = read("nav.csv"), read("revisions.csv")
    ends = {rule: day_ends(book, r.equity, LIVE_START) for rule, r in live.items()} if live else {}
    known = {(r["date"], rule): float(r[f"{rule}_btc"]) for r in nav for rule in RULES}
    known.update({(r["date"], r["account"]): float(r["recomputed_btc"]) for r in revisions})
    fresh = 0
    for (d, rule), value in known.items():
        if abs(ends[rule][d] - value) > 1e-6:
            revisions.append(dict(date=d, account=rule, recorded_btc=f"{value:.8f}", recomputed_btc=f"{ends[rule][d]:.8f}", noted_at=stamp))
            fresh += 1
    if live:
        position, marks = holding(book, side, LIVE_START), day_ends(book, book.close[np.searchsorted(book.time, LIVE_START):], LIVE_START)
        t, before = live["martingale"].trades, dict.fromkeys(RULES, 1.)
        for d in ends["fixed"]:
            if (d, "fixed") not in known:
                k = np.searchsorted(t["opened"], np.datetime64(d, "s") + DAY - STEP, "right") - 1 if t else -1
                nav.append(dict(date=d, **{f"{rule}_btc": f"{ends[rule][d]:.8f}" for rule in RULES}, **{f"{rule}_day_pct": f"{100 * (ends[rule][d] - before[rule]):.4f}" for rule in RULES},
                                position=SIDE[int(position[d])], martingale_size_btc=float(t["size"][k]) if position[d] else 0., eth_btc=marks[d], funding=funding.get(d, "official"), recorded_at=stamp))
            before = {rule: ends[rule][d] for rule in RULES}
    save("nav.csv", NAV, nav)
    save("revisions.csv", REVISIONS, revisions)
    signals, s = read("signals.csv"), out["signal"]
    if not signals or signals[-1]["candle_close"] != s["candle_close"]:
        now = out["now"]["martingale"] if out["now"] else dict(size_btc=0., next_btc=f.BASE)
        signals.append(dict(run_at=stamp, candle_close=s["candle_close"], eth_btc=s["eth_btc"], signal_line=f"{s['signal_line']:.9f}", ema300=f"{s['ema300']:.6f}", signal=s["name"],
                            long_above=f"{s['long_above']:.6f}", short_below=f"{s['short_below']:.6f}", martingale_btc=now["size_btc"] or now["next_btc"], action=out["action"]))
    save("signals.csv", SIGNALS, signals)
    out["revisions_this_run"] = fresh


def ledger(name, result):
    t = result.trades
    return [dict(account=name, opened=iso(t["opened"][i]), side=SIDE[int(t["side"][i])], size_btc=float(t["size"][i]), eth=f"{t['size'][i] / t['entry'][i]:.4f}", entry=float(t["entry"][i]),
                 closed="" if t["open"][i] else iso(t["closed"][i]), exit="" if t["open"][i] else float(t["exit"][i]), price_pnl_btc=f"{t['pnl'][i] - t['carry'][i] + t['fees'][i]:.8f}",
                 funding_btc=f"{t['carry'][i]:.8f}", fees_btc=f"{t['fees'][i]:.8f}", net_btc=f"{t['pnl'][i]:.8f}") for i in range(len(t["pnl"]))] if t else []


def main(now=None):
    rows, spot, notes = live_data.update(now)
    out = build(rows, spot, now)[0]
    seen = [r["signal"] for r in read("signals.csv") if r["candle_close"] < out["signal"]["candle_close"]]
    out, history, live, book, side = build(rows, spot, now, seen[-1] if seen else None)
    journal(out, live, book, side, {r["time"][:10]: "est" for r in rows if r["funding_src"] == "est"})
    out["notes"] = notes
    (LIVE / "state.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    trades = [r for rule, x in history.items() for r in ledger(rule, x)] + [r for rule, x in (live or {}).items() for r in ledger(f"live {rule}", x)]
    save("trades.csv", list(trades[0]), trades)
    ends = {rule: day_ends(book, r.equity, HISTORY) for rule, r in history.items()}
    price, position = day_ends(book, book.close[np.searchsorted(book.time, HISTORY):], HISTORY), holding(book, side, HISTORY)
    save("equity.csv", ("date", "martingale_btc", "fixed_btc", "eth_btc", "side"),
         [dict(date=d, martingale_btc=f"{ends['martingale'][d]:.6f}", fixed_btc=f"{ends['fixed'][d]:.6f}", eth_btc=price[d], side=int(position[d])) for d in ends["fixed"]])
    return out


if __name__ == "__main__":
    print(json.dumps(main(), indent=1, ensure_ascii=False))
