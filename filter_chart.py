"""Equity and drawdown for daily and four-hour MACD with capped doubling."""
from pathlib import Path

import pandas as pd
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle

import calmar
import filter_fills
import filters
import h4

OUTPUT = Path(__file__).parent / "results" / "filters.png"
INK, MUTED, GRID = "#162E45", "#495F74", "#DDE5EC"
CASES = (
    ("D1", "plain", "Daily", "#AA461B"),
    ("D1", "ema50", "Daily + EMA", "#8257A1"),
    ("H4_slow", "ema50", "Slow 4h + EMA", "#2361AF"),
    ("H4", "ema50", "4h + EMA", "#007267"),
)


def histories(volume_limited=False):
    bars, candles = filters.load()
    sample = filters.sample(bars, filters.PERP_START, filters.STOP)
    flow = filter_fills.tape(sample) if volume_limited else None
    parts = []
    for clock, rule, name, color in CASES:
        signal = filters.signals(candles, clock)[rule]
        if volume_limited:
            _, path = filter_fills.simulate(sample, flow, signal, size="double4", rate=.1, cost=3)
            values = [1.] + [r["equity"] for r in path]
            metrics = calmar.performance(values, len(path)/6)
            metrics["return_pct"] = 100*(values[-1]-1)
            _, episodes = h4.account_recovery(path)
        else:
            metrics, _, path, episodes = filters.replay(sample, signal, sizing="double4")
        dates = [sample[0].day] + [r["day"] + h4.STEP for r in path]
        equity = pd.Series([1.] + [r["equity"] for r in path], index=dates)
        dd = 100 * (equity / equity.cummax() - 1)
        if abs(dd.min() - metrics["max_dd_pct"]) > 1e-8:
            raise ValueError(f"Unmatched drawdown for {name}")
        longest = max(episodes, key=lambda x: x["days"])
        if volume_limited and clock in ("H4", "H4_slow"):
            parts.append(equity)
        yield name, color, equity, dd, metrics, longest
    if volume_limited:
        equity = (parts[0]+parts[1])/2
        dd = 100*(equity/equity.cummax()-1)
        path = [dict(day=d-h4.STEP, equity=v) for d, v in equity.iloc[1:].items()]
        _, episodes = h4.account_recovery(path)
        perf = calmar.performance(equity.tolist(), len(path)/6)
        perf["return_pct"] = 100*(equity.iloc[-1]-1)
        yield "4h split", "#344357", equity, dd, perf, max(episodes, key=lambda x: x["days"])


