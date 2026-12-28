"""Render the ETH/BTC Trend pages from live/ and results/. Writes live/site/.

  Strategies/ETHBTCTrend/index.html         what it is, how to use it, results, risks
  Strategies/ETHBTCTrend/status/index.html  position, signal, performance, journal

The backtest numbers come from daily.py and portfolio.py. Run those first when the rule changes.
"""
import csv
import json
from datetime import datetime
from pathlib import Path
from statistics import fmean, median

NAME, BASE = "ETH/BTC Trend", "/Strategies/ETHBTCTrend/"
SUB = "Long or short ETH against BTC · daily MACD · results in BTC"
SITE = Path("live/site")
MINUS = "−"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()

CSS = """
:root{color-scheme:light;--bg:#ffffff;--panel:#fcfcfb;--ink:#0b0b0b;--ink2:#52514e;--line:rgba(11,11,11,0.12);--accent:#257de0;--a:#257de0;--b:#f47230;--cash:#8a94a0;--pos:#008a17;--neg:#d92f30;--warn:#a86f00;--font:'IBM Plex Sans',system-ui,sans-serif}
*{box-sizing:border-box}body{background:var(--bg);color:var(--ink);font-family:var(--font);line-height:1.5;margin:0}
.wrap{max-width:1080px;margin:0 auto;padding:28px 16px 48px}
h1,h2,h3{text-wrap:balance;line-height:1.15;margin:0}h1{font-size:30px;font-weight:700;letter-spacing:-0.01em}h2{font-size:1.35rem;margin:2.4rem 0 .8rem}h3{font-size:1.05rem;margin:1.2rem 0 .5rem}
p,li{max-width:72ch}.eyebrow{font-size:.75rem;letter-spacing:.08em;text-transform:uppercase;color:var(--ink2);margin-bottom:.4rem}.lede{font-size:1.05rem;color:var(--ink2);max-width:72ch}
.grid{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(158px,1fr))}
.tile{background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:12px 14px;min-width:0}.tile .k{font-size:.72rem;letter-spacing:.06em;text-transform:uppercase;color:var(--ink2)}.tile .v{font-size:1.5rem;font-weight:700}.tile .s{font-size:.78rem;color:var(--ink2)}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:14px 16px;margin:12px 0;min-width:0}
.now{border-left:4px solid var(--accent)}.now h3{margin-top:0}.now p{font-size:1.05rem;margin:.2rem 0}
.chart{position:relative;height:320px;max-width:100%}.chart.sm{height:220px}
table{border-collapse:collapse;width:100%;font-size:.86rem;font-variant-numeric:tabular-nums}th,td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}th:first-child,td:first-child,td.l,th.l{text-align:left}th{color:var(--ink2);font-weight:600;font-size:.75rem;text-transform:uppercase;letter-spacing:.04em;position:sticky;top:0;background:var(--panel)}
td.w{white-space:normal;min-width:240px}@media(max-width:600px){th,.fit td{white-space:normal}th,td{padding:6px}}.tscroll{overflow-x:auto;max-width:100%}.tall{max-height:440px;overflow-y:auto}
.pos{color:var(--pos)}.neg{color:var(--neg)}
.pill{display:inline-block;padding:2px 9px;border-radius:999px;font-size:.8rem;font-weight:600;letter-spacing:.03em;border:1px solid var(--line)}
.long{background:#e9f2fc;color:#1a5fae;border-color:#257de0}.short{background:#fdeee5;color:#a8430c;border-color:#f47230}.off{background:#eff0f2;color:var(--ink2)}
.note{font-size:.82rem;color:var(--ink2)}ul,ol{padding-left:1.2rem}li{margin:.25rem 0}
.two{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(300px,1fr))}.two .panel{margin:0}.two h3{margin-top:0}
.tabs{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0 8px}.tabs a{font-size:.8rem;padding:4px 11px;border-radius:999px;border:1px solid var(--line);color:var(--ink2);text-decoration:none}.tabs a.cur{background:var(--ink);color:#fff;border-color:var(--ink)}
.legend{display:flex;gap:14px;flex-wrap:wrap;font-size:.8rem;color:var(--ink2);margin-bottom:6px}.legend i{display:inline-block;width:14px;height:3px;border-radius:2px;margin-right:6px;vertical-align:3px}
a{color:#1a68c4}
"""

