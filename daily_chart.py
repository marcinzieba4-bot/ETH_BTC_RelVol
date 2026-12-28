"""Draw results/daily.png: both daily accounts since 2019 and their drawdowns."""
from datetime import date

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

import cta
import daily

bars = daily.load()
paths = {rule: daily.simulate(bars, cta.macd_line(bars), **options)[1] for rule, options in daily.RULES}
days = [p["day"] for p in paths["fixed"]]
rows = [dict(fixed_btc=a["equity"], recovery_btc=b["equity"]) for a, b in zip(paths["fixed"], paths["recovery"])]
fig, (top, low) = plt.subplots(2, 1, figsize=(11, 7), sharex=True, height_ratios=(2, 1), layout="constrained")
for key, name, color, width in (("recovery_btc", "Recovery sizing, up to 2×", "#8a94a0", 1.3), ("fixed_btc", "Fixed size", "#257de0", 1.8)):
    values, high, fall = [float(r[key]) for r in rows], 1., []
    for v in values:
        high = max(high, v)
        fall.append(100 * (v / high - 1))
    top.plot(days, values, color=color, lw=width)
    low.plot(days, fall, color=color, lw=width)
    top.annotate(f"{name}\n{values[-1]:.2f} BTC", (days[-1], values[-1]), xytext=(6, 0), textcoords="offset points", va="center", fontsize=9, color="#52514e")
top.axvline(date(2023, 1, 1), color="#c9c8c4", lw=1)
low.axvline(date(2023, 1, 1), color="#c9c8c4", lw=1)
top.text(date(2023, 1, 15), top.get_ylim()[1], "2023", va="top", fontsize=9, color="#52514e")
top.set_title("Daily MACD line crossing zero, ETH/BTC: gains before 2023, flat since", loc="left", fontsize=12, fontweight="bold")
top.set_ylabel("Account, BTC")
low.set_ylabel("Below previous high, %")
for ax in (top, low):
    ax.grid(axis="y", color="#ecebe8", lw=.8)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(length=0)
fig.savefig("results/daily.png", dpi=150)
