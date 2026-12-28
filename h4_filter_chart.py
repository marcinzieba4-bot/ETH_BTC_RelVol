"""Draw results/h4_filter.png: the fast and slow filtered rules since 2023."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from h4_filter import EMA, FAST, SLOW, decide, load, run, stamp

m, start = load(), stamp(2023, 1, 1)
time = m.time[np.searchsorted(m.time, start):] + np.timedelta64(4, "h")
fig, (top, low) = plt.subplots(2, 1, figsize=(11, 7), sharex=True, height_ratios=(2, 1), layout="constrained")
for name, setting, cap, color, width, shift in (("Slow 72/156/54, martingale", SLOW, 4, "#8a94a0", 1.3, -9), ("12/26/9, fixed 25%", FAST, 1, "#1baf7a", 1.3, 0),
                                                ("12/26/9, martingale", FAST, 4, "#257de0", 1.8, 9)):
    equity = run(m, decide(m, (*setting, EMA)), start, cap=cap).equity
    fall = 100 * (equity / np.maximum(np.maximum.accumulate(equity), 1) - 1)
    top.plot(time, equity, color=color, lw=width)
    low.plot(time, fall, color=color, lw=width)
    top.annotate(f"{name}\n{equity[-1]:.2f} BTC", (time[-1], equity[-1]), xytext=(6, shift), textcoords="offset points", va="center", fontsize=9, color="#52514e")
top.set_title("ETH/BTC four-hour MACD with EMA300: similar gain since 2023, a third of the drawdown at fast settings", loc="left", fontsize=12, fontweight="bold")
top.set_ylabel("Account, BTC")
low.set_ylabel("Below previous high, %")
for ax in (top, low):
    ax.grid(axis="y", color="#ecebe8", lw=.8)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(length=0)
fig.savefig("results/h4_filter.png", dpi=150)
