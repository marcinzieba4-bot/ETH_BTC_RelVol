"""Render daily contributions and sizing outcomes for the two-sided MACD backtest."""

from pathlib import Path

import matplotlib.dates as mdates
import pandas as pd
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import FormatStrFormatter, MaxNLocator, MultipleLocator, PercentFormatter

RESULTS = Path(__file__).parent / "results"
INK, MUTED, GRID = "#162940", "#495E73", "#DCE4EB"
BLUE, GREEN, RUST = "#2848B8", "#008270", "#B74911"
SCHEMES = {
    "fixed": "Fixed",
    "shared2": "2× cap, shared",
    "separate2": "2× cap, separate",
    "shared4": "4× cap, shared",
    "separate4": "4× cap, separate",
}


def draw(source=RESULTS / "two_sided_daily.csv", output=RESULTS / "two_sided.png"):
    rows = pd.read_csv(source, parse_dates=["day"]).set_index("day").sort_index()
    if rows.empty or rows[["long_btc", "short_btc", *SCHEMES]].isna().any().any():
        raise ValueError("Both contributions and all sizing variants are required")
    start, end = rows.index[0], rows.index[-1]
    day = pd.Timedelta(days=1)
    if not rows.index.to_series().diff().iloc[1:].eq(day).all():
        raise ValueError("Expected one observation per UTC day")
    if (rows.long_btc + rows.short_btc - (rows.fixed - 1)).abs().max() > .000002:
        raise ValueError("Directional contributions do not match combined P&L")

    fig = Figure(figsize=(12.5, 9.6), facecolor="white")
    fig.text(.05, .949, "ETH / BTC    •    BINANCE PERPETUAL", size=11, weight="bold", color=MUTED)
    fig.text(.95, .949, f"{start:%d %b %Y}  –  {end:%d %b %Y}", size=11, ha="right", color=MUTED)
    fig.text(.048, .891, "Daily MACD across long and short trades", size=23, weight="bold", color=INK)
    fig.text(.05, .85, "Backtest starting with 1 BTC  ·  Net of funding and trading costs  ·  "
             "Base position of 0.25 BTC", size=13, color=MUTED)

    # Daily close values follow the opening balance at the start of the first day.
    dates = (rows.index + day).insert(0, start)
    ax = fig.add_axes([.104, .505, .846, .273])
    fig.text(.05, .798, "Fixed size   /   Cumulative P&L in BTC", size=13.5, weight="bold", color=INK)
    series = (("Long", rows.long_btc, RUST), ("Short", rows.short_btc, GREEN),
              ("Combined", rows.fixed - 1, BLUE))
    for x, (label, values, color) in zip((.411, .58, .748), series):
        ax.plot(dates, [0, *values], color=color, lw=1.9 if label == "Combined" else 1.5)
        fig.add_artist(Line2D([x, x+.024], [.803]*2, color=color, lw=3,
                              solid_capstyle="round", transform=fig.transFigure))
        net = f"{values.iloc[-1]:+.5f}".replace("-", "−")
        fig.text(x+.032, .798, f"{label}  {net}", size=11.5, color=color, weight="bold")
    ax.set_xlim(start, end + day)
    ax.margins(y=.07)
    ax.axhline(0, color="#8D9CAD", lw=1.2, zorder=1.6)
    ax.yaxis.set_major_locator(MaxNLocator(nbins=6, steps=[1, 2, 2.5, 5, 10]))
    ax.yaxis.set_major_formatter(FormatStrFormatter("%.2f"))
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=[1, 7]))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.grid(axis="y", color=GRID, lw=.9)

    # The opening 1 BTC is a possible high-water mark, even on a losing first day.
    equity = rows[list(SCHEMES)]
    drawdown = (equity / equity.cummax().clip(lower=1) - 1).min()
    returns = equity.iloc[-1] - 1
    bars = fig.add_axes([.239, .13, .711, .234])
    fig.text(.05, .404, "Position sizing", size=14, weight="bold", color=INK)
    fig.text(.46, .404, "Max drawdown", size=13, weight="bold", color=RUST, ha="center")
    fig.text(.807, .404, "Total return", size=13, weight="bold", color=BLUE, ha="center")
    for j, (key, label) in enumerate(SCHEMES.items()):
        bars.text(-.266, j, label, transform=bars.get_yaxis_transform(), va="center",
                  color=INK, size=12, weight="bold" if j == 0 else "normal")
        for val, color in [(drawdown[key], RUST), (returns[key], BLUE)]:
            bars.barh(j, val, height=.54, color=color, alpha=.88)
            text = f"{val:+.1%}".replace("-", "−")
            bars.text(val + (.013 if val >= 0 else -.013), j, text, color=color,
                      size=11.5, va="center", ha="left" if val >= 0 else "right", weight="bold")
    bars.set_ylim(len(SCHEMES)-.45, -.55)
    bars.set_xlim(min(-.8, drawdown.min()-.16), max(.6, returns.max()+.16))
    bars.axvline(0, color="#8D9CAD", lw=1.2)
    bars.set_yticks([])
    bars.xaxis.set_major_locator(MultipleLocator(.2))
    bars.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    bars.grid(axis="x", color=GRID, lw=.8)
    for panel in (ax, bars):
        panel.spines[:].set_visible(False)
        panel.tick_params(length=0, pad=9, colors=MUTED, labelsize=11)
        panel.set_axisbelow(True)

    fig.text(.05, .037, "After a loss, the next stake doubles up to the cap. Shared sizing carries "
             "across directions. Separate sizing tracks each side.", size=11, color=MUTED)
    fig.savefig(output, dpi=165)


if __name__ == "__main__":
    draw()
