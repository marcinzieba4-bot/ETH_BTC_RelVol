"""Render the ETH/BTC Trend pages from live/ and results/. Writes live/site/.

  Strategies/ETHBTCTrend/index.html         what it is, how to use it, results, risks
  Strategies/ETHBTCTrend/status/index.html  position, signal, performance, journal
"""
import csv
import json
from datetime import datetime
from pathlib import Path

NAME, BASE = "ETH/BTC Trend", "/Strategies/ETHBTCTrend/"
SUB = "Long or short ETH against BTC · slow 4-hour MACD · results in BTC"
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
    return ((MINUS if x < 0 else "+" if sign else "") + f"{abs(x):.{digits}f}")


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
        body.append("<tr>" + td(t["opened"][:16].replace("T", " ")) + td(t["side"].capitalize(), "l") + td(f'{float(t["size_x"]):.0f}×')
                    + td(f'{float(t["entry"]):.6f}') + td(t["closed"][:16].replace("T", " ") or "open") + td(f'{float(t["exit"]):.6f}' if t["exit"] else "–")
                    + td(t["why_out"], "l") + td(num(net, 4, True), tone(net)) + "</tr>")
    return table(("Opened (UTC)", "Side", "Size", "Entry", "Closed (UTC)", "Exit", "Why it closed", "Net, BTC"), body, (1, 6), tall)


