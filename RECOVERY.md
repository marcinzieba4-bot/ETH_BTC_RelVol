# Taking profit when the previous ETH/BTC loss is covered

**The exit shortened realized recovery on both timeframes.** With 2× doubling, four-hour signals worked better when the account stayed flat after the target. Daily signals retained more of the trend when the account immediately reopened at normal size. The faster recovery of individual trades did little to shorten the longest account drawdown.

[Chart](results/recovery.png) · [All results](results/recovery_summary.csv) · [Loss-by-loss recovery times](results/recovery_losses.csv)

## How the exit works

Trade the Binance ETHBTC perpetual using the sign of the MACD **signal line**, the 9-bar EMA of EMA(12) minus EMA(26) on spot closes. Run the four-hour and daily signals separately. Enter long above zero, short below and flat at zero at the next open. Each run starts with 1 BTC. Base entry notional is 0.25 BTC.

1. After a loss, increase the next trade's size, including when reversing direction. Doubling uses twice the previous entry notional. Loss-based sizing adds the last net loss divided by a 5% reference move to the base. The caps are 0.50 BTC and 1 BTC. Fixed-size tests isolate the exit rule.
2. Place a take-profit on the trade that follows a loss. Its net profit must cover the last trade's realized loss after all funding and costs. The target uses **only the most recent loss**. A series of losses can still leave an earlier deficit.
3. If the signal reverses first, cancel the target and exit at the new open. Recalculate the size and target using this latest trade's net result. A win or breakeven resets sizing.
4. When a target fills, close the **entire** position and reset to base. **Wait** stays flat until the signal changes. **Resume** immediately opens a new base position in the same direction. It raises the target enough to cover that additional entry cost. The new base position has no recovery target. **Hold** is the original strategy without a take-profit.

## Results at 3 bp per fill

From **1 June 2023 through 17 December 2026 UTC**. The first comparison uses the same shared doubling rule with a 2× cap throughout. Returns are cumulative in BTC after historical funding and 0.03% of notional on each fill. Drawdown uses four-hour closing equity.

| Signal | Exit | Net return | Max drawdown | Recovered within 30 days | Median days to recover¹ |
|---|---|---:|---:|---:|---:|
| H4 | Hold | +4.14% | −25.56% | 41/124 (33.1%) | 53.8 |
| H4 | Wait | +7.98% | −18.51% | 60/95 (63.2%) | 1.9 |
| H4 | Resume | −2.51% | −23.06% | 88/140 (62.9%) | 3.8 |
| Daily | Hold | +36.29% | −21.83% | 0/16 (0%) | >90 |
| Daily | Wait | +6.78% | −14.44% | 9/12 (75.0%) | 8.9 |
| Daily | Resume | +19.02% | −15.64% | 13/17 (76.5%) | 8.0 |

¹ A loss recovers when the realized balance at a later exit reaches the balance before the losing trade, including any immediate reopening cost. The clock starts at the losing exit. Each percentage includes only losses with 30 days of follow-up. Medians use losses with 90 days of follow-up, ranking unresolved observations last. A blank median in the CSV means the median was unavailable within 90 days. Forced liquidation at the sample cutoff counts only toward P&L. Overlapping recovery intervals and changes in which trades lose money make these descriptive comparisons.

H4 Wait took profit on 63 of 99 trades entered after losses. Its outstanding account drawdown was still **508 days** old at the cutoff, versus 480 days for Hold. A quick recovery for the last losing trade can occur far below the account's previous peak.

![Shared doubling recovery rates, returns and drawdowns, with all sizing comparisons](results/recovery.png)

## What happens to a big winner?

The daily 2× account lost 0.029155 BTC before shorting ETH/BTC on 23 December 2024. The short hit its target on 17 January 2025 at 0.03244 BTC per ETH.

- **Wait** realized 0.029293 BTC and stayed flat.
- **Resume** realized the same amount, paid 0.000075 BTC to reopen at normal size and earned another 0.064009 BTC net on the smaller short. That second trade's P&L already includes the entry fee.
- **Hold** earned 0.150018 BTC on the full position through 12 May 2025.

The early exit protected the recovery and sacrificed part of the trend. On the full daily sample, the 4× loss-based Resume variant returned **25.49%**, with **11.62% drawdown**, and recovered 14 of 17 eligible losses within 30 days. The corresponding Hold variant returned 56.90% with 28.02% drawdown. The small daily sample limits confidence.