JS = """
const css=n=>getComputedStyle(document.documentElement).getPropertyValue(n).trim();
Chart.defaults.font.family="'IBM Plex Sans',system-ui,sans-serif";Chart.defaults.color=css('--ink2');
function line(id,labels,sets,fmt,opt){opt=opt||{};new Chart(document.getElementById(id),{type:'line',
data:{labels:labels,datasets:sets.map(s=>Object.assign({pointRadius:0,pointHoverRadius:4,borderWidth:2,tension:0},s))},
options:{responsive:true,maintainAspectRatio:false,animation:false,interaction:{mode:'index',intersect:false},
plugins:{legend:{display:false},tooltip:{callbacks:{label:c=>(opt.tip?opt.tip(c):c.dataset.label+': '+fmt(c.parsed.y))}}},
scales:{x:{grid:{display:false},ticks:{maxRotation:0,autoSkip:true,maxTicksLimit:innerWidth<600?4:opt.ticks||8,callback(v){return this.getLabelForValue(v).slice(0,7)}}},
y:{grid:{color:'rgba(11,11,11,.07)'},border:{display:false},ticks:{maxTicksLimit:6,callback:v=>fmt(v)}}}}})}
"""


def rows(path):
    with open(path) as stream:
        return list(csv.DictReader(stream))


def pct(x, digits=1):
    text = f"{abs(x):.{digits}f}"
    return ("" if float(text) == 0 else "+" if x > 0 else MINUS) + text + "%"


def num(x, digits=4, sign=False):
    text = f"{abs(x):.{digits}f}"
    return ("" if float(text) == 0 else MINUS if x < 0 else "+" if sign else "") + text


def tone(x):
    return "pos" if x > 0 else "neg" if x < 0 else ""


def when(iso, clock=True):
    t = datetime.fromisoformat(iso)
    return f"{t.day} {MONTHS[t.month - 1]} {t.year}" + (f", {t:%H:%M} UTC" if clock else "")


def pill(name, extra=""):
    return f'<span class="pill {dict(LONG="long", SHORT="short").get(name, "off")}">{name}{extra}</span>'


def tile(k, v, s):
    return f'<div class="tile"><div class="k">{k}</div><div class="v">{v}</div><div class="s">{s}</div></div>'


def table(head, body, left=(), tall=False):
    h = "".join(f'<th{" class=l" if i in left else ""}>{c}</th>' for i, c in enumerate(head))
    fit = " fit" if len(head) <= 5 else ""  # small tables wrap on a phone, long ones scroll
    return (f'<div class="panel"><div class="tscroll{" tall" if tall else ""}{fit}"><table><thead><tr>{h}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div></div>')


def td(value, cls=""):
    return f'<td class="{cls}">{value}</td>' if cls else f"<td>{value}</td>"


def signed(value, digits=1):
    return td(pct(value, digits), tone(round(value, digits)))


def legend(*items):
    return '<div class="legend">' + "".join(f'<span><i style="background:{c}"></i>{n}</span>' for n, c in items) + "</div>"


def page(title, current, body, script):
    tabs = "".join(f'<a href="{BASE}{p}"{" class=cur" if p == current else ""}>{n}</a>'
                   for p, n in (("", "Full report"), ("status/", "What is on now")))
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{title} — ZembiHF</title><meta name="description" content="{SUB}">'
            '<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;600;700&display=swap">'
            '<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>'
            f'<style>{CSS}</style></head><body><div class="wrap"><div class="eyebrow"><a href="/" target="_top">ZembiHF</a> · <a href="/strategies/" target="_top">Strategies</a> · Crypto · {NAME}</div>'
            f'<div class="tabs">{tabs}</div>{body}</div><script>{JS}{script}</script></body></html>')


def trades_table(trades, tall=True):
    body = []
    for t in reversed(trades):
        net = float(t["net_btc"])
        body.append("<tr>" + td(t["opened"]) + td(t["side"].capitalize(), "l") + td(f'{float(t["size_x"]):.0f}×')
                    + td(f'{float(t["entry"]):.6f}') + td(t["closed"] or "open") + td(f'{float(t["exit"]):.6f}' if t["exit"] else "–")
                    + td(t["why_out"], "l") + td(num(net, 4, True), tone(net)) + "</tr>")
    return table(("Opened (00:00 UTC)", "Side", "Size", "Entry", "Closed", "Exit", "Why it closed", "Net, BTC"), body, (1, 6), tall)


def result(name, *keys):
    """Rows of results/<name>.csv with numbers as floats, optionally keyed."""
    out = []
    for r in rows(f"results/{name}.csv"):
        out.append({})
        for k, v in r.items():
            try:
                out[-1][k] = float(v)
            except ValueError:
                out[-1][k] = v
    return {tuple(r[k] for k in keys): r for r in out} if keys else out


