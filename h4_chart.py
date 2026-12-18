"""Plot the H4 perpetual equity paths and loss recovery comparison."""

from pathlib import Path

import matplotlib.dates as mdates
import pandas as pd
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import FormatStrFormatter, MaxNLocator

RESULTS = Path(__file__).parent / "results"
INK, MUTED, GRID = "#162940", "#495E73", "#DCE4EB"
SCHEMES = {
    "fixed": ("Fixed", "#34465E"),
    "loss2": ("Loss-based 2×", "#2848B8"),
    "double2": ("Doubling 2×", "#AB4E92"),
    "loss4": ("Loss-based 4×", MUTED),
    "double4": ("Doubling 4×", MUTED),
}
METRICS = (
    ("Next-trade recovery", "restored_next_pct", "{:.1f}%"),
    ("30-day recovery", "restored_30d_pct", "{:.1f}%"),
    ("Max drawdown", "max_dd_pct", "{:.1f}%"),
    ("Days since peak", "open_drawdown_days", "{:,.1f}"),
    ("Total return", "return_pct", "{:+.1f}%"),
)


def observations(folder):
    data = pd.read_csv(folder / "h4_equity.csv")
    data["time"] = pd.to_datetime(data.time, utc=True, format="mixed")
    equity = data.set_index("time").sort_index()[list(SCHEMES)]
    if equity.empty or equity.isna().any().any() or not (equity.iloc[0] == 1).all():
        raise ValueError("Expected five nonempty equity series starting at 1 BTC")
    cases = pd.read_csv(folder / "h4_summary.csv")
    keep = (cases["sample"] == "perp") & (cases.timeframe == "H4") & (cases.cost_bp == 3)
    summary = cases.loc[keep].set_index("model").loc[list(SCHEMES)]
    if summary.index.has_duplicates:
        raise ValueError("Expected one H4 perpetual result for each sizing rule")
    for field, measured in (("return_pct", equity.iloc[-1] - 1),
                            ("max_dd_pct", (equity / equity.cummax() - 1).min())):
        if not (summary[field] - 100 * measured).abs().lt(.01).all():
            raise ValueError(f"{field} in the summary differs from the H4 equity paths")
    return equity, summary


def draw(folder=RESULTS):
    equity, summary = observations(folder)
    start, end = equity.index[0], equity.index[-1]
    fig = Figure(figsize=(12.5, 9.5), facecolor="white")
    fig.text(.05, .947, "ETH / BTC    •    BINANCE PERPETUAL", size=11, weight="bold", color=MUTED)
    fig.text(.95, .947, f"{start:%d %b %Y %H:%M}  –  {end:%d %b %Y %H:%M} UTC", size=11, ha="right", color=MUTED)
    fig.text(.048, .887, "Four-hour MACD and loss recovery", size=23, weight="bold", color=INK)
    fig.text(.05, .844, "Shared sizing across longs and shorts  ·  Starting equity of 1 BTC  ·  "
             "Net of funding and 3 bp per fill", size=13, color=MUTED)

    ax = fig.add_axes([.102, .466, .848, .292])
    fig.text(.05, .787, "Closing equity in BTC", size=14, weight="bold", color=INK)
    for x, key in zip((.433, .569, .78), ("fixed", "loss2", "double2")):
        name, color = SCHEMES[key]
        fig.add_artist(Line2D([x, x+.024], [.792]*2, color=color, lw=3,
                              solid_capstyle="round", transform=fig.transFigure))
        fig.text(x+.034, .787, name, size=12, weight="bold", color=color)
        ax.plot(equity.index, equity[key], color=color, lw=1.3)
    peaks = equity.iloc[::-1].idxmax()
    if peaks.nunique() == 1:
        peak = peaks.iloc[0]
        ax.axvline(peak, color="#8D9CAD", lw=1.1, ls=(0, (3, 3)), zorder=1.5)
        ax.annotate(f"Last peak  ·  {peak:%d %b %Y}", (peak, .95),
                    xycoords=("data", "axes fraction"), xytext=(12, 0), textcoords="offset points",
                    color=MUTED, fontsize=11, va="top", bbox=dict(fc="white", ec="none", pad=1))
    ax.set_xlim(start, end)
    ax.spines[:].set_visible(False)
    ax.margins(y=.075)
    ax.yaxis.set_major_locator(MaxNLocator(nbins=6, steps=[1, 2, 2.5, 5, 10]))
    ax.yaxis.set_major_formatter(FormatStrFormatter("%.2f"))
    ax.xaxis.set_major_locator(mdates.AutoDateLocator(minticks=4, maxticks=9))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.tick_params(length=0, pad=9, colors=MUTED, labelsize=11)
    ax.grid(axis="y", color=GRID, lw=.9)
    ax.grid(axis="x", color=GRID, lw=.6)
    ax.axhline(1, color="#8D9CAD", lw=1.1, zorder=1.6)
    ax.set_axisbelow(True)

    for i, (key, (name, color)) in enumerate(SCHEMES.items()):
        x = .304 + .144*i
        fig.text(x, .376, name, size=11.5, weight="bold", ha="center", color=color)
        for j, (_, field, fmt) in enumerate(METRICS):
            text = fmt.format(summary.loc[key, field]).replace("-", "−")
            fig.text(x, .33 - j*.044, text, size=12.5, color=INK, ha="center",
                     weight="bold" if j < 2 else "normal")
    for j, (label, _, _) in enumerate(METRICS):
        y = .33 - j*.044
        fig.add_artist(Line2D([.05, .95], [y+.029]*2, color=GRID, transform=fig.transFigure))
        fig.text(.05, y, label, size=12, color=INK, weight="bold" if j < 2 else "normal")

    fig.text(.05, .093, "Recovery is the share of losses for which the realized balance "
             "returned to its pre-loss level at a later exit.", size=11, color=MUTED)
    fig.text(.05, .063, f"Next-trade recovery uses {summary.next_eligible.iloc[0]} losses with a following "
             f"exit. The 30-day rate uses {summary.eligible_30d.iloc[0]} losses with a full 30-day window.",
             size=11, color=MUTED)
    fig.text(.05, .033, "Days since peak measures time from the last four-hour closing equity high "
             "to the end of the backtest.", size=11, color=MUTED)
    fig.savefig(folder / "h4.png", dpi=165)


if __name__ == "__main__":
    draw()
