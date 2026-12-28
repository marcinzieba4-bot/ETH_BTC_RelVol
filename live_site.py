"""Render the ETH/BTC Trend pages from live/ and results/. Writes live/site/.

  Strategies/ETHBTCTrend/index.html         what it is, how to use it, results, risks
  Strategies/ETHBTCTrend/status/index.html  position, signal, performance, journal

The backtest numbers come from h4_filter_study.py and h4_filter_audit.py. Run those first when the rule changes.
"""
import csv
import json
from datetime import datetime
from pathlib import Path
from statistics import fmean, median

NAME, BASE = "ETH/BTC Trend", "/Strategies/ETHBTCTrend/"
SUB = "Long, short or flat ETH against BTC · four-hour MACD with EMA300 · results in BTC"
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
        body.append("<tr>" + td(t["opened"][:16].replace("T", " ")) + td(t["side"].capitalize(), "l") + td(f'{float(t["size_btc"]):.2f} BTC') + td(f'{float(t["entry"]):.6f}')
                    + td(t["closed"][:16].replace("T", " ") or "open") + td(f'{float(t["exit"]):.6f}' if t["exit"] else "–") + td(num(net, 4, True), tone(round(net, 4))) + "</tr>")
    return table(("Opened, UTC", "Side", "Size", "Entry", "Closed, UTC", "Exit", "Net, BTC"), body, (1,), tall)


def result(name, *keys):
    """Rows of results/<name>.csv with numbers as floats, optionally keyed."""
    out = []
    for r in rows(f"results/{name}.csv"):
        out.append({})
        for k, v in r.items():
            try:
                out[-1][k] = v if "_" in v else float(v)  # Python reads 2019_2022 as a number
            except ValueError:
                out[-1][k] = v
    return {tuple(r[k] for k in keys): r for r in out} if keys else out


def spread(values):
    return min(values), median(values), max(values)


def study():
    """Everything the pages quote from the research files."""
    tests = result("h4_filter")
    main = {(r["name"], r["window"], int(r["cap"])): r for r in tests if r["cost_bp"] == 3 and r["candles_late"] == 0}
    audit = result("h4_filter_audit", "test", "case", "window", "cap", "cost_bp")
    starts = {(w, cap): [r for k, r in audit.items() if k[0] == "start" and k[2] == w and k[3] == cap] for w in ("since 2023", "2019-2022") for cap in (1, 2, 4)}
    coins = [r for r in result("h4_filter_audit_coins") if r["pair"] != "ETHBTC"]
    correlations = result("h4_filter_correlation")
    return dict(main=main, audit=audit, starts=starts, coins={w: [r for r in coins if r["window"] == w] for w in ("since 2023", "2019-2022")}, ltc=next(r for r in coins if r["pair"] == "LTCBTC" and r["window"] == "since 2023"),
                facts={r["fact"]: r["value"] for r in result("h4_filter_audit_facts")}, luck={(r["about"], r["fact"]): r["value"] for r in result("h4_filter_facts")},
                correlations=correlations, average=fmean(r["martingale"] for r in correlations), portfolio=result("h4_filter_portfolio", "start", "portfolio", "money"), early=rows("results/h4_filter_early.csv"))


def down(x):
    """A drawdown is always a loss, so it needs no color."""
    return td(pct(x))


def by_year(equity):
    """BTC gained each year per 1 BTC the account began with, in percent."""
    out, before = {}, dict(martingale=1., fixed=1.)
    for r in equity:
        out[r["date"][:4]] = {k: float(r[f"{k}_btc"]) for k in before}
    for year, ends in out.items():
        out[year], before = {k: 100 * (ends[k] - before[k]) for k in ends}, ends
    return out