def losing_run(trades):
    """The longest run of losing fixed-size trades, and what the same dates cost with recovery sizing."""
    fixed = [t for t in trades if t["rule"] == "fixed"]
    best, run = [], []
    for t in fixed:
        run = [*run, t] if t["pnl"] < 0 else []
        best = max(best, run, key=len)
    a, z = best[0]["opened"], best[-1]["closed"]
    other = sum(t["pnl"] for t in trades if t["rule"] == "recovery" and t["opened"] >= a and t["closed"] and t["closed"] <= z)
    return dict(count=len(best), start=a, end=z, fixed=-sum(t["pnl"] for t in best), recovery=-other)


def study():
    """Everything the pages quote from the research files."""
    grid = result("daily_grid")
    settings = [r for r in grid if r["rule"] == "MACD line above zero"]
    quick = [r["2019 – 2022"] > 0 for r in settings if r["slow"] <= 35]
    slow = [r["2019 – 2022"] > 0 for r in settings if r["slow"] > 35]
    starts = result("daily_starts")
    middle = {k: median(r[k] for r in starts) for k in starts[0] if k != "start"}
    correlations = result("portfolio_correlation")
    return dict(run=losing_run(result("daily_trades")), period=result("daily_periods", "period", "rule"), delay=result("daily_delay", "trade_hour_utc", "rule"), years=result("daily_years"),
                quick=quick, slow=slow, recent=sum(r["2023 – now"] > 0 for r in settings), named={r["rule"]: r for r in grid if r not in settings},
                starts=starts, middle=middle, correlations=correlations, average=fmean(r["fixed"] for r in correlations),
                portfolio=result("portfolio", "start", "portfolio", "money"), h4=result("early_spot", "rule", "end_exclusive"))


def down(x):
    """A drawdown is always a loss, so it needs no color."""
    return td(pct(x))