def report(b, equity, trades, early, early_curve):
    s, f, sig, pos = b["stats"], b["fixed_stats"], b["signal"], b["position"]
    pub, fix = (next(r for r in early if r["rule"] == k) for k in ("published", "fixed"))
    e = {k: float(v) for k, v in pub.items() if k.endswith(("pct", "calmar", "days"))}
    ef = {k: float(v) for k, v in fix.items() if k.endswith(("pct", "calmar", "days"))}
    starts = [r for r in rows("results/high_summary.csv") if r["exit_rule"] == "high" and r["model"] == "double2" and r["cost_bp"] == "3"]
    by = {r["horizon_months"]: r for r in starts}
    dear = next(r for r in rows("results/high_full.csv") if (r["fill"], r["exit_rule"], r["cost_bp"], r["model"]) == ("touch", "high", "10", "double2"))
    wins = 100 * s["wins"] / s["trades"]
    tiles = "".join((
        tile("Per year since June 2023", pct(s["cagr_pct"]), f'{pct(s["return_pct"])} in total, in BTC'),
        tile("Largest drawdown", pct(s["max_dd_pct"]), "from the previous high, 4-hour closes"),
        tile("Longest wait for a new high", f'{s["longest_below_high_days"]:.0f} days', f'now {pct(b["stats"]["drawdown_now_pct"])} from the high'),
        tile("Earlier test, 2019 – May 2023", f'<span class="neg">{pct(e["return_pct"])}</span>', f'drawdown {pct(e["max_dd_pct"])}, spot prices'),
        tile("Since rules were fixed", f'<span class="{tone(round(b["performance"]["forward"], 1))}">{pct(b["performance"]["forward"])}</span>', f'{b["forward_days"]} days from 18 Dec 2026')))
    how = f'''<div class="two"><div class="panel"><h3>Direction</h3><ol>
<li><b>Signal.</b> Take ETH/BTC four-hour spot closes. Compute EMA(72) minus EMA(156), then smooth it with EMA(54). This is a MACD signal line stretched to roughly the pace of the daily one.</li>
<li><b>Above zero:</b> long ETH/BTC. <b>Below zero:</b> short. The line crosses zero about eight times a year.</li>
<li><b>Entry.</b> Trade the ETHBTC perpetual at the next four-hour open after the cross. The old position closes and the new one opens at the same time.</li></ol></div>
<div class="panel"><h3>Size and early exit</h3><ol>
<li><b>Normal size</b> is 0.25 BTC of ETH/BTC for each 1 BTC of starting capital.</li>
<li><b>After a loss</b> the next trade is 0.50 BTC. It never goes higher.</li>
<li><b>Recovery order.</b> While the size is doubled, a take-profit order sits where the account would be back at its previous high after all fees and funding.</li>
<li><b>When it fills,</b> the whole position closes and reopens at normal size in the same direction. If the signal turns first, the position flips and stays doubled until the high is restored.</li></ol></div></div>'''
    doubled = pos["size_x"] > 1
    start_now = (f'The model is at normal size today, so a new account can take the same position: {sig["name"].lower()} 0.25 BTC per 1 BTC of capital.'
                 if not doubled and pos["direction"] == sig["side"] else
                 f'Do not copy the doubled position. It exists to win back an old loss that a new account never had. Start {sig["name"].lower()} at normal size, 0.25 BTC per 1 BTC of capital.')
    use = f'''<ul><li><b>Starting now.</b> {start_now}</li>
<li><b>Set two alerts:</b> the signal line crossing zero, and the recovery order when one is active. Both are on the <a href="{BASE}status/">status page</a> every day. Between them there is nothing to do.</li>
<li><b>Plan for the bad case.</b> The largest drawdown was {pct(e["max_dd_pct"], 0)} in the earlier test. If you could not sit through that in BTC terms, use less than 0.25.</li>
<li><b>Keep the doubling small.</b> Raising the cap to 4× earned more in total but took the drawdown to about {MINUS}23%, for a slightly lower return per unit of drawdown.</li>
<li><b>No Binance futures?</b> Going long an ETH perpetual and short a BTC perpetual for equal dollars (or the reverse) follows the same ratio. That pays two fees and two funding rates, and was not tested here.</li>
<li><b>Skip trading it through monthly options.</b> <a href="https://github.com/marcinzieba4-bot/ETH_BTC_RelVol/blob/main/WINGS.md">Call spreads on the same signal</a> lost 29% over 90 monthly expiries.</li></ul>'''
    stats = []
    for label, key, digits, kind in (("Return per year", "cagr_pct", 1, "p"), ("Total return", "return_pct", 1, "p"), ("Largest drawdown", "max_dd_pct", 1, "p"),
                                     ("Return per year ÷ largest drawdown", "calmar", 2, "n"), ("Longest wait for a new high", "longest_below_high_days", 0, "d")):
        show = dict(p=lambda v, d=digits: pct(v, d), n=lambda v, d=digits: num(v, d), d=lambda v: f"{v:.0f} days")[kind]
        stats.append(f"<tr>{td(label)}{td('<b>' + show(s[key]) + '</b>')}{td(show(f[key]))}{td('<b>' + show(e[key]) + '</b>')}{td(show(ef[key]))}</tr>")
    years = sorted(b["months"], key=int)
    heat = []
    for y in years:
        cells, total = [], 1.
        for m in range(1, 13):
            v = b["months"][y].get(str(m)) if isinstance(b["months"][y], dict) else None
            if v is None:
                cells.append(td("–"))
                continue
            total *= 1 + v / 100
            alpha = min(abs(v) / 12, 1) * .4
            cells.append(f'<td style="background:rgba({"0,138,23" if v >= 0 else "217,47,48"},{alpha:.2f})">{pct(v)}</td>')
        heat.append(f"<tr>{td(y)}{''.join(cells)}{td('<b>' + pct(100 * (total - 1)) + '</b>')}</tr>")
    start_rows = []
    for m, label in (("36", "3 years"), ("24", "2 years"), ("12", "1 year")):
        r = by[m]
        start_rows.append("<tr>" + td(label) + td(r["starts"]) + td(num(float(r["median_calmar"]), 2)) + td(num(float(r["worst_calmar"]), 2))
                          + td(pct(float(r["worst_dd_pct"]))) + td(f'{r["negative"]} of {r["starts"]}') + "</tr>")
    body = f'''<h1>{NAME}</h1><p class="lede">Holds ETH against BTC when the slow trend is up and shorts it when the trend is down. After a loss it doubles once, then goes back to normal size as soon as the account is back at its previous high. Everything is measured in BTC, so the result does not depend on whether crypto itself rises. <a href="{BASE}status/">What is on now →</a></p>
<div class="grid">{tiles}</div>
<div class="panel now"><h3>The short version</h3><p>It has worked since June 2023. From January 2019 to May 2023 the same rule lost {abs(e["return_pct"]):.0f}% and fell {abs(e["max_dd_pct"]):.0f}% from its high. Treat it as a small, tracked position until the live record is longer.</p></div>
<h2>How it works</h2>{how}<h2>How to use it</h2>{use}
<h2>Account since June 2023</h2><div class="panel">{legend(("Published rule", "var(--a)"), ("Same signal, always 0.25 BTC, no recovery order", "var(--cash)"))}<div class="chart"><canvas id="eq"></canvas></div><p class="note">1 BTC starting account, daily closes. Binance ETHBTC perpetual with funding and 3 bp per fill. The gap between the lines is what the doubling and recovery order added.</p></div>
<h2>When it was long and short</h2><div class="panel">{legend(("Long ETH/BTC", "var(--a)"), ("Short ETH/BTC", "var(--b)"))}<div class="chart sm"><canvas id="ratio"></canvas></div><p class="note">ETH/BTC price, colored by the position held that day.</p></div>
<h2>Drawdown</h2><div class="panel"><div class="chart sm"><canvas id="dd"></canvas></div><p class="note">Percent below the previous account high.</p></div>
<h2>Before June 2023</h2><p>The perpetual did not exist yet, so this uses spot prices and charges shorts 5% a year to borrow. The rule was not chosen on this period. It lost {abs(e["return_pct"]):.1f}% over four years and five months, after being well ahead in 2021 and 2022.</p>
<div class="panel">{legend(("Published rule", "var(--a)"), ("Same signal, always 0.25 BTC, no recovery order", "var(--cash)"))}<div class="chart sm"><canvas id="early"></canvas></div><p class="note">1 BTC starting account, weekly points, January 2019 to May 2023.</p></div>
<h2>Results in numbers</h2>{table(("In BTC", "Published, since Jun 2023", "Fixed size", "Published, 2019 – May 2023", "Fixed size"), stats)}
<h2>Monthly returns</h2>{table(("Year", *MONTHS, "Year"), heat)}
<h2>Does the start date matter?</h2><p>A new account was started every day from June 2023 and run for one, two or three years. Three-year runs never lost money, but they share most of the same history. One-year runs often did.</p>
{table(("Length", "Accounts", "Median return ÷ drawdown", "Worst", "Worst drawdown", "Lost money"), start_rows)}
<h2>What to keep in mind</h2><ul>
<li><b>Two trends made almost all the profit.</b> The best two of {s["trends"]} earned {num(s["top_two_trends_btc"], 3)} BTC. All the others together earned {num(s["rest_btc"], 3)}. Missing one good entry can cost a year.</li>
<li><b>Most trades lose.</b> {wins:.0f}% of closed trades made money.</li>
<li><b>The doubling is a capped martingale.</b> It shortens recoveries when a trend follows and deepens losses when it does not. The recovery order also cuts winning trends back to normal size.</li>
<li><b>The rule was chosen after seeing 2023 – 2026.</b> It was picked from dozens of variants on 18 December 2026. Only the days since then are a real test.</li>
<li><b>Costs are modest.</b> At 10 bp per fill instead of 3, the total to 17 December falls from +32.6% to {pct(float(dear["return_pct"]))}. Liquidation, order queues and thin books are not modeled.</li>
<li><b>It is a BTC result.</b> A falling bitcoin price can still leave you with fewer dollars.</li></ul>
<h2>All trades</h2>{trades_table(trades)}
<p class="note">Model book, not a live account. Prices: Binance spot and ETHBTC perpetual through {when(b["through"], False)}. Downloads: <a href="{BASE}trades.csv">trades</a>, <a href="{BASE}nav.csv">daily journal</a>, <a href="{BASE}signals.csv">signal log</a>. Research and code: <a href="https://github.com/marcinzieba4-bot/ETH_BTC_RelVol">ETH_BTC_RelVol</a>. Not financial advice.</p>'''
    peak, dd = 1., []
    for r in equity:
        v = float(r["equity_btc"])
        peak = max(peak, v)
        dd.append(round(100 * (v / peak - 1), 2))
    data = dict(d=[r["date"] for r in equity], e=[float(r["equity_btc"]) for r in equity], f=[float(r["fixed_btc"]) for r in equity],
                x=[float(r["eth_btc"]) for r in equity], s=[int(r["side"]) for r in equity], dd=dd,
                ed=[r["date"] for r in early_curve], ee=[float(r["equity_btc"]) for r in early_curve], ef=[float(r["fixed_btc"]) for r in early_curve])
    script = f"const D={json.dumps(data, separators=(',', ':'))};" + '''
const A=css('--a'),B=css('--b'),G=css('--cash'),btc=v=>v.toFixed(2)+' BTC',pc=v=>(v<0?'\\u2212':'')+Math.abs(v).toFixed(1)+'%';
line('eq',D.d,[{label:'Published rule',data:D.e,borderColor:A},{label:'Fixed size',data:D.f,borderColor:G,borderWidth:1.5}],btc);
line('ratio',D.d,[{label:'ETH/BTC',data:D.x,borderColor:A,segment:{borderColor:c=>D.s[c.p1DataIndex]>0?A:B}}],v=>v.toFixed(3),{tip:c=>'ETH/BTC '+c.parsed.y.toFixed(5)+(D.s[c.dataIndex]>0?' · long':' · short')});
line('dd',D.d,[{label:'Below the high',data:D.dd,borderColor:A,fill:'origin',backgroundColor:'rgba(37,125,224,.10)'}],pc);
line('early',D.ed,[{label:'Published rule',data:D.ee,borderColor:A},{label:'Fixed size',data:D.ef,borderColor:G,borderWidth:1.5}],btc);'''
    return page(NAME, "", body, script)


