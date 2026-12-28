"""Try to break the filtered four-hour result with data and code it was not built on.

  python h4_filter_audit.py   # downloads about 500 MB of raw Binance files once, then takes a minute

Prices are rebuilt from one-minute files, each checked against its published SHA-256. Tests:

  minutes     the same candles built from minutes: are the study's prices right?
  late        every trade filled 1 to 239 minutes after the close
  start       four-hour candles that start 0, 10, 20 ... 230 minutes after midnight UTC
  signal      perpetual or mark price in the signal instead of spot
  taker       average price paid by real taker orders on our side just after each signal
  random      the same price moves in random order, so there is no trend to find
  coins       the same rule and sizes on other Binance pairs
"""
import csv
import hashlib
import io
import json
import threading
import zipfile
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import numpy as np

import h4_filter as f
import live_data
from h4_filter import CAP, COST, EMA, FAST, stamp
from h4_filter_study import shuffled

CACHE, FILES, RULE = Path("audit_cache"), "https://data.binance.vision/data/", (*FAST, EMA)
TRUTH = {"true": 1., "false": 0.}
ZERO, END = np.datetime64("2018-01-01", "s"), np.datetime64("2026-12-28", "s")
MINUTES = int((END - ZERO).astype(int)) // 60
PERP = int((np.datetime64("2023-06-01", "s") - ZERO).astype(int)) // 60
WINDOWS = {"since 2023": (stamp(2023, 1, 1), None), "2019-2022": (stamp(2019, 1, 1), stamp(2023, 1, 1))}
PAIRS = ("ETHBTC BNBBTC LTCBTC XRPBTC ADABTC TRXBTC LINKBTC BCHBTC DOGEBTC SOLBTC DOTBTC AVAXBTC UNIBTC "
         "BTCUSDT ETHUSDT BNBUSDT LTCUSDT XRPUSDT ADAUSDT").split()