def report(b, equity, trades, r):
    now, M, S, F = b["signal"], r["main"], r["starts"], r["facts"]
    mart, half, fixed, slow = (M[k] for k in (("yours", "since_2023", 4), ("yours", "since_2023", 2), ("yours", "since_2023", 1), ("slow", "since_2023", 4)))
    old, old_half, old_fixed = (M["yours", "2019_2022", k] for k in (4, 2, 1))
    low, mid, high = spread([x["return_pct"] for x in S["since 2023", 4]])
    fixed_low, fixed_mid, fixed_high = spread([x["return_pct"] for x in S["since 2023", 1]])
    deepest = min(x["max_dd_pct"] for w in ("since 2023", "2019-2022") for x in S[w, 4])
    late = {k: r["audit"]["late", k, "since 2023", 4, 3] for k in (30, 120)}
    taker = r["audit"]["taker", 5, "since 2023", 4, 5]
    shuffled = r["luck"]["yours", "shuffled return, median"]
    recent, early = r["coins"]["since 2023"], r["coins"]["2019-2022"]
    tiles = "".join((
        tile("Since 2023, martingale", f'<span class="pos">{pct(mart["return_pct"])}</span>', "January 2023 to 27 December 2026, in BTC"),
        tile("Since 2023, fixed size", f'<span class="pos">{pct(fixed["return_pct"])}</span>', "the same trades, always at 25%"),
        tile("Typical result", pct(mid, 0), f"middle of 24 start times for the candles, from {pct(low, 0)} to {pct(high, 0)}"),
        tile("Largest drawdown", pct(old["max_dd_pct"]), f'martingale, in 2019. {pct(mart["max_dd_pct"])} since 2023'),
        tile("Link to our other strategies", num(r["average"], 2, True), f'average monthly correlation with {len(r["correlations"])} strategies')))
    how = f"""<div class="two"><div class="panel"><h3>Signal</h3><ol>
<li><b>Candles.</b> Four-hour ETH/BTC closes, starting at 00:00 UTC. Two indicators: the signal line of MACD 12/26/9, and EMA300.</li>
<li><b>Long</b> when the signal line is above zero and the close is above EMA300. <b>Short</b> when both are below.</li>
<li><b>Flat</b> whenever they disagree. It is in the market about three quarters of the time.</li>
<li><b>Entry and exit</b> at the next candle’s open. No stop-loss and no take-profit.</li></ol></div>
<div class="panel"><h3>Size</h3><ol>
<li><b>Start</b> with 0.25 BTC of ETH/BTC for each 1 BTC of starting capital.</li>
<li><b>Double after each losing trade:</b> 0.25, 0.50, then 1.00 BTC. It never goes higher.</li>
<li><b>Back to 0.25</b> after a profitable trade. Longs and shorts share the sequence.</li>
<li><b>Fixed size</b> is tracked next to it: the same trades, always 0.25 BTC. It shows what the signal earns without the martingale.</li></ol></div></div>"""
    use = f"""<ul><li><b>Starting now.</b> The signal is {now["name"].lower()}. {"Wait for the next trade and take it" if not now["side"] else f"Open {now['name'].lower()} ETH/BTC"} at 0.25 BTC per 1 BTC set aside, even if a tracked account is at a larger size.</li>
<li><b>Trade at the candle close.</b> Being up to 30 minutes late cost nothing since 2023 ({pct(late[30]["return_pct"])}). Two hours late cut the result to {pct(late[120]["return_pct"])}. The <a href="{BASE}status/">status page</a> is updated a few minutes after each close and shows the prices that would change the signal next.</li>
<li><b>Set aside money that can fall by half.</b> The martingale account fell {abs(old["max_dd_pct"]):.0f}% in early 2019, and up to {abs(deepest):.0f}% with candles that start at other times.</li>
<li><b>For a calmer ride, stop at 0.50 BTC.</b> That made {pct(half["return_pct"])} since 2023. From 2019 to 2022 it cut the largest drawdown from {pct(old["max_dd_pct"], 0)} to {pct(old_half["max_dd_pct"], 0)}.</li>
<li><b>Split orders above about 2 BTC.</b> Within 0.2% of the price, the order book held {F["BTC resting within 0.2%, median"]:.1f} BTC at a typical signal and {F["BTC resting within 0.2%, worst tenth"]:.1f} BTC at a thin one.</li></ul>"""
    checks = "".join("<tr>" + td(a, "l w") + td(x) + td(y) + "</tr>" for a, x, y in (
        ("As published", pct(mart["return_pct"]), pct(fixed["return_pct"])),
        ("Candles rebuilt from raw one-minute prices", *(pct(r["audit"]["minutes", 0, "since 2023", k, 3]["return_pct"]) for k in (4, 1))),
        ("Prices real buyers and sellers got in the first 5 minutes, 5 bp fee", *(pct(r["audit"]["taker", 5, "since 2023", k, 5]["return_pct"]) for k in (4, 1))),
        ("Every trade 30 minutes late", *(pct(r["audit"]["late", 30, "since 2023", k, 3]["return_pct"]) for k in (4, 1))),
        ("Every trade 2 hours late", *(pct(r["audit"]["late", 120, "since 2023", k, 3]["return_pct"]) for k in (4, 1))),
        ("Candles starting at 24 other times: worst", pct(low), pct(fixed_low)), ("Candles starting at 24 other times: middle", pct(mid), pct(fixed_mid)),
        ("Candles starting at 24 other times: best", pct(high), pct(fixed_high)),
        ("The same trades in random order: middle", pct(shuffled), "same"),
        ("Without the best three trades", *(pct(F[f"since 2023 without the best 3, {k}, %"]) for k in ("martingale", "fixed"))))).replace("24 other times", "24 different times")
    years = {**by_year(r["early"]), **by_year(equity)}
    year_rows = ["<tr>" + td(y + (" so far" if y == b["through"][:4] else "")) + signed(v["martingale"]) + signed(v["fixed"]) + "</tr>" for y, v in years.items()]
    caps = "".join("<tr>" + td(name) + signed(x["return_pct"]) + down(x["max_dd_pct"]) + td(f'{x["longest_wait_days"]:,.0f}') + signed(y["return_pct"]) + down(y["max_dd_pct"]) + td(f'{y["longest_wait_days"]:,.0f}') + "</tr>"
                   for name, x, y in (("Up to 1.00 BTC", mart, old), ("Up to 0.50 BTC", half, old_half), ("Fixed 0.25 BTC", fixed, old_fixed)))
    mixes = []
    for start, label in (("2019-01", "2019"), ("2022-01", "2022")):
        for name, title in (("others only", "Other strategies only"), ("with fixed", "plus this one, fixed size"), ("with martingale", "plus this one, martingale"), ("martingale alone", "This one alone, martingale")):
            x = r["portfolio"][start, name, "rebalanced"]
            mixes.append("<tr>" + td(f"Since {label}") + td(title, "l") + td(f'{x["strategies"]:.0f}') + down(x["max_dd_pct"]) + td(f'{x["longest_wait_months"]:.0f} months') + "</tr>")
    alone, part = r["portfolio"]["2019-01", "martingale alone", "rebalanced"], r["portfolio"]["2022-01", "with martingale", "rebalanced"]
    links = "".join("<tr>" + td(x["strategy"]) + td(f'{x["months"]:.0f}') + td(num(x["martingale"], 2, True)) + td(num(x["fixed"], 2, True)) + "</tr>" for x in sorted(r["correlations"], key=lambda x: x["martingale"]))
    lines = legend(("Martingale", "var(--a)"), ("Fixed size", "var(--cash)"))
    body = f"""<h1>{NAME}</h1><p class="lede">Follows four-hour ETH/BTC trends, long or short, and stays flat when its two indicators disagree. The position doubles after a loss, up to a cap. Everything is measured in BTC, so the result does not depend on whether crypto itself rises. <a href="{BASE}status/">What is on now →</a></p>
<div class="grid">{tiles}</div>
<div class="panel now"><h3>The short version</h3><p>The signal makes money without the martingale: {pct(fixed["return_pct"])} since 2023 and {pct(old_fixed["return_pct"])} in the four years before. The martingale raised that to {pct(mart["return_pct"])} since 2023, with some luck: candles that start at midnight did better than most other start times, and the trades came in a lucky order. For four years like these, {pct(shuffled, 0)} to {pct(mid, 0)} is a fairer guess.</p></div>
<h2>How it works</h2>{how}<h2>How to use it</h2>{use}
<h2>Account since 2023</h2><div class="panel">{lines}<div class="chart"><canvas id="eq"></canvas></div><p class="note">1 BTC starting account, 3 bp per fill plus funding. Binance’s ETHBTC perpetual from June 2023. Before that, spot prices with the ETHUSDT minus BTCUSDT funding.</p></div>
<h2>Drawdown since 2023</h2><div class="panel">{lines}<div class="chart sm"><canvas id="dd"></canvas></div><p class="note">Percent below the previous account high, daily closes.</p></div>
<h2>When it was long, short and flat</h2><div class="panel">{legend(("Long ETH/BTC", "var(--a)"), ("Short ETH/BTC", "var(--b)"), ("Flat", "var(--cash)"))}<div class="chart sm"><canvas id="ratio"></canvas></div><p class="note">ETH/BTC price, colored by the position at the end of each day.</p></div>
<h2>Before 2023</h2><div class="two"><div class="panel"><h3>Separate account, 2019 to 2022</h3>{lines}<div class="chart sm"><canvas id="early"></canvas></div><p class="note">{pct(old["return_pct"])} with the martingale, {pct(old_fixed["return_pct"])} at fixed size. From February to June 2019, 28 of 31 trades lost.</p></div><div>{table(("Year", "Martingale", "Fixed size"), year_rows)}</div></div>
<p class="note">Percent of the 1 BTC each account started with. One account runs from 2019 to 2022, the next from 2023.</p>
<h2>How far to let it double</h2>{table(("Largest size per 1 BTC", "Since 2023", "Drawdown", "Longest wait, days", "2019 – 2022", "Drawdown", "Longest wait, days"), [caps])}
<p class="note">The wait is the time to a new account high. A slower version of the same rule, MACD 72/156/54, made {pct(slow["return_pct"])} since 2023 with a {pct(slow["max_dd_pct"], 0)} drawdown.</p>
<h2>How we tried to break it</h2><p>A result this good is often a mistake in the test, so we looked for one with separate data and separate code. We found none. These checks do show that the headline is on the high side.</p>
{table(("Since 2023, in BTC", "Martingale", "Fixed size"), [checks], (0,))}
<ul><li><b>The test does not create profit by itself.</b> On the same price moves in random order, where there is no trend to follow, the rule earned nothing on average. Matching the real result by luck had a {F["random prices since 2023, martingale: chance of the real return, %"]:.0f}% chance since 2023, and {F["random prices since 2019, martingale: chance of the real return, %"]:.2f}% since 2019.</li>
<li><b>The size of the edge is less certain.</b> At fixed size since 2023, luck alone would do as well {F["random prices since 2023, fixed: chance of the real return, %"]:.0f}% of the time.</li>
<li><b>Other coins agree less than they used to.</b> At fixed size the same rule made money on all {len(early)} other pairs from 2019 to 2022, but on {sum(x["fixed_pct"] > 0 for x in recent)} of {len(recent)} since 2023.</li>
<li><b>The martingale can lose everything.</b> On LTC/BTC since 2023, fixed size lost {abs(r["ltc"]["fixed_pct"]):.0f}% and the martingale lost more than the whole account. If ETH/BTC stops trending for long enough, the same can happen here.</li></ul>
<h2>Next to our other strategies</h2><p>It has little link to the others we publish, which makes a bad stretch here easier to bear. Its worst month with the martingale cost {abs(alone["worst_month_effect_pct"]):.0f}% of its own capital. In an eleven-part portfolio, its worst month since 2022 cost {abs(part["worst_month_effect_pct"]):.1f}%.</p>
{table(("Window", "Equal parts, evened out monthly", "Parts", "Largest drawdown", "Longest wait"), mixes, (1,))}
<p class="note">Month-end values. The other series are published backtests, most of them chosen with hindsight.</p>
{table(("Monthly correlation with", "Months", "Martingale", "Fixed size"), [links])}
<h2>What to keep in mind</h2><ul>
<li><b>Few trades carry it.</b> {mart["win_pct"]:.0f}% of {mart["trades"]:.0f} trades since 2023 made money. All the profit came at the 1.00 BTC size. The two smaller sizes together lost {num(abs(r["luck"]["yours", "trades at 25%: BTC"] + r["luck"]["yours", "trades at 50%: BTC"]), 2)} BTC.</li>
<li><b>Only days from 29 December 2026 are a real test.</b> The rule was chosen on 28 December 2026, after seeing everything before it.</li>
<li><b>The fee is a discounted one.</b> The page assumes 3 bp per fill. At 5 bp, and at the prices traders really got, the martingale made {pct(taker["return_pct"])}.</li>
<li><b>It is a BTC result.</b> A falling bitcoin price can still leave you with fewer dollars. Liquidation is not modeled.</li></ul>
<h2>What changed on 28 December 2026</h2><p>This page first showed a slow four-hour version, withdrawn because it lost money at fixed size before 2023. It then showed a daily MACD rule for a few hours. This rule replaced it because it earned more at fixed size both before and after 2023. No live account had started. The daily study is <a href="https://github.com/marcinzieba4-bot/ETH_BTC_RelVol/blob/claude/eager-shannon-r54l9x/DAILY.md">still available</a>, and so is the first version’s journal: <a href="{BASE}h4/nav.csv">days</a>, <a href="{BASE}h4/signals.csv">signals</a>, <a href="{BASE}h4/trades.csv">trades</a>.</p>
<h2>All trades since 2023, martingale</h2>{trades_table([t for t in trades if t["account"] == "martingale"])}
<p class="note">Model book, not a live account. Prices: Binance, through {when(b["through"], False)}. Downloads: <a href="{BASE}trades.csv">trades of all accounts</a>, <a href="{BASE}nav.csv">daily journal</a>, <a href="{BASE}signals.csv">signal log</a>. <a href="https://github.com/marcinzieba4-bot/ETH_BTC_RelVol/blob/claude/eager-shannon-r54l9x/H4_FILTER.md">Full study and audit</a>. Not financial advice.</p>"""
    weekly = r["early"][::7]
    data = dict(d=[x["date"] for x in equity], m=[float(x["martingale_btc"]) for x in equity], f=[float(x["fixed_btc"]) for x in equity], x=[float(x["eth_btc"]) for x in equity], s=[int(x["side"]) for x in equity],
                ed=[x["date"] for x in weekly], em=[float(x["martingale_btc"]) for x in weekly], ef=[float(x["fixed_btc"]) for x in weekly])
    for source, target in (("f", "df"), ("m", "dm")):
        peak, data[target] = 1., []
        for v in data[source]:
            peak = max(peak, v)
            data[target].append(round(100 * (v / peak - 1), 2))
    script = f"const D={json.dumps(data, separators=(',', ':'))};" + """
const A=css('--a'),B=css('--b'),G=css('--cash'),btc=v=>v.toFixed(2)+' BTC',pc=v=>(v<0?'\\u2212':'')+Math.abs(v).toFixed(1)+'%';
const two=(m,f)=>[{label:'Martingale',data:m,borderColor:A},{label:'Fixed size',data:f,borderColor:G,borderWidth:1.5}],col=s=>s>0?A:s<0?B:G,nm=s=>s>0?' · long':s<0?' · short':' · flat';
line('eq',D.d,two(D.m,D.f),btc);line('dd',D.d,two(D.dm,D.df),pc);line('early',D.ed,two(D.em,D.ef),btc);
line('ratio',D.d,[{label:'ETH/BTC',data:D.x,borderColor:A,segment:{borderColor:c=>col(D.s[c.p1DataIndex])}}],v=>v.toFixed(3),{tip:c=>'ETH/BTC '+c.parsed.y.toFixed(5)+nm(D.s[c.dataIndex])});"""
    return page(NAME, "", body, script)