def report(b, equity, trades, early, r):
    P, S, now = r["period"], b["stats"], b["signal"]
    A, B, C = "Jun 2016 – 2018", "2019 – 2022", "2023 – now"
    before, after = P[B, "fixed"], P[C, "fixed"]
    s, m, mid = S["fixed"], S["recovery"], r["middle"]
    starts, run = r["starts"], r["run"]
    average = [fmean(x[f"{k}_longest_wait_days"] for x in starts) for k in ("fixed", "recovery")]
    same = {name: row for (name, rule), row in P.items() if rule == "fixed, recovery's average size"}
    late = P[B, "fixed, one day late"]
    h4_end = r["h4"]["fixed", "2023-01-01"], r["h4"]["double2 with recovery exit", "2023-01-01"]
    tiles = "".join((
        tile("Before 2023, fixed size", f'<span class="pos">{pct(before["return_pct"])}</span>', "January 2019 to December 2022, in BTC"),
        tile("Since 2023, fixed size", f'<span class="{tone(round(after["return_pct"], 1))}">{pct(after["return_pct"])}</span>', "January 2023 to 17 December 2026"),
        tile("Largest drawdown", pct(s["max_dd_pct"]), f'fixed size. {pct(m["max_dd_pct"])} with recovery sizing'),
        tile("With recovery sizing", pct(m["return_pct"]), f'since 2019, against {pct(s["return_pct"])} at fixed size'),
        tile("Link to our other strategies", num(r["average"], 2, True), f'average monthly correlation with {len(r["correlations"])} strategies')))
    how = f"""<div class="two"><div class="panel"><h3>The strategy: one constant size</h3><ol>
<li><b>Signal.</b> Take daily ETH/BTC closes at 00:00 UTC. The MACD line is EMA(12) minus EMA(26), with no further smoothing.</li>
<li><b>Above zero:</b> long ETH/BTC. <b>Below zero:</b> short. It crosses zero about {s["trades"] / (len(equity) / 365.25):.0f} times a year.</li>
<li><b>Size.</b> 0.25 BTC of ETH/BTC for each 1 BTC of capital, on every trade, whatever happened before.</li>
<li><b>Entry.</b> Trade right after the daily close that turned the signal. The old position closes and the new one opens together.</li></ol></div>
<div class="panel"><h3>Optional: recovery sizing</h3><ol>
<li><b>After a losing trade</b> the next one is 0.50 BTC. It never goes higher.</li>
<li><b>Back to normal</b> at the first open after a daily close with the account at its previous high.</li>
<li><b>What it is for.</b> It shortens the wait to get back to a high. It is a capped martingale and has no edge of its own: it only makes the same signal bigger after a loss.</li>
<li><b>When to skip it.</b> If this is the only strategy you run. See the portfolio section below.</li></ol></div></div>"""
    use = f"""<ul><li><b>Starting now.</b> The signal is {now["name"].lower()}. Take 0.25 BTC of {now["name"].lower()} ETH/BTC per 1 BTC of capital set aside for this strategy, at normal size even if a tracked account is doubled.</li>
<li><b>Be on time.</b> Trading a full day late took the 2019 – 2022 result from {pct(before["return_pct"])} to {pct(late["return_pct"])}, and since 2023 from {pct(after["return_pct"])} to {pct(P[C, "fixed, one day late"]["return_pct"])}. A few hours mattered little. The <a href="{BASE}status/">status page</a> is updated just after the daily close and shows the closing price that would turn the signal next.</li>
<li><b>Keep it small and next to other strategies.</b> On its own it has been below its May 2021 high for more than five years. As one of seven equal parts of a portfolio, the longest wait was {r["portfolio"]["2019-01", "with ETH/BTC fixed", "rebalanced"]["longest_wait_months"]:.0f} months.</li>
<li><b>Do not raise the cap to 4×.</b> It took the drawdown from {pct(P["2019 – now", "recovery"]["max_dd_pct"], 0)} to {pct(P["2019 – now", "recovery, up to 4x"]["max_dd_pct"], 0)}.</li></ul>"""
    period_rows = []
    for name in (A, B, C, "2019 – now"):
        f, g = P[name, "fixed"], P[name, "recovery"]
        period_rows.append("<tr>" + td(name) + signed(f["return_pct"]) + down(f["max_dd_pct"]) + td(f'{f["longest_wait_days"]:,.0f}')
                           + signed(g["return_pct"]) + down(g["max_dd_pct"]) + td(f'{g["longest_wait_days"]:,.0f}') + "</tr>")
    year_rows = ["<tr>" + td(f'{y["year"]:.0f}' + (" from June" if y["year"] == 2016 else " so far" if f'{y["year"]:.0f}' == b["through"][:4] else "")) + signed(y["fixed"]) + signed(y["recovery"]) + "</tr>"
                 for y in r["years"]]
    compare = "".join("<tr>" + td(label) + td(show(mid["fixed_" + k])) + td(show(mid["recovery_" + k])) + "</tr>" for label, k, show in (
        ("Typical return", "return_pct", pct), ("Typical largest drawdown", "max_dd_pct", pct)))
    compare = "<tr>" + td("Average longest wait for a new high") + "".join(td(f"{v:.0f} days") for v in average) + "</tr>" + compare
    worst = [min(x[f"{k}_max_dd_pct"] for x in starts) for k in ("fixed", "recovery")]
    lost = [sum(x[f"{k}_return_pct"] < 0 for x in starts) for k in ("fixed", "recovery")]
    compare += "<tr>" + td("Worst drawdown of any start") + td(pct(worst[0])) + td(pct(worst[1])) + "</tr><tr>" + td("Lost money") + "".join(td(f"{n} of {len(starts)}") for n in lost) + "</tr>"
    mixes = []
    for start, label in (("2019-01", "2019"), ("2022-01", "2022")):
        for name, title in (("others only", "Other strategies only"), ("with ETH/BTC fixed", "plus this one, fixed size"), ("with ETH/BTC recovery", "plus this one, recovery sizing"),
                            ("ETH/BTC fixed alone", "This one alone, fixed size"), ("ETH/BTC recovery alone", "This one alone, recovery sizing")):
            x = r["portfolio"][start, name, "rebalanced"]
            mixes.append("<tr>" + td(f"Since {label}") + td(title, "l") + td(f'{x["strategies"]:.0f}') + down(x["max_dd_pct"]) + td(f'{x["longest_wait_months"]:.0f} months') + "</tr>")
    links = "".join("<tr>" + td(x["strategy"]) + td(f'{x["months"]:.0f}') + td(num(x["fixed"], 2, True)) + td(num(x["recovery"], 2, True)) + "</tr>" for x in sorted(r["correlations"], key=lambda x: x["fixed"]))
    moved, still = (r["portfolio"]["2022-01", "with ETH/BTC recovery", k] for k in ("rebalanced", "never moved"))
    smooth, cross = r["named"]["signal line above zero"], r["named"]["MACD line above signal line"]
    body = f"""<h1>{NAME}</h1><p class="lede">Holds ETH against BTC when the daily MACD line is above zero and shorts it when the line is below. One constant size. Everything is measured in BTC, so the result does not depend on whether crypto itself rises. <a href="{BASE}status/">What is on now →</a></p>
<div class="grid">{tiles}</div>
<div class="panel now"><h3>The short version</h3><p>At fixed size, without any doubling, it made {pct(before["return_pct"])} from 2019 to 2022, with a gain in each of the four years. Since 2023 it has been about flat, with a {abs(after["max_dd_pct"]):.0f}% drawdown on the way. It moves on its own, unrelated to our other strategies. Treat it as a small part of a portfolio, not as a strategy to run alone.</p></div>
<h2>How it works</h2>{how}<h2>How to use it</h2>{use}
<h2>Account since 2019</h2><div class="panel">{legend(("Fixed size", "var(--a)"), ("Recovery sizing", "var(--cash)"))}<div class="chart"><canvas id="eq"></canvas></div><p class="note">1 BTC starting account, daily closes, 10 bp per fill. Until May 2023: spot prices with the published ETHUSDT minus BTCUSDT perpetual funding, and an assumed 5% a year in 2019. After that: the ETHBTC perpetual and its own funding.</p></div>
<h2>Drawdown</h2><div class="panel">{legend(("Fixed size", "var(--a)"), ("Recovery sizing", "var(--cash)"))}<div class="chart sm"><canvas id="dd"></canvas></div><p class="note">Percent below the previous account high. The fixed-size account has been below its May 2021 high ever since.</p></div>
<h2>When it was long and short</h2><div class="panel">{legend(("Long ETH/BTC", "var(--a)"), ("Short ETH/BTC", "var(--b)"))}<div class="chart sm"><canvas id="ratio"></canvas></div><p class="note">ETH/BTC price, colored by the position held that day.</p></div>
<h2>Results by period</h2>{table(("In BTC", "Fixed size", "Drawdown", "Longest wait, days", "Recovery sizing", "Drawdown", "Longest wait, days"), period_rows)}
<p class="note">Each period starts with a new 1 BTC account. Study data to 17 December 2026.</p>
<div class="two"><div>{table(("Year", "Fixed size", "Recovery sizing"), year_rows)}</div><div class="panel"><h3>2016 to 2018</h3>{legend(("Fixed size", "var(--a)"), ("Recovery sizing", "var(--cash)"))}<div class="chart sm"><canvas id="early"></canvas></div><p class="note">Separate 1 BTC account from June 2016, weekly points. One long trade from January to July 2017 made most of the {pct(P[A, "fixed"]["return_pct"], 0)}. ETH was far smaller then, so do not expect it again.</p></div></div>
<h2>What recovery sizing does</h2><p>A new 1 BTC account was started every month from 2019 to 2024 and run for two years. Recovery sizing got back to a high sooner in {100 * sum(x["recovery_longest_wait_days"] < x["fixed_longest_wait_days"] for x in starts) / len(starts):.0f}% of them and never took longer. On average it saved {average[0] - average[1]:.0f} days. It helped when trends returned soon, for accounts opened in 2019 or 2024. It did almost nothing for accounts opened in 2022 and 2023, where it roughly doubled the loss.</p>
{table((f"{len(starts)} two-year accounts", "Fixed size", "Recovery sizing"), [compare])}
<p>Part of the extra return is simply a bigger position: recovery sizing held {P["2019 – now", "recovery"]["avg_size_x"]:.1f}× on average since 2019. Holding that size all the time would have made {pct(same["2019 – now"]["return_pct"])} with a {pct(same["2019 – now"]["max_dd_pct"], 0)} drawdown, so the timing added a little after 2019. From 2016 to 2018 it hurt: {pct(P[A, "recovery"]["return_pct"], 0)} against {pct(same[A]["return_pct"], 0)}.</p>
<h2>Next to our other strategies</h2><p>This strategy has almost no link to the others we publish. That is what makes a bad stretch here bearable, with or without the doubling. The combined portfolio was never below its high for long, while this strategy alone waited for years.</p>
{table(("Window", "Equal parts, evened out monthly", "Parts", "Largest drawdown", "Longest wait"), mixes, (1,))}
<ul><li><b>In a portfolio the doubling hardly shows.</b> The worst month with recovery sizing cost {abs(r["portfolio"]["2019-01", "ETH/BTC recovery alone", "rebalanced"]["worst_month_effect_pct"]):.1f}% of this strategy’s capital, but {abs(moved["worst_month_effect_pct"]):.1f}% of an eleven-part portfolio.</li>
<li><b>Moving money between strategies did more than doubling.</b> Since 2022, evening out the parts every month kept the drawdown at {pct(moved["max_dd_pct"])}. Leaving the money where it was gave {pct(still["max_dd_pct"])}, for a higher return because two crypto strategies grew very large.</li>
<li><b>Read the size of these numbers with care.</b> The other series are published backtests, most of them chosen with hindsight. The low correlation is the useful part.</li></ul>
{table(("Monthly correlation with", "Months", "Fixed size", "Recovery sizing"), [links])}
<h2>What to keep in mind</h2><ul>
<li><b>The profit is thin.</b> The best two trends since 2019 earned {num(s["top_two_btc"], 2)} BTC. All the others together lost {num(abs(s["rest_btc"]), 2)}. {100 * s["wins"] / s["trades"]:.0f}% of trades made money.</li>
<li><b>Similar settings agree, slow ones do not.</b> With a slow average of 35 days or less, {sum(r["quick"])} of {len(r["quick"])} settings made money at fixed size from 2019 to 2022. With a longer one, only {sum(r["slow"])} of {len(r["slow"])} did. Since 2023, {r["recent"]} of all {len(r["quick"]) + len(r["slow"])} did, mostly by small amounts.</li>
<li><b>Other ways to read the same MACD</b> also made money from 2019 to 2022: {pct(smooth[B], 0)} for the smoothed signal line above zero and {pct(cross[B], 0)} for the MACD line above its signal line. Since 2023 they made {pct(smooth[C], 0)} and {pct(cross[C], 0)}.</li>
<li><b>Recovery sizing deepens long losing runs.</b> {run["count"]} trades in a row lost between {when(run["start"], False)} and {when(run["end"], False)}. That cost {run["fixed"]:.2f} BTC per 1 BTC of starting capital at fixed size and {run["recovery"]:.2f} with recovery sizing.</li>
<li><b>Only days from 29 December 2026 are a real test.</b> The rule was chosen on 28 December 2026, after seeing everything before it.</li>
<li><b>It is a BTC result.</b> A falling bitcoin price can still leave you with fewer dollars. Liquidation and thin order books are not modeled.</li></ul>
<h2>What changed on 28 December 2026</h2><p>This page first showed a slow four-hour version. It was withdrawn the same day: at fixed size it lost {abs(h4_end[0]["return_pct"]):.0f}% from 2019 to 2022, and the doubling hid that by turning it into {pct(h4_end[1]["return_pct"], 0)}. A strategy now has to make money at fixed size first. For a short time that day it used the smoothed daily signal line, before settling on the MACD line itself. No live account had started. The old journal is kept: <a href="{BASE}h4/nav.csv">days</a>, <a href="{BASE}h4/signals.csv">signals</a>, <a href="{BASE}h4/trades.csv">trades</a>.</p>
<h2>All trades since 2019, fixed size</h2>{trades_table([t for t in trades if t["account"] == "fixed"])}
<p class="note">Model book, not a live account. Prices: Binance spot and ETHBTC perpetual through {when(b["through"], False)}, Bitfinex and Coinbase before July 2017. Downloads: <a href="{BASE}trades.csv">trades of all accounts</a>, <a href="{BASE}nav.csv">daily journal</a>, <a href="{BASE}signals.csv">signal log</a>. Research and code: <a href="https://github.com/marcinzieba4-bot/ETH_BTC_RelVol">ETH_BTC_RelVol</a>. Not financial advice.</p>"""
    data = dict(d=[x["date"] for x in equity], f=[float(x["fixed_btc"]) for x in equity], m=[float(x["recovery_btc"]) for x in equity],
                x=[float(x["eth_btc"]) for x in equity], s=[int(x["side"]) for x in equity],
                ed=[x["date"] for x in early], ef=[float(x["fixed_btc"]) for x in early], em=[float(x["recovery_btc"]) for x in early])
    for source, target in (("f", "df"), ("m", "dm")):
        peak, data[target] = 1., []
        for v in data[source]:
            peak = max(peak, v)
            data[target].append(round(100 * (v / peak - 1), 2))
    script = f"const D={json.dumps(data, separators=(',', ':'))};" + """
const A=css('--a'),B=css('--b'),G=css('--cash'),btc=v=>v.toFixed(2)+' BTC',pc=v=>(v<0?'\\u2212':'')+Math.abs(v).toFixed(1)+'%';
const two=(f,m)=>[{label:'Fixed size',data:f,borderColor:A},{label:'Recovery sizing',data:m,borderColor:G,borderWidth:1.5}];
line('eq',D.d,two(D.f,D.m),btc);line('dd',D.d,two(D.df,D.dm),pc);line('early',D.ed,two(D.ef,D.em),btc);
line('ratio',D.d,[{label:'ETH/BTC',data:D.x,borderColor:A,segment:{borderColor:c=>D.s[c.p1DataIndex]>0?A:B}}],v=>v.toFixed(3),{tip:c=>'ETH/BTC '+c.parsed.y.toFixed(5)+(D.s[c.dataIndex]>0?' · long':' · short')});"""
    return page(NAME, "", body, script)