def status(b, equity, trades, signals, nav, revisions):
    p, sig, perf, fx = b["position"], b["signal"], b["performance"], b["fixed_performance"]
    year = b["through"][:4]
    side = {1: "LONG", -1: "SHORT", 0: "FLAT"}[p["direction"]]
    size = "double size" if p["size_x"] > 1 else "normal size"
    tiles = "".join((
        tile("Signal", pill(sig["name"]), f'since {when(sig["since"], False)}, line is {"rising" if sig["rising"] else "falling"}'),
        tile("Model position", pill(side, f' · {p["size_x"]:.0f}×'), f'{p["eth"]:.2f} ETH ({p["notional_btc"]:.2f} BTC) per 1 BTC, {size}' if p["direction"] else "no position"),
        tile("Recovery order", f'{p["target"]:.6f}' if p["target"] else "none", f'restores the {p["recovery_high"]:.4f} BTC high' if p["target"] else "account is not recovering a loss"),
        tile("Since 18 Dec 2026", f'<span class="{tone(round(perf["forward"], 1))}">{pct(perf["forward"])}</span>', f'{b["forward_days"]} days since the rules were fixed'),
        tile(f"{year} so far", f'<span class="{tone(round(perf["ytd"], 1))}">{pct(perf["ytd"])}</span>', f'in BTC, model account {b["equity_btc"]:.4f} BTC')))
    other = "SHORT" if sig["side"] > 0 else "LONG"
    moves = []
    for m in sig["moves"]:
        moves.append("<tr>" + td(pct(m["move_pct"], 0)) + td(f'{m["price"]:.5f}') + td(f'about {m["days"]:.0f} days' if m["days"] else "not within 60 days") + "</tr>")
    level, away = sig["level_7d"], 100 * (sig["level_7d"] / sig["eth_btc"] - 1)
    week = (f'For the signal to turn {other} within a week, ETH/BTC would have to move to about <b>{level:.4f}</b> now ({pct(away, 0)}) and stay there. '
            if level > 0 else "")
    position = "<tr>" + (td(f'{side.capitalize()} ETH/BTC') + td(when(p["opened"])) + td(f'{p["entry"]:.6f}') + td(f'{p["mark"]:.6f}') + td(f'{p["size_x"]:.0f}×')
                         + td(num(p["open_pnl_btc"], 4, True), tone(p["open_pnl_btc"])) if p["direction"] else td("Flat") + td("–") * 5) + "</tr>"
    periods = "".join("<tr>" + td(label) + "<td class='%s'><b>%s</b></td>" % (tone(round(perf[k], 2)), pct(perf[k], 2)) + signed(fx[k], 2) + "</tr>"
                      for label, k in (("Month to date", "mtd"), ("Quarter to date", "qtd"), (f"{year} to date", "ytd"), ("Last 12 months", "last_12m"),
                                       ("Since rules were fixed, 18 Dec 2026", "forward"), ("Since June 2023", "all")))
    log = "".join("<tr>" + td(r["bar_close"][:16].replace("T", " ")) + td(f'{float(r["eth_btc"]):.5f}') + td(num(1e4 * float(r["signal_line"]), 2, True)) + td(r["signal"].capitalize(), "l")
                  + td(f'{r["book_position"].capitalize()} {float(r["size_x"]):.0f}×', "l") + td(r["target"] or "–") + td(r["action"], "l w") + "</tr>" for r in reversed(signals[-60:]))
    days = "".join("<tr>" + td(r["date"]) + td(f'{r["direction"].capitalize()} {float(r["size_x"]):.0f}×', "l") + td(f'{float(r["eth_btc"]):.6f}') + td(f'{float(r["equity_btc"]):.4f}')
                   + signed(float(r["day_pct"]), 2) + signed(float(r["forward_pct"]), 2) + "</tr>" for r in reversed(nav[-90:]))
    recent = [t for t in trades if t["opened"][:4] == year or t["closed"][:4] in (year, "")]
    est = f'Funding since {when(b["estimated_funding_from"], False)} is estimated from Binance’s premium index and replaced with official rates after month end. ' if b["estimated_funding_from"] else ""
    revised = f'{len(revisions)} recorded days were later revised, mostly for official funding. See the <a href="{BASE}revisions.csv">revision list</a>. ' if revisions else "No recorded day has been revised. "
    body = f'''<h1>{NAME} — what is on now</h1><p class="lede">Signal read at the {when(sig["bar_close"])} close, ETH/BTC {sig["eth_btc"]:.5f}. Model book marked through {when(b["through"], False)}. Updated once a day.</p>
<div class="panel now"><h3>What to do</h3><p>{b["action"]}</p></div><div class="grid">{tiles}</div>
<h2>Open position</h2>{table(("Position", "Opened", "Entry", "Mark", "Size", "Open P&amp;L, BTC"), [position])}
<h2>What would turn the signal</h2><p>{week}The signal is slow on purpose. This is how long it would take if ETH/BTC jumped to each level now and stayed there.</p>
{table(("ETH/BTC move", "Price", "Signal turns " + other.lower() + " after"), moves)}
<h2>Performance</h2>{table(("In BTC", "Published rule", "Fixed size, no recovery order"), [periods])}
<div class="panel"><div class="chart sm"><canvas id="ytd"></canvas></div><p class="note">Model account in {year}, percent in BTC, daily closes.</p></div>
<h2>Signal log</h2>{table(("Bar close (UTC)", "ETH/BTC", "Signal line ×10⁴", "Signal", "Book", "Order", "Action"), [log], (3, 4, 6), True)}
<h2>Daily journal</h2><p class="note">Each day is written once and kept. Days up to 27 December 2026 were filled in when the page was published. {revised}{est}</p>
{table(("Day", "Position", "ETH/BTC", "Account, BTC", "Day", "Since 18 Dec"), [days], (1,), True)}
<h2>Trades in {year}</h2>{trades_table(recent)}
<p class="note">Model book, not a live account. Downloads: <a href="{BASE}trades.csv">all trades</a>, <a href="{BASE}nav.csv">daily journal</a>, <a href="{BASE}signals.csv">signal log</a>, <a href="/data/ethbtctrend.json">JSON</a>. Generated {when(b["generated_at"])}. Not financial advice.</p>'''
    before = [float(r["equity_btc"]) for r in equity if r["date"][:4] < year][-1]
    part = [r for r in equity if r["date"][:4] == year]
    data = dict(d=[r["date"] for r in part], v=[round(100 * (float(r["equity_btc"]) / before - 1), 3) for r in part])
    script = f"const D={json.dumps(data, separators=(',', ':'))};" + '''
line('ytd',D.d,[{label:'Model account',data:D.v,borderColor:css('--a')}],v=>(v<0?'\\u2212':'')+Math.abs(v).toFixed(1)+'%');'''
    return page(f"{NAME} — what is on now", "status/", body, script)


