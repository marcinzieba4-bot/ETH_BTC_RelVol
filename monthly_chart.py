"""Settlement results for slow H4 directional options at monthly expiries."""

from pathlib import Path

import pandas as pd
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter, MaxNLocator

RESULTS = Path(__file__).parent / "results"
INK, MUTED, GRID = "#162940", "#495E73", "#DCE4EB"
SERIES = {
    "short_pair": ("Sell both options", "#B74911"),
    "call_pair": ("Long / short calls", "#1266BE"),
}
SIGNALS = {
    "up": ("↑   Up", "#00795C", "Sell ETH put and BTC call", "Buy ETH call and sell BTC call"),
    "down": ("↓   Down", "#754996", "Sell ETH call and BTC put", "Sell ETH call and buy BTC call"),
}


def observations(folder):
    data = pd.read_csv(folder / "monthly_trades.csv", parse_dates=["entry", "expiry"])
    atm = data.loc[(data.slip_bp == 3) & (data.otm_pct == 0) & data.structure.isin(SERIES)]
    table = atm.pivot(index=["entry", "expiry", "signal"], columns="structure", values="pnl")
    table = table.reindex(columns=SERIES).reset_index().sort_values("expiry")
    if (table.empty or table.isna().any().any() or table.expiry.duplicated().any()
            or not table.signal.isin(SIGNALS).all() or (table.entry >= table.expiry).any()):
        raise ValueError("Expected one matched pair of ATM results per expiry")
    return table


def dollars(value):
    return ("−" if value < 0 else "") + f"${abs(value):,.0f}"


