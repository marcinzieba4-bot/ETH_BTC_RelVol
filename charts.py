"""Render cumulative P&L comparisons from the reconstructed weekly P&Ls."""

from pathlib import Path

import matplotlib.dates as mdates
import pandas as pd
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter, MaxNLocator

RESULTS = Path(__file__).parent / "results"
COLORS = {
    "Bare": "#647589",
    "BTC protected": "#C35B13",
    "Half ETH wings": "#008270",
    "Both wings": "#2848B8",
}
INK, MUTED, GRID = "#162940", "#495E73", "#DCE4EB"


def usd(x):
    return ("−" if x < -0.5 else "") + f"${abs(x):,.0f}"


def draw(source=RESULTS / "weekly.csv", output=RESULTS / "comparison.png"):
    rows = pd.read_csv(source, parse_dates=["entry", "expiry"])
    rows = rows[rows.variant.isin(COLORS)]
    weekly = rows.pivot(index="expiry", columns="variant", values="pnl")[list(COLORS)]
    if weekly.empty or weekly.isna().any().any():
        raise ValueError("Each expiry needs a P&L for all four strategies")
    start, end = rows.entry.min(), weekly.index.max()
    equity = weekly.cumsum()
    equity.loc[start] = 0
    equity.sort_index(inplace=True)
    stats = {
        "Net P&L": equity.iloc[-1],
        "Worst week": weekly.min(),
        "Max drawdown": (equity - equity.cummax()).min(),
    }

    fig = Figure(figsize=(12, 8), facecolor="white")
    fig.text(.046, .936, "ETH / BTC    •    WEEKLY OPTIONS", size=11, weight="bold", color=MUTED)
    fig.text(.954, .936, f"{start:%d %b %Y}  –  {end:%d %b %Y}", size=11, ha="right", color=MUTED)
    fig.text(.044, .872, "Cumulative net P&L by wing structure", size=23, weight="bold", color=INK)
    fig.text(.046, .825, f"Historical reconstruction of {len(weekly)} weeks  ·  "
             "$10,000 per asset each week  ·  No compounding", size=13, color=MUTED)

    ax = fig.add_axes([.117, .335, .837, .45])
    for name, color in COLORS.items():
        ax.plot(equity.index, equity[name], lw=2.1, color=color)
    ax.set_xlim(start, end)
    ax.margins(y=.075)
    ax.spines[:].set_visible(False)
    ax.yaxis.set_major_locator(MaxNLocator(nbins=6, steps=[1, 2, 2.5, 5, 10]))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: usd(x)))
    ax.xaxis.set_major_locator(mdates.AutoDateLocator(minticks=4, maxticks=9))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.tick_params(length=0, pad=10, colors=MUTED, labelsize=11)
    ax.grid(axis="y", color=GRID, lw=.9)
    ax.axhline(0, color="#8D9CAD", lw=1.2, zorder=1.6)

    # Keep the legend and the corresponding risk statistics in the same column.
    for i, (name, color) in enumerate(COLORS.items()):
        x = .315 + i * .178
        fig.add_artist(Line2D([x-.018, x+.018], [.231, .231], color=color, lw=3.5,
                              solid_capstyle="round", transform=fig.transFigure))
        fig.text(x, .194, name, size=12, ha="center", color=color, weight="bold")
        for j, values in enumerate(stats.values()):
            fig.text(x, .146 - j * .048, usd(values[name]), size=13, ha="center",
                     weight="bold" if j == 0 else "normal", color=INK)
    for j, label in enumerate(stats):
        y = .146 - j * .048
        fig.add_artist(Line2D([.046, .954], [y+.031]*2, color=GRID, transform=fig.transFigure))
        fig.text(.046, y, label, size=12, color=INK, weight="bold" if j == 0 else "normal")
    fig.savefig(output, dpi=165)


def draw_reverse(source=RESULTS / "reverse_weekly.csv", output=RESULTS / "reverse.png"):
    rows = pd.read_csv(source, parse_dates=["entry", "expiry"])
    variants = {"Bare": "Bare straddles", "Both wings": "Both wings"}
    rows = rows[rows.variant.isin(variants)]
    weekly = rows.pivot(index="expiry", columns="variant", values=["gross_pnl", "pnl"])
    if weekly.empty or weekly.isna().any().any() or set(rows.variant) != set(variants):
        raise ValueError("Both gross and net P&Ls are required for each expiry and structure")
    start, end = rows.entry.min(), weekly.index.max()
    equity = weekly.cumsum()
    equity.loc[start] = 0
    equity.sort_index(inplace=True)

    fig = Figure(figsize=(12, 7.3), facecolor="white")
    fig.text(.046, .93, "LONG BTC / SHORT ETH    •    WEEKLY OPTIONS", size=11, weight="bold", color=MUTED)
    fig.text(.954, .93, f"{start:%d %b %Y}  –  {end:%d %b %Y}", size=11, ha="right", color=MUTED)
    fig.text(.044, .86, "Cumulative P&L before and after costs", size=23, weight="bold", color=INK)
    fig.text(.046, .807, f"Historical reconstruction of {len(weekly)} weeks  ·  "
             "$10,000 per asset each week  ·  No compounding", size=13, color=MUTED)

    # A shared dollar scale allows a direct comparison across the two panels.
    left = fig.add_axes([.107, .252, .401, .43])
    right = fig.add_axes([.553, .252, .401, .43], sharey=left)
    right.tick_params(labelleft=False)
    for ax, (variant, label) in zip((left, right), variants.items()):
        gross, net = equity["gross_pnl"][variant], equity["pnl"][variant]
        ax.set_title(label, fontsize=15, color=INK, weight="bold", pad=15)
        ax.fill_between(equity.index, gross, net, color="#EEF2FC")
        ax.plot(equity.index, gross, color=MUTED, lw=2, ls=(0, (4, 2)))
        ax.plot(equity.index, net, color=COLORS["Both wings"], lw=2.3)
        ax.set_xlim(start, end)
        ax.margins(y=.07)
        ax.spines[:].set_visible(False)
        ax.yaxis.set_major_locator(MaxNLocator(nbins=6, steps=[1, 2, 2.5, 5, 10]))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: usd(x)))
        ax.xaxis.set_major_locator(mdates.AutoDateLocator(minticks=3, maxticks=5))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
        ax.tick_params(length=0, pad=10, colors=MUTED, labelsize=11)
        ax.set_axisbelow(True)
        ax.grid(axis="y", color=GRID, lw=.9)
        ax.axhline(0, color="#8D9CAD", lw=1.2, zorder=1.5)

        totals = ((.14, "Gross P&L", gross.iloc[-1], MUTED, "--"),
                  (.5, "Fees & slippage", gross.iloc[-1] - net.iloc[-1], MUTED, None),
                  (.86, "Net P&L", net.iloc[-1], COLORS["Both wings"], "-"))
        for x, name, value, color, style in totals:
            if style:
                ax.plot([x-.05, x+.05], [-.265]*2, ls=style, lw=2.8, color=color,
                        transform=ax.transAxes, clip_on=False, solid_capstyle="round")
            ax.text(x, -.365, name, transform=ax.transAxes, ha="center", color=color, size=11)
            ax.text(x, -.52, usd(value), transform=ax.transAxes, ha="center",
                    color=color, weight="bold", size=16)
    fig.savefig(output, dpi=165)


if __name__ == "__main__":
    draw()
    if (RESULTS / "reverse_weekly.csv").exists():
        draw_reverse()
