"""Fresh 36-month ETHBTC starts with prior-peak and last-loss exit targets."""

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
    "vol_only": ("Vol-adjusted 4×", "#00795C"),
}
EXITS = {"high": "High", "loss": "Last loss"}


def observations(folder):
    data = pd.read_csv(folder / "high_starts.csv", parse_dates=["start"])
    keep = ((data.horizon_months == 36) & (data.cost_bp == 3)
            & data.model.isin(SCHEMES) & data.exit_rule.isin(EXITS))
    rows = data.loc[keep].set_index(["start", "model", "exit_rule"])
    metrics = ["calmar", "max_dd_pct", "longest_drawdown_days", "longest_open"]
    dates = rows.index.unique("start").sort_values()
    paired = rows[metrics].reindex(pd.MultiIndex.from_product([dates, SCHEMES, EXITS],
                                                              names=rows.index.names))
    if paired.empty or paired.isna().any().any() or not paired.longest_open.isin([0, 1]).all():
        raise ValueError("Both exit rules and three sizing rules are required on every start date")
    return paired


def draw(folder=RESULTS):
    data = observations(folder)
    high = data.xs("high", level="exit_rule").unstack("model")
    dates = high.index
    fig = Figure(figsize=(12.5, 10.8), facecolor="white")
    fig.text(.05, .949, "ETH / BTC    •    FOUR-HOUR MACD (72, 156, 54)",
             size=11, weight="bold", color=MUTED)
    fig.text(.95, .949, "RESUME AFTER RECOVERY", size=11, ha="right", weight="bold", color=MUTED)
    fig.text(.048, .895, "Using the prior equity high as the exit target",
             size=22, weight="bold", color=INK)
    fig.text(.05, .856, f"{len(dates)} overlapping 36-month runs  ·  Each starts with 1 BTC  ·  "
             "Net of funding and 3 bp per fill", size=13, color=MUTED)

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
    if high.longest_open.any().any():
        fig.add_artist(Line2D([.626, .634, .642, .650], [.574]*4, ls="none", marker="o",
                              color=MUTED, ms=3, transform=fig.transFigure))
        fig.text(.665, .569, "Drawdown still open at cutoff", size=11.5, color=MUTED)
    else:
        fig.text(.95, .569, f"0 of {high.longest_open.size} longest drawdowns still open",
                 size=11.5, color=MUTED, ha="right")
    length.margins(y=.16)
    ratio.yaxis.set_major_formatter(FormatStrFormatter("%.2f"))
    length.set_xlabel(f"Account start date in {dates[0].year} (UTC)", labelpad=10, color=INK, size=12)

    for x, (key, (name, color)) in zip((.353, .563, .77), SCHEMES.items()):
        style = (0, (4, 3)) if key == "vol_only" else "-"
        fig.add_artist(Line2D([x, x+.028], [.806]*2, color=color, lw=2.2, ls=style,
                              solid_capstyle="round", transform=fig.transFigure))
        fig.text(x+.037, .801, name, size=12, weight="bold", color=color)
        ratio.plot(dates, high.calmar[key], color=color, lw=1.8, ls=style)
        # Keep observed lengths at their actual values. Draw unresolved
        # periods as dotted runs and completed periods as connected lines.
        days = high.longest_drawdown_days[key]
        ongoing = high.longest_open[key].astype(bool)
        length.plot(dates, days.where(~ongoing), color=color, ls=style,
                    lw=2.7 if key == "double4" else 1.65)
        single = ~ongoing & ongoing.shift(fill_value=True) & ongoing.shift(-1, fill_value=True)
        length.scatter(dates[single], days[single], color=color, s=12)
        parity = int(key == "vol_only")
        dots = ongoing & ((dates.dayofyear % 2 == parity) | ~ongoing.shift(fill_value=False)
                          | ~ongoing.shift(-1, fill_value=False))
        length.scatter(dates[dots], days[dots], color=color, linewidths=0, s=17, zorder=3)

    # Mark the step only when all three rules share the same largest decline.
    changes = high.calmar.diff().idxmin()
    if changes.nunique() == 1:
        shift = changes.iloc[0]
        for ax in (ratio, length):
            ax.axvline(shift, lw=1, color="#95A3B4", ls=(0, (3, 3)), zorder=1.5)
        ratio.annotate(f"Largest Calmar drop  ·  {shift.day} {shift:%b} start", (shift, .91),
                       xycoords=("data", "axes fraction"), xytext=(7, 0), textcoords="offset points",
                       va="top", fontsize=11, color=MUTED, bbox=dict(fc="white", ec="none", pad=1))

    # Pair both exit rules by account start and summarize the same cohort.
    fig.text(.05, .24, "Sizing", size=11.5, color=INK, weight="bold")
    for j, (key, (name, color)) in enumerate(SCHEMES.items()):
        y = .199 - .04*j
        fig.add_artist(Line2D([.05, .95], [y+.026]*2, color=GRID, lw=.9, transform=fig.transFigure))
        fig.text(.05, y, name, size=11.8, color=color, weight="bold")
    for i, label in enumerate(("Median Calmar", "Median max DD", "Median days", "Open at cutoff")):
        x = .285 + i * .193
        fig.text(x, .271, label, size=11.7, weight="bold", color=INK, ha="center")
        for dx, (rule, title) in zip((-.043, .043), EXITS.items()):
            weight = "bold" if rule == "high" else "normal"
            tone = INK if rule == "high" else MUTED
            fig.text(x+dx, .24, title, size=11, weight=weight, color=tone, ha="center")
            for j, key in enumerate(SCHEMES):
                sample = data.xs((key, rule), level=("model", "exit_rule"))
                values = (f"{sample.calmar.median():.3f}", f"{sample.max_dd_pct.median():.1f}%",
                          f"{sample.longest_drawdown_days.median():,.1f}",
                          f"{int(sample.longest_open.sum())}/{len(dates)}")
                fig.text(x+dx, .199 - .04*j, values[i].replace("-", "−"), ha="center",
                         size=11.5, color=tone, weight=weight)

    fig.text(.05, .081, "High targets the peak before the first loss. Last loss targets the latest "
             "realized loss. Both resume at base size.", size=11.2, color=MUTED)
    fig.text(.05, .054, "Days refer to each run’s longest drawdown. If still open at 36 months, "
             "the observed duration is a lower bound.", size=11.2, color=MUTED)
    old = data.xs("loss", level="exit_rule").unstack("model")
    gains = high.calmar.gt(old.calmar).sum()
    shorter = high.longest_drawdown_days.lt(old.longest_drawdown_days).sum().sum()
    fig.text(.05, .027, f"The high target shortened {shorter}/{len(dates)*len(SCHEMES)} longest waits. "
             f"Calmar rose on {gains.double2} starts for 2×, {gains.double4} for 4× and "
             f"{gains.vol_only} for vol-adjusted 4×.", size=11.2, color=MUTED)
    fig.savefig(folder / "high.png", dpi=165)


if __name__ == "__main__":
    draw()
