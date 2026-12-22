"""One row per monthly expiry for the slow H4 call spreads with 10% wings."""
import csv
from collections import defaultdict
from datetime import date

import h4
import monthly
import monthly_candles
import monthly_data
import wings_data
from research import OUT, write
from strategy import BASE, ASSETS


def direction(lines, day, hour):
    value = lines[h4.midnight(day).replace(hour=hour)]
    return "up" if value > 0 else "down" if value < 0 else "flat"


def quotes(lines):
    with wings_data.QUOTES.open() as stream:
        for r in csv.DictReader(stream):
            day = date.fromisoformat(r["entry"])
            signal = direction(lines, day, 0)
            if day.day != 1 or signal != r["signal"]:
                raise ValueError(f"Quote signal mismatch on {day}")
            yield dict(entry=day, expiry=date.fromisoformat(r["expiry"]), source="bid_ask",
                       signal=signal, pnl=float(r["pnl"]), costs=float(r["costs"]),
                       check="displayed_size", check_ok=int(r["depth_ok"]))


def add_wing(chain, row, expiry):
    """Add the traded upper call and preserve the original ATM choice."""
    k = float(row["strike"])
    center = monthly.select(chain, "C", 0)
    if (row["kind"] != "C" or date.fromisoformat(row["expiry"]) != expiry
            or float(row["index"]) != chain["index"] or float(row["settle"]) != chain["settle"]
            or not 0 < float(row["age_upper_s"]) <= 3600 or float(row["volume"]) <= 0
            or k <= max(center, chain["index"]) or float(row["coin"]) <= 0):
        raise ValueError(f"Invalid upper call for {row['asset']} on {row['entry']}")
    chain["quotes"][k, "C"] = dict(mark=float(row["coin"]), printed=True)
    if monthly.select(chain, "C", 0) != center:
        raise ValueError("Upper strike would change the existing ATM selection")


def candles(lines):
    groups = defaultdict(list)
    for path in (monthly_candles.DATA, wings_data.WINGS):
        with path.open() as stream:
            for r in csv.DictReader(stream):
                if r["kind"] == "C":
                    groups[date.fromisoformat(r["entry"]), r["asset"]].append(r)
    for day, expiry, book in monthly.roll_data(monthly_candles.DATA, candles=True):
        volume_ok = True
        for asset in ASSETS:
            atm, upper = groups.pop((day, asset))
            add_wing(book[asset], upper, expiry)
            volume_ok &= all(float(r["volume"])*float(r["index"]) >= BASE for r in (atm, upper))
        signal = direction(lines, day, 8)
        trade = monthly.trade(day, expiry, book, signal, "call_pair", 0, 3, hedge_width=10)
        yield dict(entry=day, expiry=expiry, source="last_trade", signal=signal, pnl=trade["pnl"],
                   costs=trade["costs"], check="hour_volume", check_ok=int(volume_ok))
    if groups:
        raise ValueError("Unpaired upper calls")


def spreads(data, lines, source):
    for day, expiry, book in data:
        signal = direction(lines, day, 8)
        t = monthly.trade(day, expiry, book, signal, "call_pair", 0, 3, hedge_width=10)
        yield dict(entry=day, expiry=expiry, source=source, signal=signal, pnl=t["pnl"],
                   costs=t["costs"], check="all_calls_printed" if source == "marks" else None,
                   check_ok=int(t["printed_sides"] == 4) if source == "marks" else None)


def path(rows):
    """Mark equity at each consecutive monthly expiry, including the initial high."""
    peak = equity = monthly.BOOK
    previous = None
    high_day = rows[0]["entry"]
    for row in rows:
        day, expiry = row["entry"], row["expiry"]
        if (expiry != monthly_data.last_friday(expiry.year, expiry.month) or day >= expiry
                or (previous and (expiry != monthly_data.next_month(previous) or day < previous))):
            raise ValueError(f"Nonconsecutive or overlapping trade ending {expiry}")
        previous = expiry
        equity += row["pnl"]
        if equity >= peak:
            peak, high_day = equity, expiry
        yield dict(**row, equity=equity, cumulative=equity-monthly.BOOK,
                   drawdown_pct=100*(equity/peak-1), days_below_peak=(expiry-high_day).days)


def stats(name, rows):
    return dict(sample=name, start=rows[0]["entry"], end=rows[-1]["expiry"],
                **monthly.period_stats(rows))


def annual(name, rows):
    years = defaultdict(list)
    for r in rows:
        years[r["expiry"].year].append(r)
    return [dict(sample=name, year=year, months=len(group), wins=sum(r["pnl"]>0 for r in group),
                 pnl=sum(r["pnl"] for r in group), ending_equity=group[-1]["equity"])
            for year, group in years.items()]


def run():
    OUT.mkdir(exist_ok=True)
    lines = monthly.signal_series()
    early, middle = list(quotes(lines)), list(candles(lines))
    recent = list(spreads(monthly.roll_data(), lines, "marks"))
    model = list(path(list(spreads(monthly.dvol_data(), lines, "dvol"))))
    full = list(path(early + middle + recent))
    n = len(recent)
    if [r["expiry"] for r in model] != [r["expiry"] for r in full[-len(model):]]:
        raise ValueError("Model dates do not align with the observed history")
    summary = [stats("composite", full), stats("bid_ask", early), stats("last_trade", middle),
               stats("marks", recent), stats("last_friday_only", middle+recent),
               stats("dvol", model), stats("dvol_early", model[:-n]), stats("dvol_recent", model[-n:])]
    write("wings_summary.csv", summary, digits=8)
    write("wings_monthly.csv", full, digits=8)
    write("wings_model.csv", model, digits=8)
    write("wings_annual.csv", annual("composite", full)+annual("dvol", model), digits=8)


if __name__ == "__main__":
    run()