def draw(output=OUTPUT, *, volume_limited=False):
    runs = list(histories(volume_limited))
    dates = runs[0][2].index
    jan = pd.Timestamp(year=dates[0].year+1, month=1, day=1, tz="UTC")
    ticks = [dates[0], *pd.date_range(jan, dates[-1], freq="6MS"), dates[-1]]
    fig = Figure(figsize=(12.6, 12.6 if volume_limited else 11.1), facecolor="white")

    def label(x, y, text, size=11.5, color=INK, bold=False, align="left"):
        fig.text(x, y, text, fontsize=size, color=color, ha=align, va="center",
                 weight="bold" if bold else "normal")

    def rule(y, x0=.05, x1=.95, color=GRID, width=.9):
        fig.add_artist(Line2D([x0, x1], [y, y], transform=fig.transFigure,
                              lw=width, color=color))

    def panel(bottom, height):
        ax = fig.add_axes([.171, bottom, .779, height])
        ax.set_xlim(dates[0], dates[-1])
        ax.spines[:].set_visible(False)
        ax.set_xticks(ticks, [d.strftime("%b %Y") for d in ticks])
        ax.tick_params(length=0, pad=8, colors=MUTED, labelsize=10.4)
        ax.grid(axis="x", color=GRID, lw=.7)
        ax.set_axisbelow(True)
        return ax

    label(.05, .962, "ETH / BTC    •    BINANCE PERPETUAL    •    EXPLORATORY BACKTEST", 10.8, MUTED, True)
    label(.95, .962, f"{filters.PERP_START:%d %b %Y} – {filters.STOP - filters.DAY:%d %b %Y}",
          10.8, MUTED, True, "right")
    if volume_limited:
        title = "Daily and four-hour MACD with volume limits"
        subtitle = "Orders use up to 10% of traded volume in each 15-minute interval. Filtered rules use a 50-day EMA."
        note = "Modeled fills use interval VWAP plus 3 bp. Equity includes funding. Actual fills and available liquidity may differ."
    else:
        title = "Daily and four-hour MACD with a 50-day trend filter"
        subtitle = "Go long above the EMA with a positive signal, short below it with a negative signal. Otherwise stay flat."
        note = "Four-hour marks include funding and 3 bp per fill. The filter uses a 50-bar daily EMA or a 300-bar four-hour EMA."
    label(.048, .918, title, 22, INK, True)
    label(.05, .879, subtitle, 13, MUTED)
    columns = ((.05, "Rule"), (.292, "MACD periods"), (.438, "Return"),
               (.57, "Max drawdown"), (.704, "Calmar"), (.86, "Longest drawdown"))
    for x, title in columns:
        label(x, .832, title, 11.2, MUTED, True, "left" if x == .05 else "center")
    half = .016 if volume_limited else .0195
    for i, (name, color, _, _, m, longest) in enumerate(runs):
        y = .8005 - .032*i if volume_limited else .794 - .039*i
        focus = i == len(CASES)-1
        if focus:
            fig.add_artist(Rectangle((.05, y-half), .90, 2*half, transform=fig.transFigure,
                                     color=color, lw=0, alpha=.075))
        rule(y+half)
        rule(y, .06, .08, color, 3.2)
        label(.091, y, name, 12, color, True)
        periods = ", ".join(str(p) for p in filters.CLOCKS[CASES[i][0]][1:]) if i < len(CASES) else "50% each"
        status = "open" if longest["recovered_at"] is None else "recovered"
        cells = (periods, f"{m['return_pct']:+.2f}%", f"{abs(m['max_dd_pct']):.2f}%",
                 f"{m['calmar']:.3f}", f"{longest['days']:.0f} days, {status}")
        for (x, _), value in zip(columns[1:], cells):
            label(x, y, value, 11.6, color if focus else INK, focus, "center")
    rule(.657)
    label(.05, .623, "Account equity in BTC", 14.5, INK, True)
    label(.95, .623, "1 BTC at inception   ·   Doubling capped at 4× base", 11.2, MUTED, False, "right")
    ax = panel(.387, .212)
    ax.set_ylim(.6, 2.3)
    ax.set_yticks([.6, 1., 1.4, 1.8, 2.2])
    ax.grid(axis="y", color=GRID, lw=.8)
    ax.axhline(1, color="#8FA2B3", lw=.9, ls="--")
    for i, (_, color, equity, _, _, _) in enumerate(runs):
        focus = i == len(CASES)-1
        ax.plot(dates, equity, color=color, lw=1.6 if focus else 1.0, alpha=1 if focus else .85)
    label(.05, .331, "Drawdown from each account’s peak", 14.5, INK, True)
    label(.95, .331, "Same scale for every row   ·   0% to −35%", 11.2, MUTED, False, "right")
    for i, (name, color, _, dd, _, _) in enumerate(runs):
        bottom = .272-.040*i if volume_limited else .264-.050*i
        ax = panel(bottom, .035 if volume_limited else .044)
        ax.set_ylim(-35, 0)
        ax.set_yticks([])
        ax.tick_params(labelbottom=i == len(runs)-1)
        ax.axhline(0, color=GRID)
        ax.fill_between(dates, dd.values, 0, color=color, lw=0, alpha=.24)
        ax.plot(dates, dd, color=color, lw=.82)
        label(.05, bottom+.025, name, 11.2, color, True)
    if volume_limited:
        label(.05, .078, "The split assigns half of the capital and trading volume to each filtered 4h strategy. Each half sizes independently.", 10.9, MUTED)
    label(.05, .057, "Start at 0.25 BTC, double after losses across both directions and reset after a win or breakeven.", 10.9, MUTED)
    label(.05, .033, note, 10.9, MUTED)
    output.parent.mkdir(exist_ok=True, parents=True)
    fig.savefig(output, dpi=175)


if __name__ == "__main__":
    draw()
    draw(OUTPUT.with_name("filters_volume.png"), volume_limited=True)
