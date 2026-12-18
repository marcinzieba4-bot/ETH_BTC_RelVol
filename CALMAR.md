# ETH/BTC — Calmar ratio and recovery time

**Best historical balance — slow four-hour MACD, double after losses up to 4× base, then resume at base after recovery.** It ranked second of 45 on full-period Calmar (0.576), first on average recovery time capped at 90 days (18.9 days) and tied for the shortest maximum time below an account high (360 days). It earned **25.86% in BTC**, or **6.70% annualized**.

**I would paper test the same rule with a 2× cap alongside it.** A later start more than doubled the 4× strategy's drawdown. The 2× cap limited the damage and recovered the typical loss just as quickly in that test.

[Comparison chart](results/calmar.png) · [Rankings and costs](results/calmar.csv) · [Fresh starts](results/calmar_starts.csv) · [Trade ledger](results/calmar_slow_trades.csv) · [Recovery times](results/calmar_slow_losses.csv)

## Which rule wins each comparison?

Binance ETHBTC perpetual, 1 June 2023 through 17 December 2026 UTC. Results include historical funding and 3 basis points per fill. The primary test assumes a resting order fills when the price touches the target. The multiplier caps the size of the next order relative to the base. Rows labeled only with a multiplier use doubling.

| Signal and sizing | Exit | Full Calmar | 36m Calmar | BTC CAGR | Max drawdown | Median loss recovery | Recovered in 30 days | Longest below peak |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **Slow H4 4×** | **Resume** | **0.576** | 0.566 | 6.70% | −11.62% | **3.5 days** | 14/17 | **360 days** |
| Slow H4 loss-based 4× | Resume | 0.571 | 0.579 | 7.05% | −12.35% | 4.3 days | 14/17 | 360 days |
| Daily loss-based 4× | Resume | 0.569 | 0.587 | 6.61% | −11.62% | 6.0 days | 14/17 | ≥480 days |
| Daily 4× | Wait | 0.508 | **0.603** | 4.77% | −9.39% | 3.0 days | 9/11 | ≥480 days |
| H4 4× | Wait | 0.103 | 0.045 | 2.04% | −19.83% | **1.3 days** | 63/92 | ≥508 days |
| Slow H4 4× | Hold | **0.598** | 0.536 | 18.24% | −30.48% | >90 days | 0/16 | ≥480 days |
| Slow H4 2× | Resume | 0.375 | 0.349 | 5.29% | −14.10% | 4.5 days | 13/17 | 391 days |
| Slow H4 fixed | Resume | 0.367 | 0.360 | 4.35% | −11.84% | 17.7 days | 10/17 | 391 days |

- **Highest full-period Calmar.** Holding the larger slow H4 position until reversal earned 81.19% in BTC. Only 5 of 16 eligible losses recovered within 90 days. The gain in Calmar over Resume was 0.022.
- **Highest trailing 36-month Calmar.** Daily 4× Wait had a fast median and a shallower drawdown. It had just 11 eligible losses. The result weakened sharply with a fresh start or less frequent exit checks.
- **Shortest median wait.** Standard H4 4× Wait usually recovered in 32 hours. Long waits raised its 90-day capped average to 27 days. Raising costs to 10 bp per fill turned a 7.44% gain into a 9.28% loss.

**Account recovery takes much longer.** For slow H4 4× Resume, 14 of 17 eligible losses recovered in a month, yet the account took 360 days to regain its August 2025 high. It finished 1.72% below a later high set 97 days earlier. A target covers one loss. Other losses and unrealized gains given back can leave the account underwater. A ≥ sign identifies a drawdown still open at the cutoff, with days rounded.

![Calmar versus median time to recover a realized loss for all 45 strategies](results/calmar.png)

## Why the 4× result is fragile

**Starting a new account changed the outcome.** The conventional trailing calculation carries the existing account into 18 December 2023. Starting a new account on that same date with the same warmed-up signal changed the entry price on the first short. The existing account closed that short for a gain. The new account lost on it, doubled into the next loss and then traded at the cap. Its first four losses consumed 23.47% of starting capital.

