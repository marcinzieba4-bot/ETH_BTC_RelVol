"""Show the recovery, return and drawdown tradeoff for three exit policies."""

from pathlib import Path

import pandas as pd
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

RESULTS = Path(__file__).parent / "results"
INK, MUTED, GRID = "#162940", "#495E73", "#DCE4EB"
TEAL, BLUE, RUST = "#008270", "#2848B8", "#B74911"
SCHEMES = {
    "fixed": "Fixed",
    "loss2": "Loss-based 2×",
    "double2": "Doubling 2×",
    "loss4": "Loss-based 4×",
    "double4": "Doubling 4×",
}
FRAMES = {"H4": "Four-hour", "D1": "Daily"}
MODES = {"hold": "Hold", "wait": "Wait", "resume": "Resume"}


def observations(folder):
    cases = pd.read_csv(folder / "recovery_summary.csv")
    focus = cases.loc[(cases.cost_bp == 3) & (cases["fill"] == "touch")]
    ordered = pd.MultiIndex.from_product([SCHEMES, FRAMES, MODES],
                                         names=["model", "timeframe", "mode"])
    stats = focus.set_index(ordered.names).reindex(ordered)
    if stats[["return_pct", "restored_30d_pct", "max_dd_pct"]].isna().any().any():
        raise ValueError("Missing recovery, return or drawdown observations at 3 bp per fill")
    return stats


def percent(value, signed=True):
    return (f"{value:+.1f}%" if signed else f"{value:.1f}%").replace("-", "−")


def draw(folder=RESULTS):
    stats = observations(folder)
    fig = Figure(figsize=(12.5, 10.1), facecolor="white")

    def rule(y, x0=.05, x1=.95):
        fig.add_artist(Line2D([x0, x1], [y, y], color=GRID, lw=1, transform=fig.transFigure))

    fig.text(.05, .949, "ETH / BTC    •    BINANCE PERPETUAL", size=11, weight="bold", color=MUTED)
    fig.text(.95, .949, "1 JUN 2023  –  17 DEC 2026", size=11, ha="right", weight="bold", color=MUTED)
    fig.text(.048, .895, "Loss recovery and returns after taking profit", size=23, weight="bold", color=INK)
    fig.text(.05, .855, "Backtest starting with 1 BTC  ·  Target fills assumed on touch  ·  "
             "Net of funding and 3 bp per fill", size=13, color=MUTED)

    # Read each row across. Recovery spans 0–100%, and net returns share one zero line.
    detail = stats.loc["double2"]
    recovery = fig.add_axes([.240, .522, .139, .248])
    returns = fig.add_axes([.55, .522, .185, .248])
    for ax in (recovery, returns):
        ax.set_ylim(6.1, -.6)
        ax.set_axis_off()
    recovery.set_xlim(0, 100)
    returns.set_xlim(min(0, detail.return_pct.min()), max(0, detail.return_pct.max()))
    returns.axvline(0, color="#8D9CAD", lw=1)
    fig.text(.05, .792, "Doubling 2×", size=14, weight="bold", color=INK)
    for x, label, color in ((.375, "30-day recovery", TEAL), (.666, "Net return", BLUE),
                             (.889, "Max drawdown", INK)):
        fig.text(x, .792, label, size=12, ha="center", color=color, weight="bold")
    for j, ((frame, mode), row) in enumerate(detail.iterrows()):
        bar_y = j + (.5 if j >= 3 else 0)
        y = .522 + .248 * (6.1 - bar_y) / 6.7 - .005
        if mode == "hold":
            fig.text(.05, y, FRAMES[frame], size=11.5, color=INK, weight="bold")
        fig.text(.153, y, MODES[mode], size=11.5, color=INK)
        recovery.barh(bar_y, 100, height=.49, color="#E7F2F1")
        recovery.barh(bar_y, row.restored_30d_pct, height=.49, color=TEAL)
        fig.text(.44, y, percent(row.restored_30d_pct, False), ha="right",
                 size=11.5, weight="bold", color=TEAL)
        fig.text(.514, y, f"{row.restored_30d:.0f}/{row.eligible_30d:.0f}", ha="right",
                 size=10.5, color=MUTED)
        color = BLUE if row.return_pct >= 0 else RUST
        returns.barh(bar_y, row.return_pct, height=.49, color=color)
        fig.text(.81, y, percent(row.return_pct), ha="right", size=11.5, weight="bold", color=color)
        fig.text(.889, y, percent(row.max_dd_pct), ha="center", size=11.5, color=INK)
    rule(.646)

    fig.text(.05, .468, "Net returns", size=14, weight="bold", color=INK)
    for i, frame in enumerate(FRAMES):
        x0 = .289 + .366*i
        fig.text(x0+.117, .468, FRAMES[frame], ha="center", size=13, weight="bold", color=INK)
        rule(.452, x0-.055, x0+.289)
        for k, mode in enumerate(MODES):
            x = x0+.117*k
            fig.text(x, .425, MODES[mode], ha="center", color=MUTED, size=11.5, weight="bold")
            for j, model in enumerate(SCHEMES):
                val = stats.loc[(model, frame, mode), "return_pct"]
                fig.text(x, .386 - j*.041, percent(val), ha="center", size=12,
                         color=INK if val >= 0 else RUST)
    for j, label in enumerate(SCHEMES.values()):
        y = .386 - j*.041
        rule(y+.025)
        fig.text(.05, y, label, size=11.5, color=INK)

    fig.text(.05, .16, "Hold keeps the position until the signal changes. Wait takes profit "
             "once the previous loss is covered and stays flat", size=11.5, color=MUTED)
    fig.text(.05, .131, "until the next signal change. Resume covers the new entry fee and immediately "
             "reopens at 0.25 BTC.", size=11.5, color=MUTED)
    fig.text(.05, .081, "Recovery counts show how often the balance regained its pre-loss level "
             "within 30 days, after immediate re-entry costs.", size=11.5, color=MUTED)
    fig.text(.05, .052, "The denominator includes only losses with a full 30-day observation window. Windows can overlap.",
             size=11.5, color=MUTED)
    fig.savefig(folder / "recovery.png", dpi=165)


if __name__ == "__main__":
    draw()
