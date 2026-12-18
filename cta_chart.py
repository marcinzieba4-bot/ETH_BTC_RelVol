"""Plot the daily ETHBTC MACD signal and perpetual account paths."""

from pathlib import Path

import matplotlib.dates as mdates
import pandas as pd
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from matplotlib.ticker import FormatStrFormatter, MaxNLocator

RESULTS = Path(__file__).parent / "results"
INK, MUTED, GRID = "#162940", "#495E73", "#DCE4EB"
SHADE = "#FCE2D1"
SIZING = (
    ("fixed", "Fixed", "#2848B8"),
    ("cap2", "2× cap", "#008270"),
    ("cap4", "4× cap", "#BA4A0C"),
)


def draw(source=RESULTS / "cta_daily.csv", output=RESULTS / "cta.png"):
    rows = pd.read_csv(source, parse_dates=["day"]).set_index("day").sort_index()
    cols = [f"{side}_{key}" for side in ("short", "two_sided") for key, _, _ in SIZING]
    if rows.empty or rows[["macd", "spot_close", *cols]].isna().any().any():
        raise ValueError("Both account paths, spot and MACD are required for every day")
    day = pd.Timedelta(days=1)
    if not rows.index.to_series().diff().iloc[1:].eq(day).all():
        raise ValueError("Expected one observation per UTC day")
    start, end = rows.index[0], rows.index[-1]
    # The signal is known at the open. Record each closing value at the end of its day.
    closes = rows.index + day
    times = closes.insert(0, start)
    short = rows.macd.lt(0)

    fig = Figure(figsize=(12.5, 10.1), facecolor="white")
    fig.text(.05, .949, "ETH / BTC    •    BINANCE PERPETUAL", size=11, weight="bold", color=MUTED)
    fig.text(.95, .949, f"{start:%d %b %Y}  –  {end:%d %b %Y}", size=11, ha="right", color=MUTED)
    fig.text(.048, .895, "Daily MACD signals and account equity", size=23, weight="bold", color=INK)
    fig.text(.05, .855, "Backtest starting with 1 BTC  ·  Net of trading costs and funding  ·  "
             "Base position of 0.25 BTC", size=13, color=MUTED)

    price = fig.add_axes([.107, .632, .843, .154])
    one = fig.add_axes([.107, .377, .843, .18], sharex=price)
    both = fig.add_axes([.107, .12, .843, .18], sharex=price, sharey=one)
    for ax in (price, one, both):
        ax.set_xlim(start, end + day)
        ax.spines[:].set_visible(False)
        ax.margins(y=.08)
        ax.yaxis.set_major_locator(MaxNLocator(nbins=6, steps=[1, 2, 2.5, 5, 10]))
        ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=[1, 7]))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
        ax.tick_params(length=0, pad=9, colors=MUTED, labelsize=11, labelbottom=ax is both)
        ax.grid(axis="y", color=GRID, lw=.9)
        ax.grid(axis="x", color=GRID, lw=.6)
        ax.set_axisbelow(True)

    fig.text(.05, .803, "Spot close in BTC per ETH", weight="bold", size=14, color=INK)
    fig.add_artist(Rectangle((.549, .802), .022, .016, transform=fig.transFigure,
                             facecolor=SHADE, edgecolor="#EDC5A8", lw=.8))
    fig.text(.58, .803, "Short signal when the prior day’s MACD (12, 26) < 0",
             size=11, color=MUTED)
    price.fill_between(times, 0, [*short, False], step="post", transform=price.get_xaxis_transform(),
                       color=SHADE, linewidth=0, zorder=.1)
    price.plot(closes, rows.spot_close, color=INK, lw=1.6)
    price.yaxis.set_major_formatter(FormatStrFormatter("%.3f"))

    # Both strategy panels share the same BTC scale. Legend values are ending balances.
    for ax, side, title in ((one, "short", "Short only"), (both, "two_sided", "Long and short")):
        y = ax.get_position().y1 + .02
        fig.text(.05, y, f"{title}   /   BTC equity", size=14, weight="bold", color=INK)
        ax.axhline(1, color="#8D9CAD", lw=1.1)
        ax.yaxis.set_major_formatter(FormatStrFormatter("%.2f"))
        for i, (key, name, color) in enumerate(SIZING):
            series = rows[f"{side}_{key}"]
            ax.plot(times, [1.0, *series], color=color, lw=1.5, zorder=5-i)
            x = .404 + .193 * i
            fig.add_artist(Line2D([x, x+.024], [y+.005]*2, color=color, lw=3,
                                  solid_capstyle="round", transform=fig.transFigure))
            fig.text(x+.034, y, f"{name}   {series.iloc[-1]:.3f}", size=12, color=color, weight="bold")

    fig.text(.05, .031, "Legend values show final BTC balances. The 2× and 4× caps limit "
             "entry size to 0.50 and 1.00 BTC, respectively.", size=11.5, color=MUTED)
    fig.savefig(output, dpi=165)


if __name__ == "__main__":
    draw()