def status(b, equity, trades, signals, nav, revisions):
    sig, perf, now, live = b["signal"], b["performance"], b["now"], b["live"]
    year, began, through = b["through"][:4], when(b["live_start"], False), when(b["through"], False)
    both = (("Martingale", "martingale"), ("Fixed size", "fixed"))
    if now:
        size = "–" if not sig["side"] else f'{now["martingale"]["size_btc"]:.2f} BTC'
        live_tiles = (tile("Size, martingale", size, f'next trade {now["martingale"]["next_btc"]:.2f} BTC' if not sig["side"] else "per 1 BTC of starting capital"),
                      *(tile(f"{name}, live", f'<span class="{tone(round(now[k]["return_pct"], 2))}">{pct(now[k]["return_pct"], 2)}</span>', f"since {began}, in BTC") for name, k in both))
        positions = "".join("<tr>" + td(name) + td(f'{"Long" if x["side"] > 0 else "Short"} {x["size_btc"]:.2f} BTC' if x["side"] else "Flat", "l") + td(when(x["opened"]) if x["opened"] else "–") + td(f'{x["entry"]:.6f}' if x["entry"] else "–")
                            + td(num(x["open_pnl_btc"], 4, True), tone(round(x["open_pnl_btc"], 4))) + td(f'{x["equity_btc"]:.4f}') + td(f'{x["losses"]}') + td(f'{x["next_btc"]:.2f} BTC' if not x["side"] else "after this one") + "</tr>" for name, x in ((n, now[k]) for n, k in both))
        accounts = (table(("Account", "Position", "Opened", "Entry", "Open P&amp;L, BTC", "Account, BTC", "Losses in a row", "Next trade"), [positions], (1,))
                    + f'<p class="note">Each account started with 1 BTC on {began}. Candles after {through} use spot prices until Binance publishes the perpetual’s prices the next morning. The journal below uses only the perpetual.</p>')
    else:
        live_tiles = (tile("First trade", "0.25 BTC", "per 1 BTC of starting capital"), tile("Live accounts", "Starting", f"{began}, 00:00 UTC, 1 BTC each"))
        accounts = f"<p>Two fresh 1 BTC accounts, one with the martingale and one at fixed size, start on {began} at 00:00 UTC. If the signal is flat then, they wait for the next trade.</p>"
    line_way = "rising" if sig["rising"] else "falling"
    tiles = "".join((tile("Signal", pill(sig["name"]), f'since {when(sig["since"])}'), *live_tiles,
                     tile(f"{year} so far", f'<span class="{tone(round(perf["martingale"]["ytd"], 1))}">{pct(perf["martingale"]["ytd"])}</span>', f'backtest, martingale. Fixed size {pct(perf["fixed"]["ytd"])}')))
    price = sig["eth_btc"]
    held = {4: "At the next close", 12: "12 hours", 24: "1 day", 72: "3 days", 168: "7 days"}
    level = lambda x: td(f"{x:.5f} ({pct(100 * (x / price - 1))})") if .5 < x / price < 2 else td("out of reach")  # noqa: E731
    moves = ["<tr>" + td(held[x["hours"]]) + level(x["long_above"]) + level(x["short_below"]) + "</tr>" for x in sig["if_held"]]
    periods = "".join("<tr>" + td(label) + signed(perf["martingale"][k], 2) + signed(perf["fixed"][k], 2) + "</tr>"
                      for label, k in (("Month to date", "mtd"), ("Quarter to date", "qtd"), (f"{year} to date", "ytd"), ("Last 12 months", "last_12m"), ("Since January 2023", "all")))
    log = "".join("<tr>" + td(r["candle_close"][:16].replace("T", " ")) + td(f'{float(r["eth_btc"]):.5f}') + td(num(1e4 * float(r["signal_line"]), 2, True)) + td(f'{float(r["ema300"]):.5f}') + td(r["signal"].capitalize(), "l") + td(r["action"], "l w") + "</tr>" for r in reversed(signals[-90:]))
    days = "".join("<tr>" + td(r["date"]) + td(r["position"].capitalize(), "l") + td(f'{float(r["martingale_size_btc"]):.2f}') + td(f'{float(r["eth_btc"]):.6f}') + td(f'{float(r["martingale_btc"]):.4f}') + signed(float(r["martingale_day_pct"]), 2)
                   + td(f'{float(r["fixed_btc"]):.4f}') + signed(float(r["fixed_day_pct"]), 2) + "</tr>" for r in reversed(nav[-90:]))
    recent = [t for t in trades if t["account"] == "martingale" and (t["opened"][:4] == year or t["closed"][:4] in (year, ""))]
    est = f'Funding since {when(b["estimated_funding_from"], False)} is estimated from Binance’s premium index and replaced with official rates after month end. ' if b["estimated_funding_from"] else ""
    revised = f'{len(revisions)} recorded values were later revised, mostly for official funding. See the <a href="{BASE}revisions.csv">revision list</a>. ' if revisions else ""
    book = (f'<p class="note">Each day is written once and kept. {revised}{est}</p>' + table(("Day", "Position at the end", "Size, BTC", "ETH/BTC", "Martingale, BTC", "Day", "Fixed, BTC", "Day"), [days], (1,), True)
            if nav else f"<p>The first line is written after {began}.</p>")
    body = f"""<h1>{NAME} — what is on now</h1><p class="lede">Signal at the {when(sig["candle_close"])} close, ETH/BTC {price:.5f}. Updated every four hours, a few minutes after each candle closes.</p>
<div class="panel now"><h3>What to do</h3><p>{b["action"]}</p></div><div class="grid">{tiles}</div>
<h2>Live accounts</h2>{accounts}
<h2>What would change the signal</h2><p>The MACD signal line is {"above" if sig["signal_line"] > 0 else "below"} zero and {line_way}. The price is {"above" if price > sig["ema300"] else "below"} EMA300, which is at {sig["ema300"]:.5f}. If ETH/BTC moved to a new price now and stayed there, this is where it would have to be.</p>
{table(("Held for", "Long above", "Short below"), moves)}<p class="note">Flat between the two prices.</p>
<h2>Performance</h2>{table(("In BTC, account running since 2023", "Martingale", "Fixed size"), [periods])}<p class="note">Percent of the 1 BTC the account started with, through {through}.</p>
<div class="panel">{legend(("Martingale", "var(--a)"), ("Fixed size", "var(--cash)"))}<div class="chart sm"><canvas id="ytd"></canvas></div><p class="note">{year}, percent of starting capital, daily closes. Days before {began} are a backtest.</p></div>
<h2>Signal log</h2>{table(("Candle close, UTC", "ETH/BTC", "Signal line ×10⁴", "EMA300", "Signal", "Action"), [log], (4, 5), True)}
<h2>Daily journal of the live accounts</h2>{book}
<h2>Trades in {year}, martingale</h2>{trades_table(recent)}
<p class="note">Model book, not a live account. Downloads: <a href="{BASE}trades.csv">all trades</a>, <a href="{BASE}nav.csv">daily journal</a>, <a href="{BASE}signals.csv">signal log</a>, <a href="/data/ethbtctrend.json">JSON</a>. Generated {when(b["generated_at"])}. Not financial advice.</p>"""
    part = [r for r in equity if r["date"][:4] == year]
    first = {k: [float(r[f"{k}_btc"]) for r in equity if r["date"][:4] < year][-1] for _, k in both}
    data = dict(d=[r["date"] for r in part], **{k[0]: [round(100 * (float(r[f"{k}_btc"]) - first[k]), 3) for r in part] for _, k in both})
    script = f"const D={json.dumps(data, separators=(',', ':'))};" + """
line('ytd',D.d,[{label:'Martingale',data:D.m,borderColor:css('--a')},{label:'Fixed size',data:D.f,borderColor:css('--cash'),borderWidth:1.5}],v=>(v<0?'\\u2212':'')+Math.abs(v).toFixed(1)+'%');"""
    return page(f"{NAME} — what is on now", "status/", body, script)


