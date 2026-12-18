"""Start-date sensitivity of four ETHBTC sizing rules over 36 months."""

from pathlib import Path

import matplotlib.dates as mdates
import pandas as pd
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import FormatStrFormatter, MaxNLocator

RESULTS = Path(__file__).parent / "results"
INK, MUTED, GRID = "#162940", "#495E73", "#DCE4EB"
SCHEMES = {
    "double2": ("Doubling 2×", "#52657D"),
    "double4": ("Doubling 4×", "#B74911"),
    "adaptive": ("Adaptive", "#1266BE"),
    "vol_only": ("Volatility only", "#00795C"),
}


def observations(folder):
    data = pd.read_csv(folder / "adaptive_starts.csv", parse_dates=["start"])
    keep = (data.horizon_months == 36) & (data.cost_bp == 3) & data.model.isin(SCHEMES)
    rows = data.loc[keep].set_index(["start", "model"]).sort_index()
    metrics = ["calmar", "max_dd_pct", "longest_drawdown_days", "longest_open"]
    panel = rows[metrics].unstack("model")
    if panel.empty or panel.isna().any().any() or not panel.longest_open.isin([0, 1]).all().all():
        raise ValueError("Expected complete, paired 36-month paths with drawdown status")
    return panel


def draw(folder=RESULTS):
    data = observations(folder)
    dates = data.index
    fig = Figure(figsize=(12.5, 10.8), facecolor="white")
    fig.text(.05, .949, "ETH / BTC    •    FOUR-HOUR MACD (72, 156, 54)",
             size=11, weight="bold", color=MUTED)
    fig.text(.95, .949, "RESUME AFTER RECOVERY", size=11, ha="right", weight="bold", color=MUTED)
    fig.text(.048, .895, "How the start date changes three-year results", size=22, weight="bold", color=INK)
    fig.text(.05, .856, f"{len(data)} overlapping backtests  ·  Each starts with 1 BTC  ·  "
             "Net of historical funding and 3 bp per fill", size=13, color=MUTED)

    ratio = fig.add_axes([.104, .617, .846, .161])
    length = fig.add_axes([.104, .376, .846, .17], sharex=ratio)
    for ax in (ratio, length):
        ax.set_xlim(dates.min(), dates.max())
        ax.spines[:].set_visible(False)
        ax.margins(y=.1)
        ax.yaxis.set_major_locator(MaxNLocator(nbins=5, steps=[1, 2, 2.5, 5, 10]))
        ax.xaxis.set_major_locator(mdates.MonthLocator())
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
        ax.tick_params(length=0, pad=9, colors=MUTED, labelsize=11, labelbottom=ax is length)
        ax.grid(axis="y", color=GRID, lw=.9)
        ax.grid(axis="x", color=GRID, lw=.6)
        ax.set_axisbelow(True)
    fig.text(.05, .801, "Calmar ratio", size=14, weight="bold", color=INK)
    fig.text(.05, .569, "Longest period below the previous peak, in days",
             size=13.5, weight="bold", color=INK)
    fig.add_artist(Line2D([.626, .634, .642, .650], [.574]*4, ls="none", marker="o",
                          color=MUTED, ms=3, transform=fig.transFigure))
    fig.text(.665, .569, "Drawdown still open at cutoff", size=11.5, color=MUTED)
    ratio.yaxis.set_major_formatter(FormatStrFormatter("%.2f"))
    length.set_xlabel(f"Account start date in {dates[0].year} (UTC)", labelpad=10, color=INK, size=12)

    for x, (key, (name, color)) in zip((.254, .431, .614, .778), SCHEMES.items()):
        style = (0, (4, 3)) if key == "vol_only" else "-"
        fig.add_artist(Line2D([x, x+.028], [.806]*2, color=color, lw=2.2, ls=style,
                              solid_capstyle="round", transform=fig.transFigure))
        fig.text(x+.037, .801, name, size=12, weight="bold", color=color)
        ratio.plot(dates, data.calmar[key], color=color, lw=1.8, ls=style)
        # Separate unfinished drawdowns from completed peak-to-recovery durations.
        ongoing = data.longest_open[key].astype(bool)
        days = data.longest_drawdown_days[key]
        for is_open in (False, True):
            group = ongoing.eq(is_open)
            # Alternate the volatility-only dots so that coincident
            # censored intervals remain visible at their actual values.
            if is_open:
                parity = 1 if key == "vol_only" else 0
                select = group & ((dates.dayofyear % 2 == parity) | ~group.shift(fill_value=False)
                                  | ~group.shift(-1, fill_value=False))
                length.scatter(dates[select], days[select], color=color, linewidths=0,
                               s=25 if key == "double4" else 12, zorder=3)
            else:
                length.plot(dates, days.where(group), color=color, ls=style,
                            lw=3.1 if key == "double4" else 1.65)
                single = group & ~group.shift(fill_value=False) & ~group.shift(-1, fill_value=False)
                length.scatter(dates[single], days[single], color=color, s=12)

    # Mark the largest drop between two adjacent weeks of account starts.
    rolling = data.calmar.double4.rolling(7).mean()
    shift = (rolling.shift(-6) - rolling.shift(1)).idxmin()
    for ax in (ratio, length):
        ax.axvline(shift, lw=1, color="#95A3B4", ls=(0, (3, 3)), zorder=1.5)
    ratio.annotate(f"{shift:%d %b} start", (shift, .96), xycoords=("data", "axes fraction"),
                   xytext=(7, 0), textcoords="offset points", va="top", fontsize=11, color=MUTED)

    labels = ("Sizing", "Median Calmar", "Min Calmar", "Median max DD",
              "Median days", "Max days", "Open at cutoff")
    xs = (.05, .247, .374, .506, .64, .754, .89)
    for i, label in enumerate(labels):
        fig.text(xs[i], .273, label, size=11.2, weight="bold", color=MUTED,
                 ha="center" if i else "left")
    for j, (key, (name, color)) in enumerate(SCHEMES.items()):
        y = .237 - j*.035
        fig.add_artist(Line2D([.05, .95], [y+.023]*2, color=GRID, lw=.9, transform=fig.transFigure))
        days = data.longest_drawdown_days[key]
        fields = (name, f"{data.calmar[key].median():.3f}", f"{data.calmar[key].min():.3f}",
                  f"{data.max_dd_pct[key].median():.1f}%", f"{days.median():,.1f}", f"{days.max():,.1f}",
                  f"{int(data.longest_open[key].sum())} / {len(data)}")
        for i, text in enumerate(fields):
            fig.text(xs[i], y, text.replace("-", "−"), size=11.8, color=INK if i else color,
                     weight="normal" if i else "bold", ha="center" if i else "left")

    fig.text(.05, .084, "Volatility only cuts extra exposure when 14-day volatility exceeds 90-day volatility. "
             "Adaptive also scales back in drawdowns.", size=11, color=MUTED)
    fig.text(.05, .056, "Days summarize each run’s longest drawdown. Dots show unfinished drawdowns "
             "at 36 months, which can last longer.", size=11, color=MUTED)
    fig.text(.05, .028, "The guide marks the largest decline in 4× Calmar between adjacent groups of seven starts. Some durations overlap.",
             size=11, color=MUTED)
    fig.savefig(folder / "adaptive.png", dpi=165)


if __name__ == "__main__":
    draw()