def draw(folder=RESULTS):
    data = observations(folder)
    dates = pd.DatetimeIndex([data.entry.iloc[0], *data.expiry])
    cumulative = pd.concat([pd.DataFrame([{k: 0. for k in SERIES}]), data[list(SERIES)]],
                           ignore_index=True).cumsum()
    cumulative.index = dates

    fig = Figure(figsize=(12.5, 10.1), facecolor="white")
    fig.text(.05, .949, "ETH / BTC    •    SLOW FOUR-HOUR MACD (72, 156, 54)",
             size=11, weight="bold", color=MUTED)
    fig.text(.95, .949, "DERIBIT    •    MONTHLY EXPIRIES", size=11,
             weight="bold", ha="right", color=MUTED)
    fig.text(.048, .891, "Two ways to trade the ETH/BTC signal with options",
             size=21, weight="bold", color=INK)
    fig.text(.05, .852, f"{len(data)} monthly settlements  ·  $10,000 index notional per asset  ·  "
             "At the money", size=13, color=MUTED)

    fig.text(.05, .796, "Signal at entry", size=12, weight="bold", color=INK)
    for x, (name, color) in zip((.239, .593), SERIES.values()):
        fig.add_artist(Line2D([x, x+.026], [.802]*2, color=color, lw=2.7,
                              solid_capstyle="round", transform=fig.transFigure))
        fig.text(x+.034, .796, name, size=12, weight="bold", color=color)
    for y, (name, color, short, calls) in zip((.752, .711), SIGNALS.values()):
        fig.add_artist(Line2D([.05, .95], [y+.026]*2, color=GRID, lw=.9, transform=fig.transFigure))
        fig.text(.05, y, name, size=12, color=color, weight="bold")
        fig.text(.239, y, short, size=12, color=INK)
        fig.text(.593, y, calls, size=12, color=INK)

    fig.text(.05, .651, "Cumulative net P&L at settlement", size=14, weight="bold", color=INK)
    fig.text(.95, .652, f"{dates[0]:%d %b %Y} – {dates[-1]:%d %b %Y}", size=11,
             weight="bold", ha="right", color=MUTED)
    ax = fig.add_axes([.144, .38, .806, .252])
    ax.set_xlim(dates[0], dates[-1])
    ax.spines[:].set_visible(False)
    ax.margins(y=.10)
    ax.yaxis.set_major_locator(MaxNLocator(nbins=5, steps=[1, 2, 2.5, 5, 10]))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _: dollars(value)))
    ax.grid(axis="y", color=GRID, lw=.9)
    ax.grid(axis="x", color=GRID, lw=.55)
    ax.axhline(0, color="#95A3B4", lw=1.1)
    ax.tick_params(length=0, pad=9, colors=MUTED, labelsize=10.5)
    ax.set_axisbelow(True)
    for key, (_, color) in SERIES.items():
        ax.step(dates, cumulative[key], where="post", marker="o", ms=4.8,
                lw=2, color=color, clip_on=False)

    # Highlight shared downside only when the two worst expiries coincide.
    worst = data.nsmallest(2, "short_pair").sort_values("expiry")
    if (len(worst) == 2 and set(worst.index) == set(data.nsmallest(2, "call_pair").index)
            and (worst[list(SERIES)] < 0).all().all()):
        for expiry in worst.expiry:
            ax.axvspan(expiry-pd.Timedelta(days=5), expiry+pd.Timedelta(days=5),
                       color="#ECE8F7", zorder=-1)
        names = " and ".join(d.strftime("%b %Y") for d in worst.expiry)
        ax.text(.987, .91, f"Two worst expiries for both strategies  ·  {names}",
                transform=ax.transAxes, ha="right", color=INK, size=11, weight="bold",
                bbox=dict(fc="white", ec="none", pad=3))
        totals = "     ".join(f"{label}  {dollars(worst[key].sum())}"
                              for key, (label, _) in SERIES.items())
        ax.text(.987, .82, totals, transform=ax.transAxes, ha="right", color=MUTED, size=11,
                parse_math=False,
                bbox=dict(fc="white", ec="none", pad=3))

    # Align each signal with the expiry of the trade it opened.
    for expiry, signal in zip(data.expiry, data.signal):
        label, color, *_ = SIGNALS[signal]
        ax.text(expiry, -.082, label[0], transform=ax.get_xaxis_transform(),
                ha="center", va="center", color=color, size=13, weight="bold")
    ax.text(0, -.082, "Entry signal", ha="right", va="center",
            transform=ax.transAxes, size=10.5, weight="bold", color=MUTED)
    n = len(data)
    ticks = [dates[round(n*i/min(n, 8))] for i in range(min(n, 8)+1)]
    ax.set_xticks(ticks, [d.strftime("%b %Y") for d in ticks])
    ax.tick_params(axis="x", pad=28)

    columns = ("Strategy", "Net P&L", "Mean / month", "Wins", "Worst month", "Max drawdown")
    positions = (.05, .286, .436, .566, .702, .877)
    for j, (x, label) in enumerate(zip(positions, columns)):
        fig.text(x, .247, label, size=11.6, weight="bold", color=INK, ha="center" if j else "left")
    for y, (key, (name, color)) in zip((.199, .15), SERIES.items()):
        fig.add_artist(Line2D([.05, .95], [y+.029]*2, color=GRID, lw=.9, transform=fig.transFigure))
        pnl = data[key]
        path = cumulative[key]
        cells = (name, dollars(path.iloc[-1]), dollars(pnl.mean()), f"{(pnl > 0).sum()} / {n}",
                 dollars(pnl.min()), dollars((path-path.cummax()).min()))
        for j, (x, value) in enumerate(zip(positions, cells)):
            fig.text(x, y, value, size=11.8, weight="bold" if j < 2 else "normal",
                     color=INK if j else color, ha="center" if j else "left")

    fig.text(.05, .096, "Enter on the last Friday at 09:00 UTC and hold until 08:00 UTC on the last Friday of the following month.",
             size=11.2, color=MUTED)
    fig.text(.05, .071, "Estimated Deribit marks with 3 bp slippage per leg plus trading and delivery fees.",
             size=11.2, color=MUTED)
    fig.text(.05, .046, "Each arrow shows the signal used for the trade settling on that date. "
             "Drawdowns use monthly settlements only.", size=11.2, color=MUTED)
    fig.text(.05, .021, "Both strategies include an uncovered short call. Losses before expiry "
             "and margin requirements can be much larger.", size=11.2, color=MUTED)
    fig.savefig(folder / "monthly.png", dpi=165)


if __name__ == "__main__":
    draw()
