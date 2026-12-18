"""Render the MACD signal line and shared sizing backtest from daily observations."""

from pathlib import Path

import matplotlib.dates as mdates
import pandas as pd
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import FormatStrFormatter, FuncFormatter, MaxNLocator

RESULTS = Path(__file__).parent / "results"
INK, MUTED, GRID = "#162940", "#495E73", "#DCE4EB"
GREEN, RUST = "#008270", "#B74911"
SCHEMES = {
    "fixed": ("Fixed", "#34465E"),
    "loss2": ("Loss-based 2×", "#2848B8"),
    "double2": ("Doubling 2×", "#AB4E92"),
    "loss4": ("Loss-based 4×", MUTED),
    "double4": ("Doubling 4×", MUTED),
}


def draw(source=RESULTS / "signal_daily.csv", output=RESULTS / "signal.png"):
    rows = pd.read_csv(source, parse_dates=["day"]).set_index("day").sort_index()
    if rows.empty or rows[["signal_line", *SCHEMES]].isna().any().any():
        raise ValueError("A signal and all five account balances are required each day")
    day = pd.Timedelta(days=1)
    if not rows.index.to_series().diff().iloc[1:].eq(day).all():
        raise ValueError("Expected one observation per UTC day")
    start, end = rows.index[0], rows.index[-1]
    fig = Figure(figsize=(12.5, 10.1), facecolor="white")
    fig.text(.05, .949, "ETH / BTC    •    BINANCE PERPETUAL", size=11, weight="bold", color=MUTED)
    fig.text(.95, .949, f"{start:%d %b %Y}  –  {end:%d %b %Y}", size=11, ha="right", color=MUTED)
    fig.text(.048, .895, "MACD signal line with shared position sizing", size=23, weight="bold", color=INK)
    fig.text(.05, .855, "Backtest starting with 1 BTC  ·  Net of funding and trading costs  ·  "
             "Base position of 0.25 BTC", size=13, color=MUTED)

    indicator = fig.add_axes([.107, .627, .843, .155])
    account = fig.add_axes([.107, .336, .843, .217], sharex=indicator)
    for ax in (indicator, account):
        ax.set_xlim(start, end + day)
        ax.spines[:].set_visible(False)
        ax.margins(y=.09)
        ax.yaxis.set_major_locator(MaxNLocator(nbins=6, steps=[1, 2, 2.5, 5, 10]))
        ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=[1, 7]))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
        ax.tick_params(length=0, pad=9, colors=MUTED, labelsize=11, labelbottom=ax is account)
        ax.grid(axis="y", color=GRID, lw=.9)
        ax.grid(axis="x", color=GRID, lw=.6)
        ax.set_axisbelow(True)

    # Each opening signal is known before that day's closing account value.
    line = rows.signal_line
    fig.text(.05, .804, "Prior close   /   9-day EMA of MACD (12, 26)", size=13.5, weight="bold", color=INK)
    for x, label, color, side in ((.575, "Long above zero", GREEN, line > 0),
                                  (.78, "Short below zero", RUST, line < 0)):
        fig.text(x, .804, label, size=12, weight="bold", color=color)
        indicator.fill_between(rows.index, 0, line, where=side, color=color, alpha=.22,
                               interpolate=True, linewidth=0)
        indicator.plot(rows.index, line.where(side, 0), color=color, lw=1.55)
    indicator.axhline(0, color="#6E7F93", lw=1.15, zorder=3)
    indicator.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:.3f}".replace("-", "−")))

    fig.text(.05, .575, "Account equity in BTC", size=14, weight="bold", color=INK)
    account.axhline(1, color="#8D9CAD", lw=1.2)
    account.yaxis.set_major_formatter(FormatStrFormatter("%.2f"))
    dates = (rows.index + day).insert(0, start)
    for x, key in zip((.433, .569, .78), ("fixed", "loss2", "double2")):
        name, color = SCHEMES[key]
        fig.add_artist(Line2D([x, x+.024], [.58]*2, color=color, lw=3,
                              solid_capstyle="round", transform=fig.transFigure))
        fig.text(x+.034, .575, name, size=12, weight="bold", color=color)
        account.plot(dates, [1, *rows[key]], color=color, lw=1.55)

    # Include the 1 BTC opening balance as a possible high-water mark.
    equity = rows[list(SCHEMES)]
    drawdown = (equity / equity.cummax().clip(lower=1) - 1).min()
    for i, (key, (name, color)) in enumerate(SCHEMES.items()):
        x = .296 + .145 * i
        end_btc = equity[key].iloc[-1]
        fig.text(x, .238, name, size=11.5, weight="bold", ha="center", color=color)
        vals = (f"{end_btc:.3f}", f"{end_btc-1:+.1%}", f"{drawdown[key]:.1%}")
        for j, text in enumerate(vals):
            fig.text(x, .198 - j*.039, text.replace("-", "−"), size=12.5, color=INK,
                     ha="center", weight="bold" if j == 1 else "normal")
    for j, label in enumerate(("Ending BTC", "Total return", "Max drawdown")):
        y = .198 - j*.039
        fig.add_artist(Line2D([.05, .95], [y+.026]*2, color=GRID, transform=fig.transFigure))
        fig.text(.05, y, label, size=12, color=INK, weight="bold" if j == 1 else "normal")

    fig.text(.05, .065, "Loss-based sizing adds the last net loss ÷ 5% to the base. "
             "Doubling uses twice the prior size after a loss.", size=11.5, color=MUTED)
    fig.text(.05, .035, "Both rules carry across directions, reset after a win or breakeven and limit "
             "entry size to 0.50 or 1.00 BTC.", size=11.5, color=MUTED)
    fig.savefig(output, dpi=165)


if __name__ == "__main__":
    draw()