def status(b, equity, trades, signals, nav, revisions):
    sig, perf, live = b["signal"], b["performance"], b["live"]
    year, began = b["through"][:4], when(b["live_start"], False)
    other = "SHORT" if sig["side"] > 0 else "LONG"
    if live:
        f, m = live["fixed"], live["recovery"]
        live_tiles = tuple(tile(f"{name}, live", f'<span class="{tone(round(x["return_pct"], 1))}">{pct(x["return_pct"], 2)}</span>',
                                f'{x["days"]} days since {began}, {x["size_x"]}× size') for name, x in (("Fixed size", f), ("Recovery sizing", m)))
        positions = "".join("<tr>" + td(name) + td(f'{"Long" if x["direction"] > 0 else "Short"} {x["notional_btc"]:.2f} BTC', "l") + td(when(x["opened"], False)) + td(f'{x["entry"]:.6f}') + td(f'{x["mark"]:.6f}')
                            + td(num(x["open_pnl_btc"], 4, True), tone(x["open_pnl_btc"])) + td(f'{x["equity_btc"]:.4f}') + td(f'{x["restore"]:.5f}' if x["restore"] else "–") + "</tr>" for name, x in (("Fixed size", f), ("Recovery sizing", m)))
        accounts = (table(("Account", "Position", "Opened", "Entry", "Mark", "Open P&amp;L, BTC", "Account, BTC", "Back at its high at"), [positions], (1,))
                    + f'<p class="note">Each account started with 1 BTC on {began}. The last column is the ETH/BTC daily close that would put a losing account back at its previous high.</p>')
    else:
        live_tiles = (tile("Live accounts", "Starting", f"{began}, 00:00 UTC, 1 BTC each"),)
        accounts = f"<p>Two fresh 1 BTC accounts, one at fixed size and one with recovery sizing, open {sig['name'].lower()} at normal size on {began} at 00:00 UTC. Their first day appears here once Binance publishes that day’s perpetual prices.</p>"
    tiles = "".join((
        tile("Signal", pill(sig["name"]), f'since {when(sig["since"], False)}, line is {"rising" if sig["rising"] else "falling"}'),
        tile("Size", "0.25 BTC", "of ETH/BTC per 1 BTC of capital"), *live_tiles,
        tile(f"{year} so far", f'<span class="{tone(round(perf["fixed"]["ytd"], 1))}">{pct(perf["fixed"]["ytd"])}</span>', "backtest at fixed size, in BTC")))
    moves = ["<tr>" + td(pct(m["move_pct"], 0)) + td(f'{m["price"]:.5f}') + td(f'{m["days"]} days' if m["days"] and m["days"] > 1 else "1 day" if m["days"] else "not within 60 days") + "</tr>" for m in sig["moves"]]
    level, away = sig["level_7d"], 100 * (sig["level_7d"] / sig["eth_btc"] - 1)
    week = (f'For the signal to turn {other} within a week, ETH/BTC would have to move to about <b>{level:.4f}</b> now ({pct(away, 0)}) and stay there. ' if level > 0 else "")
    periods = "".join("<tr>" + td(label) + signed(perf["fixed"][k], 2) + signed(perf["recovery"][k], 2) + "</tr>"
                      for label, k in (("Month to date", "mtd"), ("Quarter to date", "qtd"), (f"{year} to date", "ytd"), ("Last 12 months", "last_12m"), ("Since January 2019", "all")))
    log = "".join("<tr>" + td(r["day"]) + td(f'{float(r["eth_btc"]):.5f}') + td(num(1e4 * float(r["macd_line"]), 2, True)) + td(r["signal"].capitalize(), "l") + td(r["action"], "l w") + "</tr>" for r in reversed(signals[-60:]))
    days = "".join("<tr>" + td(r["date"]) + td(r["direction"].capitalize(), "l") + td(f'{float(r["eth_btc"]):.6f}') + td(f'{float(r["fixed_btc"]):.4f}') + signed(float(r["fixed_day_pct"]), 2)
                   + td(f'{r["recovery_size_x"]}×') + td(f'{float(r["recovery_btc"]):.4f}') + signed(float(r["recovery_day_pct"]), 2) + "</tr>" for r in reversed(nav[-90:]))
    recent = [t for t in trades if t["account"] == "fixed" and (t["opened"][:4] == year or t["closed"][:4] in (year, ""))]
    est = f'Funding since {when(b["estimated_funding_from"], False)} is estimated from Binance’s premium index and replaced with official rates after month end. ' if b["estimated_funding_from"] else ""
    revised = f'{len(revisions)} recorded values were later revised, mostly for official funding. See the <a href="{BASE}revisions.csv">revision list</a>. ' if revisions else ""
    book = (f'<p class="note">Each day is written once and kept. {revised}{est}</p>' + table(("Day", "Position", "ETH/BTC", "Fixed, BTC", "Day", "Recovery size", "Recovery, BTC", "Day"), [days], (1,), True)
            if nav else f"<p>The first line is written after {began}.</p>")
    body = f"""<h1>{NAME} — what is on now</h1><p class="lede">Signal read at the end of {when(sig["day"], False)}, UTC, ETH/BTC {sig["eth_btc"]:.5f}. Accounts marked through {when(b["through"], False)}. Updated once a day, just after the 00:00 UTC close.</p>
<div class="panel now"><h3>What to do</h3><p>{b["action"]}</p></div><div class="grid">{tiles}</div>
<h2>Live accounts</h2>{accounts}
<h2>What would turn the signal</h2><p>{week}This is how many daily closes it would take if ETH/BTC jumped to each level now and stayed there.</p>
{table(("ETH/BTC move", "Price", "Signal turns " + other.lower() + " after"), moves)}
<h2>Performance</h2>{table(("In BTC, running account from 2019", "Fixed size", "Recovery sizing"), [periods])}
<div class="panel"><div class="chart sm"><canvas id="ytd"></canvas></div><p class="note">Fixed size in {year}, percent in BTC, daily closes. Days before {began} are a backtest.</p></div>
<h2>Signal log</h2>{table(("Daily close", "ETH/BTC", "MACD line ×10⁴", "Signal", "Action"), [log], (3, 4), True)}
<h2>Daily journal of the live accounts</h2>{book}
<h2>Trades in {year}, fixed size</h2>{trades_table(recent)}
<p class="note">Model book, not a live account. Accounts are marked a day behind the signal because Binance publishes perpetual prices the next morning. Downloads: <a href="{BASE}trades.csv">all trades</a>, <a href="{BASE}nav.csv">daily journal</a>, <a href="{BASE}signals.csv">signal log</a>, <a href="/data/ethbtctrend.json">JSON</a>. Generated {when(b["generated_at"])}. Not financial advice.</p>"""
    before = [float(r["fixed_btc"]) for r in equity if r["date"][:4] < year][-1]
    part = [r for r in equity if r["date"][:4] == year]
    data = dict(d=[r["date"] for r in part], v=[round(100 * (float(r["fixed_btc"]) / before - 1), 3) for r in part])
    script = f"const D={json.dumps(data, separators=(',', ':'))};" + """
line('ytd',D.d,[{label:'Fixed size',data:D.v,borderColor:css('--a')}],v=>(v<0?'\\u2212':'')+Math.abs(v).toFixed(1)+'%');"""
    return page(f"{NAME} — what is on now", "status/", body, script)


