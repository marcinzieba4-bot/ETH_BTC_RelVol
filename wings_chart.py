"""Settlement equity and the complete monthly P&L calendar for 10% call spreads."""
import calendar
from pathlib import Path

import pandas as pd
from matplotlib.colors import to_rgb
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from matplotlib.ticker import FuncFormatter

RESULTS = Path(__file__).parent / "results"
INK, MUTED, GRID = "#142D43", "#496075", "#D7E1E9"
POS, NEG = "#006D61", "#AE3E24"
SOURCES = {"bid_ask": ("Bid / ask quotes", "#325D8B"),
           "last_trade": ("Last trades", "#705697"),
           "marks": ("Reconstructed marks", "#00766B")}


def dollars(value):
    return ("−" if value < 0 else "+") + f"${abs(value):,.0f}"


def draw(folder=RESULTS):
    data = pd.read_csv(folder/"wings_monthly.csv", parse_dates=["entry", "expiry"])
    stats = pd.read_csv(folder/"wings_summary.csv").set_index("sample").loc["composite"]
    days = pd.DatetimeIndex([data.entry.iloc[0], *data.expiry])
    equity = [data.equity.iloc[0]-data.pnl.iloc[0], *data.equity]
    fig = Figure(figsize=(13.2, 11.6), facecolor="white")

    def label(x, y, text, size=11, color=INK, bold=False, align="left"):
        fig.text(x, y, text, fontsize=size, color=color, ha=align, va="center",
                 weight="bold" if bold else "normal", parse_math=False)

    def rule(y):
        fig.add_artist(Line2D([.05, .95], [y, y], transform=fig.transFigure, lw=1, color=GRID))

    label(.05, .963, "ETH / BTC     •     SLOW FOUR-HOUR MACD     •     MONTHLY EXPIRIES", 11, MUTED, True)
    label(.95, .963, f"{days[0]:%d %b %Y} – {days[-1]:%d %b %Y}", 11, MUTED, True, "right")
    label(.048, .918, "Monthly call spreads with 10% OTM wings", 24, INK, True)
    label(.05, .878, "Buy the ATM call and sell the upper call on the expected winner. Reverse both legs on the other asset.", 13, MUTED)
    rule(.85)
    for x, name, value in [
        (.05, "Net P&L", dollars(stats.net)), (.232, "Total return", f"{stats.return_pct:.1f}%"),
        (.412, "Max drawdown", f"{abs(stats.max_dd_pct):.1f}%"), (.604, "Calmar", f"{stats.calmar:.2f}"),
        (.758, "Time below starting high", f"{int(stats.end_below_peak_days):,} days")]:
        label(x, .825, name, 11, MUTED)
        label(x, .792, value.replace("-", "−"), 18, INK, True)
    rule(.762)

    label(.05, .732, "Account equity at each settlement", 15, INK, True)
    label(.95, .732, "Three pricing sources, one continuous balance", 11.3, MUTED, False, "right")
    left, width = .111, .839
    ax = fig.add_axes([left, .467, width, .197])
    ax.set_xlim(days[0], days[-1])
    ax.set_ylim(10000, 20500)
    ax.set_yticks(range(10000, 21000, 2000))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda n, _: f"${n:,.0f}"))
    ax.grid(axis="y", color=GRID, lw=.9)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, pad=10, colors=MUTED, labelsize=10.4)
    for source, part in data.groupby("source", sort=False):
        name, color = SOURCES[source]
        i, j = part.index[0], part.index[-1]+1
        x = left + width*((days[i]-days[0])+(days[j]-days[i])/2)/(days[-1]-days[0])
        label(x, .69, f"{name}   {dollars(part.pnl.sum())}", 11, color, True, "center")
        ax.axvspan(days[i], days[j], color=color, alpha=.05, lw=0)
        if i:
            ax.axvline(days[i], color=GRID, lw=1.5)
        ax.step(days[i:j+1], equity[i:j+1], where="post", color=color, lw=2.4)
    ticks = [0, *[i for i, d in enumerate(days) if d.month == 1], len(days)-1]
    ax.set_xticks(days[ticks], [days[t].strftime("%b %y") for t in ticks])
    for i, dx, dy, align, color in [(int(data.equity.idxmin())+1, 0, -16, "center", NEG),
                                    (len(days)-1, -3, 10, "right", POS)]:
        ax.scatter(days[i], equity[i], color=color, zorder=5, s=35, clip_on=False)
        ax.annotate(f"${equity[i]:,.0f}", (days[i], equity[i]), xytext=(dx, dy),
                    textcoords="offset points", color=color, size=11, weight="bold", ha=align)

    label(.05, .405, "Net P&L by expiry month", 15, INK, True)
    label(.95, .405, f"USD    •    {int(stats.wins)} profitable months out of {int(stats.n)}", 11.3, MUTED, False, "right")
    years = sorted(set(data.expiry.dt.year))
    dx, dy = .064, .032
    for j in range(12):
        label(.116+(j+.5)*dx, .371, calendar.month_abbr[j+1], 10.5, MUTED, True, "center")
    label(.949, .371, "Total", 10.5, MUTED, True, "right")
    for i, year in enumerate(years):
        year_data = data[data.expiry.dt.year == year]
        y = .341-i*dy
        label(.05, y, str(year), 11, INK, True)
        for row in year_data.itertuples():
            x = .116+(row.expiry.month-.5)*dx
            value = row.pnl
            ink = POS if value >= 0 else NEG
            scale = min(1., (abs(value)/1100)**.68)
            tint = .055 + .92*scale
            bg = tuple(1-(1-channel)*tint for channel in to_rgb(ink))
            fig.add_artist(Rectangle((x-dx/2+.001, y-dy/2+.001), dx-.002, dy-.002,
                                     color=bg, lw=0, transform=fig.transFigure))
            text = f"{value:+,.0f}".replace("-", "−")
            label(x, y, text, 10.1, "white" if tint > .68 else INK, True, "center")
        total = year_data.pnl.sum()
        label(.949, y, dollars(total), 10.5, POS if total >= 0 else NEG, True, "right")
    rule(.088)
    label(.05, .063, "Fixed $10,000 per asset on $20,000 starting equity. Includes 3 bp per leg and trading and delivery fees.", 10.8, MUTED)
    label(.05, .04, "Entries moved from the first of the month to the last Friday in July 2022. The final 24 months use estimated marks.", 10.8, MUTED)
    label(.05, .017, "This combined history is illustrative. Intramonth drawdowns, collateral and liquidation are excluded.", 10.8, MUTED)
    fig.savefig(folder/"wings.png", dpi=165)


if __name__ == "__main__":
    draw()
