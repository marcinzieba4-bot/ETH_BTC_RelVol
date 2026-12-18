"""Audit calendar P&L and trades following losses on the ETHBTC signal line."""

from pathlib import Path

import pandas as pd
from matplotlib.figure import Figure
from matplotlib.ticker import FormatStrFormatter, MaxNLocator, PercentFormatter

RESULTS = Path(__file__).parent / "results"
INK, MUTED, GRID = "#162940", "#495E73", "#DCE4EB"
SCHEMES = {
    "fixed": ("Fixed", "#34465E"),
    "loss2": ("Loss-based 2×", "#2848B8"),
    "double2": ("Doubling 2×", "#AB4E92"),
}


def observations(folder):
    daily = pd.read_csv(folder / "signal_daily.csv", parse_dates=["day"]).set_index("day").sort_index()
    equity = daily[list(SCHEMES)]
    if equity.empty or equity.isna().any().any():
        raise ValueError("Missing daily closing equity")
    # Difference the marked balances to split trades spanning a year boundary.
    marks = equity.groupby(equity.index.year).last()
    annual = marks - marks.shift(fill_value=1.0)

    ledger = pd.read_csv(folder / "signal_trades.csv", parse_dates=["entry_day", "exit_day"])
    ledger = ledger.loc[ledger.sizing.eq("loss2")].sort_values("entry_day")
    pairs = ledger.loc[ledger.previous_net_btc.lt(0)].copy()
    if pairs.empty or not pairs.notional.gt(0).all():
        raise ValueError("Expected positive entry notionals on trades after losses")
    pairs["loss"] = -pairs.previous_net_btc
    pairs["next_return"] = pairs.pnl / pairs.notional
    # Rank first so the optional plotting dependencies suffice for Spearman's rho.
    rho = pairs.loss.rank().corr(pairs.next_return.rank())
    return equity.index[0], equity.index[-1], annual, pairs, rho


def draw(folder=RESULTS):
    start, end, annual, pairs, rho = observations(folder)
    fig = Figure(figsize=(12.5, 10.1), facecolor="white")
    fig.text(.05, .949, "ETH / BTC    •    MACD SIGNAL LINE", size=11, weight="bold", color=MUTED)
    fig.text(.95, .949, f"{start:%d %b %Y}  –  {end:%d %b %Y}", size=11, ha="right", color=MUTED)
    fig.text(.048, .895, "Yearly P&L and trades following a loss", size=23, weight="bold", color=INK)
    fig.text(.05, .855, "Binance perpetual backtest  ·  Starting equity of 1 BTC  ·  "
             "Net of funding and trading costs", size=13, color=MUTED)

    bars = fig.add_axes([.103, .541, .847, .23])
    scatter = fig.add_axes([.103, .1, .847, .272])
    for ax in (bars, scatter):
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=9, colors=MUTED, labelsize=11)
        ax.grid(axis="y", color=GRID, lw=.9)
        ax.set_axisbelow(True)
        ax.axhline(0, color="#8D9CAD", lw=1.15, zorder=1.6)
        ax.yaxis.set_major_locator(MaxNLocator(nbins=7, steps=[1, 2, 2.5, 5, 10]))
        ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))

    fig.text(.05, .806, "P&L as a share of starting equity", size=14, weight="bold", color=INK)
    fig.text(.05, .778, "Includes unrealized P&L at each year-end.", size=11.5, color=MUTED)
    labels = [str(year) for year in annual.index]
    if (start.month, start.day) != (1, 1):
        labels[0] = f"{start.day} {start:%b} – 31 Dec {start.year}"
    if (end.month, end.day) != (12, 31):
        labels[-1] = f"1 Jan – {end.day} {end:%b %Y}"
    bars.set_xticks(range(len(labels)), labels)
    bars.margins(x=.04, y=.15)
    for i, (key, (name, color)) in enumerate(SCHEMES.items()):
        group = bars.bar([j + (i-1)*.254 for j in range(len(annual))],
                         annual[key], width=.22, label=name, color=color)
        values = [f"{v:+.1%}".replace("-", "−") for v in annual[key]]
        bars.bar_label(group, labels=values, padding=4, color=color, size=10.5, weight="bold")
    bars.legend(loc="lower right", bbox_to_anchor=(1, 1.09), ncol=3, borderaxespad=0,
                frameon=False, handlelength=1.1, columnspacing=1.5, fontsize=11, labelcolor=INK)

    fig.text(.05, .435, "Next trade after a loss   /   Loss-based 2×", size=14, weight="bold", color=INK)
    note = f"{len(pairs)} pairs  ·  Spearman ρ = {rho:+.3f}".replace("-", "−")
    if pairs.exit_at.eq("close").any():
        note += f"  ·  Includes the final trade marked at the {end.day} {end:%b %Y} close."
    fig.text(.05, .402, note, size=11.5, color=MUTED)
    for direction, label, color, marker in ((1, "Next long", "#008270", "o"),
                                             (-1, "Next short", "#B74911", "v")):
        side = pairs.loc[pairs.direction == direction]
        scatter.scatter(side.loss, side.next_return, s=64, marker=marker, color=color,
                        edgecolors="white", linewidths=.9, label=f"{label} ({len(side)})", zorder=3)
    scatter.legend(loc="lower right", bbox_to_anchor=(1, 1.16), frameon=False, ncol=2,
                   borderaxespad=0, handletextpad=.3, columnspacing=1.3, labelcolor=INK, fontsize=11)
    scatter.set_xlim(0, max(.05, pairs.loss.max()*1.08))
    scatter.margins(y=.1)
    scatter.xaxis.set_major_formatter(FormatStrFormatter("%.3f"))
    scatter.grid(axis="x", color=GRID, lw=.6)
    scatter.set_xlabel("Previous net loss in BTC", size=12, color=INK, labelpad=10)
    scatter.set_ylabel("Net return on entry notional", size=12, color=INK, labelpad=10)
    # A loss of 0.25 BTC × 5% adds the full 0.25 BTC of extra exposure.
    cap = .25 * .05
    scatter.axvline(cap, ls=(0, (4, 3)), color="#77889B", lw=1.2)
    scatter.text(cap+.00065, .92, "2× cap at 0.0125 BTC", color=MUTED, size=10.5,
                 transform=scatter.get_xaxis_transform())
    fig.savefig(folder / "audit.png", dpi=165)


if __name__ == "__main__":
    draw()