def card(b, r):
    """Numbers and text for the front page, the strategies page and the desk feed."""
    sig, perf, live = b["signal"], b["performance"]["fixed"], b["live"]
    text = f'{sig["name"].capitalize()} ETH/BTC since {when(sig["since"], False)[:-5]} · now {sig["eth_btc"]:.5f}'
    if sig["turned"]:
        text = f'Turned {sig["name"]} at the {when(sig["day"], False)[:-5]} close · now {sig["eth_btc"]:.5f}'
    if sig["level_7d"] > 0:
        text += " · turns {} after a week {} {:.4f}".format(*(("short", "below") if sig["side"] > 0 else ("long", "above")), sig["level_7d"])
    began = when(b["live_start"], False)[:-5]
    forward = f'live since {began} {pct(live["fixed"]["return_pct"], 2)}' if live else f"live from {began}"
    return dict(ytd=perf["ytd"], year=b["through"][:4], signal=text, as_of=sig["day"], marked=b["through"],
                note=f'In BTC, fixed size · MTD {pct(perf["mtd"])} · {forward} · marked {b["through"]} · ',
                before=r["period"]["2019 – 2022", "fixed"]["return_pct"], after=r["period"]["2023 – now", "fixed"]["return_pct"],
                max_dd=b["stats"]["fixed"]["max_dd_pct"], correlation=r["average"], count=len(r["correlations"]))


def main():
    live = Path("live")
    b = json.loads((live / "state.json").read_text())
    equity, trades, signals, nav, revisions = (rows(live / f"{n}.csv") for n in ("equity", "trades", "signals", "nav", "revisions"))
    r = study()
    root = SITE / "Strategies/ETHBTCTrend"
    (root / "status").mkdir(parents=True, exist_ok=True)
    (root / "index.html").write_text(report(b, equity, trades, rows("results/daily_early_equity.csv"), r))
    (root / "status/index.html").write_text(status(b, equity, trades, signals, nav, revisions))
    (SITE / "card.json").write_text(json.dumps(card(b, r), indent=1, ensure_ascii=False) + "\n")
    return b


if __name__ == "__main__":
    main()
    print((SITE / "card.json").read_text())