# ---------------------------------------------------------------- raw files
def table(path, columns):
    """Columns of a published zip as numbers, or None if it does not exist."""
    body = live_data.fetch(FILES + path)
    if body is None:
        return None
    if live_data.fetch(FILES + path + ".CHECKSUM").split()[0].decode() != hashlib.sha256(body).hexdigest():
        raise ValueError(f"Wrong checksum for {path}")
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        lines = z.read(z.namelist()[0]).decode().splitlines()
    out = np.array([[TRUTH.get(x[c]) if x[c] in TRUTH else float(x[c]) for c in columns] for x in (r.split(",") for r in lines) if x[0].isdigit()])
    out[:, 0] = np.where(out[:, 0] > 1e14, out[:, 0] // 1000, out[:, 0])  # spot files switched to microseconds in 2025
    return out


def series(name, paths, columns):
    target = CACHE / f"{name}.npy"
    if not target.exists():
        CACHE.mkdir(exist_ok=True)
        with ThreadPoolExecutor(12) as pool:
            data = np.concatenate([x for x in pool.map(lambda p: table(p, columns), paths) if x is not None])
        part = target.with_suffix(f".{threading.get_ident()}.npy")  # two fills can want the same day at once
        np.save(part, data)
        part.replace(target)
    return np.load(target)


def months(first):
    return [str(x) for x in np.arange(np.datetime64(first), np.datetime64("2026-12"))]


def klines(name, folder, kind, first):
    file = f"{kind}/ETHBTC/1m/ETHBTC-1m-"
    return series(name, [f"{folder}/monthly/{file}{x}.zip" for x in months(first)] + [f"{folder}/daily/{file}2026-12-{x:02d}.zip" for x in range(1, 28)], (0, 1, 4))


def rates(symbol):
    a = series(f"funding_{symbol}", [f"futures/um/monthly/fundingRate/{symbol}/{symbol}-fundingRate-{x}.zip" for x in months("2020-01")], (0, 2))
    return {round(t / 60000) - int(ZERO.astype(int)) // 60: r for t, r in a}


def minute(a):
    """Opens and closes on a full minute grid. A minute without a record repeats the last close."""
    i = (a[:, 0] // 60000).astype(int) - int(ZERO.astype(int)) // 60
    keep = (i >= 0) & (i < MINUTES)
    op, close = np.full(MINUTES, np.nan), np.full(MINUTES, np.nan)
    op[i[keep]], close[i[keep]] = a[keep, 1], a[keep, 2]
    last = np.maximum.accumulate(np.where(np.isnan(close), 0, np.arange(MINUTES)))
    return np.where(np.isnan(op), close[last], op), close[last]


def tape():
    spot, perp, mark = (minute(klines(*x)) for x in (("spot", "spot", "klines", "2018-01"), ("perp", "futures/um", "klines", "2023-06"), ("mark", "futures/um", "markPriceKlines", "2023-06")))
    own, eth, btc = (rates(s) for s in ("ETHBTC", "ETHUSDT", "BTCUSDT"))
    paid = np.zeros(MINUTES)
    for t in eth:
        if t < PERP and t in btc:
            paid[t] = (eth[t] - btc[t]) * spot[0][t]
    for t, r in own.items():
        if PERP <= t < MINUTES:
            paid[t] = r * mark[0][t]
    return dict(spot=spot, perp=perp, mark=mark, paid=np.cumsum(paid))


def candles(d, begin=0, late=0, source="spot"):
    t = np.arange(begin, MINUTES - 239, 240)
    fill, end = np.minimum(t + late, MINUTES - 1), t + 239
    op, close = (np.where(x >= PERP, d["perp"][k][x], d["spot"][k][x]) for k, x in enumerate((fill, end)))
    signal = np.where(end >= PERP, d[source][1][end], d["spot"][1][end])
    time = ZERO + (60 * t).astype("timedelta64[s]")
    assumed = np.where(time < stamp(2020, 1, 1), op * f.ASSUMED / 365.25 / 6, 0.)
    return f.Market(time, close, signal, np.diff(d["paid"][fill], prepend=0.), assumed, op)


# ---------------------------------------------------------------- tests
def ready():
    batch.tape = tape()


def batch(job):
    test, case, options = job
    m = candles(batch.tape, **options)
    side, out = f.decide(m, RULE), []
    for window, (start, stop) in WINDOWS.items():
        for cap in (CAP, 2, 1):
            q = f.metrics(m, f.run(m, side, start, stop, cap), start)
            out.append(dict(test=test, case=case, window=window, cap=cap, cost_bp=COST, **{k: q[k] for k in ("return_pct", "max_dd_pct", "calmar", "longest_wait_days")}))
    return out


def fills(m, trades):
    """(time, 1 buy or -1 sell, study price) for each fill on the perpetual."""
    out = []
    for i, side in enumerate(trades["side"].tolist()):
        out.append((trades["opened"][i], side, trades["entry"][i]))
        if not trades["open"][i]:
            out.append((trades["closed"][i], -side, trades["exit"][i]))
    return [x for x in out if x[0] >= stamp(2023, 6, 1)]


def taker(fill):
    """Average price of taker orders on our side in the first 1, 5 and 15 minutes, and their size in BTC."""
    time, side, _ = fill
    day = str(time)[:10]
    a = series(f"trades_{day}", [f"futures/um/daily/aggTrades/ETHBTC/ETHBTC-aggTrades-{day}.zip"], (5, 1, 2, 6))
    begin = int(time.astype(int)) * 1000
    ours = a[(a[:, 0] >= begin) & (a[:, 3] == (side < 0))]  # the buyer was the maker, so the taker sold
    out = []
    for minutes in (1, 5, 15):
        x = ours[ours[:, 0] < begin + 60000 * minutes]
        x = x if len(x) else ours[:1]
        out += [(x[:, 1] * x[:, 2]).sum() / x[:, 2].sum(), (x[:, 1] * x[:, 2]).sum()]
    return out


def depth(fill):
    """BTC resting within 0.2% and 1% on the side we would hit, just after the close."""
    time, side, _ = fill
    body = live_data.fetch(f"{FILES}futures/um/daily/bookDepth/ETHBTC/ETHBTC-bookDepth-{str(time)[:10]}.zip")
    if body is None:
        return {}
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        lines = [x.split(",") for x in z.read(z.namelist()[0]).decode().splitlines()[1:]]
    begin = str(time).replace("T", " ")
    after = [x for x in lines if begin <= x[0] < begin[:14] + "05:00"]
    return {float(x[1]) * side: float(x[3]) for x in after if x[0] == after[0][0]}


def random_walk(job):
    """Four-hour moves since the start of the window in random order, traded for free."""
    seed, start = job
    m = random_walk.market
    r = np.diff(np.log(m.signal[np.searchsorted(m.time, start) - 1500:]))
    r = np.random.default_rng(seed).permutation(r - r.mean())
    p, zero = .05 * np.exp(np.append(0, np.cumsum(r))), np.zeros(len(r) + 1)
    n = f.Market(m.time[-len(p):], p, p, zero, zero, np.append(p[0], p[:-1]))
    side = f.decide(n, RULE)
    return [100 * (f.run(n, side, start, cap=cap, cost_bp=0).equity[-1] - 1) for cap in (1, CAP)]


def set_market():
    random_walk.market = f.load()


def pair(symbol):
    """Four-hour spot candles from the public API."""
    target = CACHE / f"pair_{symbol}.npy"
    if not target.exists():
        cursor, stop, out = int(ZERO.astype(int)) * 1000, int(END.astype(int)) * 1000, []
        while page := json.loads(live_data.fetch(f"https://data-api.binance.vision/api/v3/klines?symbol={symbol}&interval=4h&startTime={cursor}&endTime={stop - 1}&limit=1000")):
            out += [(r[0], float(r[1]), float(r[4])) for r in page if r[8] > 0]
            cursor = page[-1][0] + 1
        np.save(target, np.array(out))
    return np.load(target)


def save(name, rows, digits=4):
    with open(f"results/{name}.csv", "w", newline="") as stream:
        w = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows([{k: f"{v:.{digits}f}" if isinstance(v, float) else v for k, v in r.items()} for r in rows])


def main():
    m, facts = f.load(), []
    side, start = f.decide(m, RULE), stamp(2023, 1, 1)
    d = tape()
    own = candles(d)
    at = np.searchsorted(m.time, own.time)
    both = (at < len(m.time)) & (m.time[np.minimum(at, len(m.time) - 1)] == own.time)
    facts += [("four-hour candles compared", int(both.sum())), ("largest difference in the signal price since 2019", float(abs(own.signal[both] - m.signal[at[both]])[own.time[both] >= stamp(2019, 1, 1)].max())),
              ("largest difference in a perpetual funding payment", float(abs(own.funding[both] - m.funding[at[both]])[own.time[both] > stamp(2023, 6, 1)].max()))]
    jobs = [("minutes", 0, {})] + [("late", x, dict(late=x)) for x in (1, 5, 15, 30, 60, 120, 239)] + [("start", x, dict(begin=x)) for x in range(0, 240, 10)]
    jobs += [("signal", x, dict(source=x)) for x in ("perp", "mark")]
    with ProcessPoolExecutor(initializer=ready) as pool:
        rows = [r for part in pool.map(batch, jobs, chunksize=4) for r in part]

    trades = f.run(m, side, start).trades
    hits = fills(m, trades)
    with ThreadPoolExecutor(16) as pool:
        real, book = np.array(list(pool.map(taker, hits))), list(pool.map(depth, hits[::3]))
    study = np.array([x[2] for x in hits])
    way = np.array([x[1] for x in hits])
    for k, minutes in enumerate((1, 5, 15)):
        paid = m.open.copy()
        for (time, _, _), price in zip(hits, real[:, 2 * k]):
            paid[np.searchsorted(m.time, time)] = price
        facts += [(f"taker price against the study, first {minutes} min, bp", float(np.mean(way * (real[:, 2 * k] / study - 1)) * 1e4)),
                  (f"taker volume on our side, first {minutes} min, median BTC", float(np.median(real[:, 2 * k + 1])))]
        for cost in (COST, 5):
            for cap in (CAP, 2, 1):
                q = f.metrics(m, f.run(m._replace(open=paid), side, start, cap=cap, cost_bp=cost), start)
                rows.append(dict(test="taker", case=minutes, window="since 2023", cap=cap, cost_bp=cost, **{k: q[k] for k in ("return_pct", "max_dd_pct", "calmar", "longest_wait_days")}))
    for level in (.2, 1.):
        x = [b[level] for b in book if level in b]
        facts += [(f"BTC resting within {level:g}%, median", float(np.median(x))), (f"BTC resting within {level:g}%, worst tenth", float(np.percentile(x, 10)))]
    save("h4_filter_audit", rows, 2)

    free = m._replace(funding=0 * m.funding, assumed=0 * m.assumed)
    for name, begin in (("since 2023", start), ("since 2019", stamp(2019, 1, 1))):
        with ProcessPoolExecutor(initializer=set_market) as pool:
            luck = np.array(list(pool.map(random_walk, [(k, begin) for k in range(4000)], chunksize=100)))
        for k, (sizing, cap) in enumerate((("fixed", 1), ("martingale", CAP))):
            got = 100 * (f.run(free, side, begin, cap=cap, cost_bp=0).equity[-1] - 1)
            facts += [(f"random prices {name}, {sizing}: average return, %", float(luck[:, k].mean())), (f"random prices {name}, {sizing}: chance of the real return, %", 100 * float((luck[:, k] >= got).mean()))]
    for sizing, cap in (("fixed", 1), ("martingale", CAP)):
        pnl = np.sort(f.run(m, side, start, cap=cap).trades["pnl"])[::-1]
        facts += [(f"since 2023 without the best {n}, {sizing}, %", 100 * float(pnl[n:].sum())) for n in (1, 3, 5)]
    save("h4_filter_audit_facts", [dict(fact=a, value=b) for a, b in facts])

    with ThreadPoolExecutor(8) as pool:
        data = dict(zip(PAIRS, pool.map(pair, PAIRS)))
    coins = []
    for symbol, a in data.items():
        time, zero = np.datetime64(0, "s") + (a[:, 0] // 1000).astype(int).astype("timedelta64[s]"), np.zeros(len(a))
        n = f.Market(time, a[:, 2], a[:, 2], zero, zero, a[:, 1])
        s = f.decide(n, RULE)
        for window, (begin, stop) in WINDOWS.items():
            if time[0] > begin - np.timedelta64(60, "D"):
                continue
            q, g = (f.metrics(n, f.run(n, s, begin, stop, cap), begin) for cap in (1, CAP))
            coins.append(dict(pair=symbol, window=window, fixed_pct=q["return_pct"], fixed_dd_pct=q["max_dd_pct"], martingale_pct=g["return_pct"], martingale_dd_pct=g["max_dd_pct"],
                              orders_worse_pct=100 * float((shuffled(f.run(n, s, begin, stop, CAP).trades, 400)[:, 0] < g["return_pct"]).mean())))
    save("h4_filter_audit_coins", coins, 2)
    for a, b in facts:
        print(f"{a}: {b:.6g}")


if __name__ == "__main__":
    main()