def card(b, early):
    """Numbers and text for the front page, the strategies page and the desk feed."""
    p, sig, perf = b["position"], b["signal"], b["performance"]
    side = {1: "Long", -1: "Short", 0: "Flat"}[p["direction"]]
    if p["direction"] != sig["side"]:
        text = f'Signal turned {sig["name"]} · book still {side.lower()}, flips at the next 4-hour open'
    else:
        text = f'{side} ETH/BTC {p["size_x"]:.0f}× from {p["entry"]:.5f} · now {sig["eth_btc"]:.5f}'
        text += f' · recovery exit {p["target"]:.5f}' if p["target"] else " · normal size"
        if sig["level_7d"] > 0:
            text += " · turns {} after a week {} {:.4f}".format(*(("short", "below") if sig["side"] > 0 else ("long", "above")), sig["level_7d"])
    e = next(r for r in early if r["rule"] == "published")
    return dict(ytd=perf["ytd"], year=b["through"][:4], signal=text, as_of=sig["bar_close"], marked=b["through"],
                note=f'In BTC · MTD {pct(perf["mtd"])} · since 18 Dec {pct(perf["forward"])} · marked {b["through"]} · ',
                per_year=b["stats"]["cagr_pct"], calmar=b["stats"]["calmar"], max_dd=b["stats"]["max_dd_pct"], early=float(e["return_pct"]))


def main():
    live = Path("live")
    b = json.loads((live / "state.json").read_text())
    equity, trades, signals, nav, revisions = (rows(live / f"{n}.csv") for n in ("equity", "trades", "signals", "nav", "revisions"))
    early, curve = rows("results/early_spot.csv"), rows("results/early_equity.csv")
    root = SITE / "Strategies/ETHBTCTrend"
    (root / "status").mkdir(parents=True, exist_ok=True)
    (root / "index.html").write_text(report(b, equity, trades, early, curve))
    (root / "status/index.html").write_text(status(b, equity, trades, signals, nav, revisions))
    (SITE / "card.json").write_text(json.dumps(card(b, early), indent=1, ensure_ascii=False) + "\n")
    return b


if __name__ == "__main__":
    main()
    print((SITE / "card.json").read_text())