def card(b, r):
    """Numbers and text for the front page, the strategies page and the desk feed."""
    sig, perf, now = b["signal"], b["performance"], b["now"]
    clock = f'{when(sig["candle_close"])[:-4].replace(" " + sig["candle_close"][:4], "")} UTC'
    size = f' {now["martingale"]["size_btc"]:.2f} BTC' if now and sig["side"] else ""
    text = f'{sig["name"].capitalize()}{" ETH/BTC" if sig["side"] else ""}{size} since {when(sig["since"], False)[:-5]} · now {sig["eth_btc"]:.5f}'
    if sig["turned"]:
        text = f'Turned {sig["name"]}{size} at the {clock} close · now {sig["eth_btc"]:.5f}'
    if not sig["side"]:
        text += f' · short below {sig["short_below"]:.4f}' if sig["signal_line"] < 0 else f' · long above {sig["long_above"]:.4f}'
    began = when(b["live_start"], False)[:-5]
    forward = f'live since {began} {pct(now["martingale"]["return_pct"], 2)}' if now else f"live from {began}"
    M = r["main"]
    return dict(ytd=perf["martingale"]["ytd"], year=b["through"][:4], signal=text, as_of=sig["candle_close"][:10], marked=b["through"],
                note=f'In BTC, martingale · fixed size {pct(perf["fixed"]["ytd"])} · {forward} · marked {b["through"]} · ',
                martingale=M["yours", "since_2023", 4]["return_pct"], fixed=M["yours", "since_2023", 1]["return_pct"], before=M["yours", "2019_2022", 1]["return_pct"],
                typical=median(x["return_pct"] for x in r["starts"]["since 2023", 4]), max_dd=M["yours", "2019_2022", 4]["max_dd_pct"], correlation=r["average"], count=len(r["correlations"]))


def main():
    live = Path("live")
    b = json.loads((live / "state.json").read_text())
    equity, trades, signals, nav, revisions = (rows(live / f"{n}.csv") for n in ("equity", "trades", "signals", "nav", "revisions"))
    r = study()
    root = SITE / "Strategies/ETHBTCTrend"
    (root / "status").mkdir(parents=True, exist_ok=True)
    (root / "index.html").write_text(report(b, equity, trades, r))
    (root / "status/index.html").write_text(status(b, equity, trades, signals, nav, revisions))
    (SITE / "card.json").write_text(json.dumps(card(b, r), indent=1, ensure_ascii=False) + "\n")
    return b


if __name__ == "__main__":
    main()
    print((SITE / "card.json").read_text())
