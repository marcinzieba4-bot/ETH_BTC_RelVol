"""Compare full-period Calmar ratios with realized recovery time after a loss."""

from pathlib import Path

import pandas as pd
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator, FuncFormatter, MultipleLocator, NullLocator

RESULTS = Path(__file__).parent / "results"
INK, MUTED, GRID = "#162940", "#495E73", "#DCE4EB"
FRAMES = {
    "H4": ("Four-hour", "12, 26, 9", "#B74911"),
    "D1": ("Daily", "12, 26, 9", "#008270"),
    "H4_slow": ("Slow four-hour", "72, 156, 54", "#2848B8"),
}
SIZES = {"fixed": "Fixed", "loss2": "Loss-based 2×", "double2": "Doubling 2×",
         "loss4": "Loss-based 4×", "double4": "Doubling 4×"}
SELECTED = {
    ("H4_slow", "double4", "resume"): "A",
    ("D1", "loss4", "resume"): "B",
    ("D1", "double4", "wait"): "C",
    ("H4", "double4", "wait"): "D",
    ("H4_slow", "double4", "hold"): "E",
}
RECOVERY = "median_realized_days_90d"


def observations(folder):
    cases = pd.read_csv(folder / "calmar.csv")
    focus = cases.loc[(cases.cost_bp == 3) & (cases["fill"] == "touch")]
    ordered = pd.MultiIndex.from_product([FRAMES, SIZES, ("hold", "wait", "resume")],
                                         names=["timeframe", "model", "mode"])
    stats = focus.set_index(ordered.names).reindex(ordered)
    if stats[["calmar", "max_dd_pct", "open_drawdown_days"]].isna().any().any():
        raise ValueError("Missing full-period results for the 45 sizing and exit combinations")
    return stats


def draw(folder=RESULTS):
    data = observations(folder)
    fig = Figure(figsize=(12.5, 10.1), facecolor="white")
    fig.text(.05, .949, "ETH / BTC    •    BINANCE PERPETUAL", size=11, weight="bold", color=MUTED)
    fig.text(.95, .949, "1 JUN 2023  –  17 DEC 2026", size=11, ha="right", weight="bold", color=MUTED)
    fig.text(.048, .895, "Calmar ratio and time to recover a loss", size=23, weight="bold", color=INK)
    fig.text(.05, .855, "45 MACD variants  ·  Target fills assumed on touch  ·  "
             "Net of funding and 3 bp per fill  ·  Some points overlap", size=13, color=MUTED)
    for x, (label, periods, color) in zip((.1, .408, .669), FRAMES.values()):
        fig.add_artist(Line2D([x], [.807], marker="o", color=color, ms=8, transform=fig.transFigure))
        fig.text(x+.014, .802, f"{label}  ({periods})", size=12, weight="bold", color=color)

    # Keep unresolved medians off the numeric axis. Spread these markers by
    # sizing rule only to distinguish overlapping observations in this column.
    chart = fig.add_axes([.107, .455, .668, .313])
    unresolved = fig.add_axes([.795, .455, .156, .313], sharey=chart, facecolor="#F1F4F8")
    chart.set_xscale("log")
    chart.set_xlim(1, 90)
    chart.xaxis.set_major_locator(FixedLocator([1, 2, 3, 5, 10, 20, 30, 60, 90]))
    chart.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:g}"))
    chart.xaxis.set_minor_locator(NullLocator())
    chart.set_ylabel("Calmar ratio", labelpad=10, color=INK, size=12)
    chart.set_xlabel("Median days to recover a realized loss  ·  log scale", labelpad=10,
                     color=INK, size=12)
    chart.grid(axis="x", color=GRID, lw=.65)
    chart.set_ylim(min(-.15, data.calmar.min()-.045), data.calmar.max()+.06)
    chart.yaxis.set_major_locator(MultipleLocator(.1))
    unresolved.set_xlim(-.7, len(SIZES)-.3)
    unresolved.set_xticks([])
    unresolved.tick_params(labelleft=False)
    unresolved.set_xlabel("Median beyond\n90 days", labelpad=10, color=INK, size=11.5)
    for ax in (chart, unresolved):
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=8, colors=MUTED, labelsize=11)
        ax.grid(axis="y", color=GRID, lw=.8)
        ax.axhline(0, color="#8D9CAD", lw=1.1, zorder=1.4)
        ax.set_axisbelow(True)

    for key, row in data.iterrows():
        frame, size, mode = key
        color = FRAMES[frame][2]
        ax, x = chart, row[RECOVERY]
        if pd.isna(x):
            ax, x = unresolved, list(SIZES).index(size)
        if key in SELECTED:
            ax.text(x, row.calmar, SELECTED[key], color="white", ha="center", va="center",
                    weight="bold", size=11, zorder=4,
                    bbox=dict(boxstyle="circle,pad=.32", fc=color, ec="white", lw=1.3))
        else:
            ax.scatter(x, row.calmar, color=color, alpha=.72, s=68, edgecolors="white", lw=.85)

    headings = ("Signal", "Sizing", "Exit", "Calmar", "36m Calmar", "Max DD", "Median days", "Days since peak")
    xs = (.078, .216, .353, .467, .558, .648, .754, .894)
    for i, label in enumerate(headings):
        fig.text(xs[i], .351, label, size=11.3, weight="bold", color=MUTED,
                 ha="left" if i < 3 else "center")
    for j, (key, letter) in enumerate(SELECTED.items()):
        frame, size, mode = key
        row = data.loc[key]
        y = .311 - .04*j
        color = FRAMES[frame][2]
        fig.add_artist(Line2D([.05, .95], [y+.026]*2, color=GRID, lw=.95, transform=fig.transFigure))
        fig.text(.05, y, letter, color=color, weight="bold", size=12)
        items = (FRAMES[frame][0], SIZES[size], mode.title(), f"{row.calmar:.3f}", f"{row.calmar_36m:.3f}",
                 f"{row.max_dd_pct:.1f}%".replace("-", "−"),
                 ">90" if pd.isna(row[RECOVERY]) else f"{row[RECOVERY]:.1f}",
                 f"{row.open_drawdown_days:,.1f}")
        for i, item in enumerate(items):
            fig.text(xs[i], y, item, size=11.6, weight="bold" if i in (0, 3) else "normal",
                     color=color if i == 0 else INK, ha="left" if i < 3 else "center")

    fig.text(.05, .096, "Calmar compares annualized growth in BTC to maximum drawdown. The plot uses the full period. "
             "36m uses the final 36 months.", size=11.2, color=MUTED)
    fig.text(.05, .066, "Recovery ends at the first exit that restores the pre-loss balance. "
             "Medians use losses with 90 days of follow-up.", size=11.2, color=MUTED)
    fig.text(.05, .036, "The last column counts days since the account’s most recent equity high at the end of "
             "the backtest.", size=11.2, color=MUTED)
    fig.savefig(folder / "calmar.png", dpi=165)


if __name__ == "__main__":
    draw()