| Slow H4 Resume | Full period Calmar | Trailing 36m Calmar | Fresh 36m Calmar | Fresh max drawdown | Fresh median recovery |
|---|---:|---:|---:|---:|---:|
| 4× doubling | 0.576 | 0.566 | 0.144 | −25.70% | 17.7 days |
| 2× doubling | 0.375 | 0.349 | 0.239 | −17.72% | 17.7 days |
| Fixed | 0.367 | 0.360 | 0.330 | −12.87% | 25.3 days |

Across eight overlapping three-year starts, slow H4 4× Resume ranged from **0.144 to 0.712** Calmar. The three November and December starts all fell below 0.18. Daily 4× Wait fell from 0.603 with the account carried forward to **−0.040** on the latest fresh start. The eight windows share most of their observations.

**Two of 27 trends generated 93% of the profit.** The December 2024–May 2025 short and July–September 2025 long produced 0.2405 BTC of the 0.2586 BTC gain for slow H4 4× Resume. Grouping a target and its re-entry together prevents counting one trend twice. The other 25 trends contributed 0.0181 BTC combined, holding subsequent trade sizes unchanged.

**Execution matters.** At 10 bp per fill, slow H4 4× Resume retained 0.549 Calmar and a 6-day median. At 3 bp, requiring price to pass the target by a tick left its result unchanged. Checking targets only at four-hour opens changed which trades won. Under that separate rule, slow H4 loss-based 4× Resume reached 0.649 Calmar with a 6.7-day median, while daily 4× Wait fell to 0.126 with an 18-day median. Historical bars cannot guarantee queue position or an immediate re-entry at the target price.

## Rules and measurement

1. **Signal.** Trade long above zero and short below zero on the last completed MACD **signal line**, flat at zero. Standard H4 and daily use (12, 26, 9) on their own spot closes. Slow H4 uses (72, 156, 54) to approximate the daily lookback while updating every four hours. Enter at the next perpetual open.
2. **Size.** Begin with 1 BTC and 0.25 BTC base notional. Use one loss sequence across both directions. Double after each loss up to 0.50 BTC or 1 BTC. A 4× cap refers to four times the base order. Loss-based sizing instead adds the last net loss divided by a 5% reference move to the base, subject to the same cap. Reset after a win or breakeven.
3. **Exit.** After a loss, close the next position once its profit net of fees and funding covers the last net loss. **Resume** also covers the re-entry fee and immediately reopens at base in the same direction. **Wait** stays flat until the signal changes. A reversal before the target closes the trade and updates sizing from its result. **Hold** skips the target and trades only on signal changes.
4. **Calmar.** Divide annualized compound BTC growth by the absolute maximum peak-to-trough drawdown over the same period. Use 365.25 days per year and four-hour closing equity, including the opening balance. Intrabar drawdowns may be larger. The 36-month window starts at 00:00 UTC on 18 December 2023 and ends at 00:00 UTC on 18 December 2026. Its high-water mark resets at the opening balance. Fresh accounts restart at 1 BTC with no positions or losses. The start-date test uses each available first of the month and the latest possible 36-month start.
5. **Recovery.** Time runs from a realized loss until a later exit restores the pre-loss balance after any immediate entry fee. The median uses all losses with 90 days of follow-up. Later or unresolved losses rank last and contribute 90 days to the capped mean. The 30-day rate uses all losses with 30 days of follow-up. Losses can overlap. A forced exit at cutoff contributes to returns only. Intrabar targets use the end of the four-hour interval as the timestamp.

This comparison extends the [30 original recovery tests](RECOVERY.md) with the [slower H4 signal](H4.md), including new Wait and Resume combinations. The rankings are exploratory and use the same market history throughout. The [weekly option trades](REVERSE.md) use dollar profit per expiry without a comparable BTC equity and collateral series, so they are excluded.

## Reproduce

Run `python calmar.py` from the repository root using the saved market data. Run `python calmar_chart.py` with [chart dependencies](requirements-charts.txt) and `python -m unittest -q` for the checks. The results CSV ranks 45 primary variants separately at each cost. Rows with `fill=through` and `fill=open` are execution sensitivity checks. A blank recovery median indicates that the median exceeded the 90-day horizon.