## Costs and fill sensitivity

The 10 bp case adds 3 bp to the earlier 7 bp assumption. Every change in costs recalculates net losses, future position sizes and targets from the beginning.

| Sizing and exit | H4 return at 3 bp | H4 return at 10 bp | Daily return at 3 bp | Daily return at 10 bp |
|---|---:|---:|---:|---:|
| Doubling 2×, Wait | +7.98% | −6.61% | +6.78% | +3.29% |
| Doubling 2×, Resume | −2.51% | −18.40% | +19.02% | +13.79% |
| Loss-based 2×, Wait | +6.46% | −0.13% | +6.78% | +3.28% |
| Loss-based 2×, Resume | +1.82% | −7.96% | +18.62% | +13.51% |
| Doubling 4×, Wait | +7.44% | −9.28% | +17.98% | +17.74% |
| Doubling 4×, Resume | +5.01% | −16.00% | +23.57% | +22.70% |
| Loss-based 4×, Wait | +8.43% | +0.16% | +10.31% | +10.05% |
| Loss-based 4×, Resume | +9.20% | −6.84% | +25.49% | +24.66% |

For H4 at 3 bp, subtracting the best individual trade from 2× doubling with Wait leaves −1.01% with the remaining trade sizes unchanged. Requiring a print one tick beyond each target at 10 bp reduces its return from −6.61% to −9.54%. The test favors paper trading until actual fills and account-level drawdowns can be checked.

## Target and execution details

Let `q` be signed ETH quantity, `E` the entry price, `P` the exit, `F` accrued funding in BTC, `f` the per-fill cost fraction and `L` the last net loss as a positive BTC amount. The required profit satisfies

```text
q × (P − E) + F − f × abs(q) × (E + P) ≥ L + reserve
reserve = 0 for Wait, or 0.25 BTC × f for Resume
```

The previous trade's costs are already in L. The reserve raises the target. The reopened trade books its entry fee once. A long sell limit rounds up and a short buy limit rounds down. At a funding boundary the existing position pays or receives funding first, then any signal change executes. If the direction persists, update the target with the funding known at that moment.

Use the [four-hour highs and lows](data/recovery_ranges.csv) to test resting orders for **both** timeframes. The summary uses four fill scenarios.

- `touch` assumes the entire limit fills when the market reaches it. An opening gap through the target receives the opening price. Resume assumes the fresh base position trades at the same price and pays its own costs.
- `through` requires one tick of additional movement before assuming a fill at the limit.
- `open` checks recovery only at four-hour opens.
- `no_reserve` tests immediate re-entry with the ordinary target. The simulation still charges the new fee, which can undo an apparent recovery.

Intrabar target timestamps use the end of the four-hour bucket as an upper bound. The limit price was determined before examining the range. The assumed tick is 0.00001 BTC until 9 May 2025 at 12:00 UTC, then 0.000001 BTC. This switch uses the first full four-hour window after finer prints appeared in the [Binance trade archive](https://data.binance.vision/data/futures/um/daily/aggTrades/ETHBTC/ETHBTC-aggTrades-2025-05-09.zip).

A candle cannot verify available depth, queue priority, exact fill time or a second fill at the same price. Fractional sizing, the absence of margin constraints and the use of closing drawdowns can understate risk. See the [earlier liquidity audit](AUDIT.md#execution-is-unverified).

## Reproduce

Run offline from the project root using Python 3.11+. The figure needs the optional libraries in `requirements-charts.txt`.

```bash
python recovery_data.py
python recovery.py
python -m unittest -q
python recovery_chart.py
```

Use `python recovery_data.py --refresh` to rebuild the range cache from Binance. It checks opens and closes against [the H4 series](data/ethbtc_h4.csv). Trade ledgers contain the main fill-on-touch simulations. In the ledgers, `balance` is realized BTC before `next_entry_fee`. Recovery tests include that fee without deducting it from P&L twice.

[H4 at 3 bp](results/recovery_trades_h4_3bp.csv) · [Daily at 3 bp](results/recovery_trades_d1_3bp.csv) · [H4 at 10 bp](results/recovery_trades_h4_10bp.csv) · [Daily at 10 bp](results/recovery_trades_d1_10bp.csv)
