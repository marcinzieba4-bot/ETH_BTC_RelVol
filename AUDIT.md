# Does a losing trade justify a larger reversal?

**I would keep fixed sizing as the paper benchmark and leave the martingale out of live trading.** Doubling performed well in the recent sample, but the longest losing streak in the extended history cost over a third of initial capital at the 2× cap. There is little evidence that bigger losses forecast bigger gains.

This audit preserves the [original daily strategy](SIGNAL.md). The Binance perpetual test runs from 1 June 2023 to 17 December 2026. A positive daily MACD signal line buys ETH/BTC and a negative one sells it. At a reversal the last trade's realized result sets the next size in either direction. Starting equity is 1 BTC and the base position is 0.25 BTC.

## The failure case

From 21 September 2022 to 18 June 2023, **12 successive reversals lost money** in a continuous spot simulation. Repeated changes of direction kept the 2× rules at 0.50 BTC on the last 11 trades of the run. The same 12 trades lost money before trading costs and borrowing. The cap limits entry size. Each new trade can still lose money at that size.

| Sizing | Loss across those 12 trades¹ | Return over full spot history | Worst closing drawdown |
|---|---:|---:|---:|
| Fixed | −19.28% | +7.71% | −30.31% |
| Last loss, 2× cap | −36.49% | +25.29% | −46.49% |
| Doubling, 2× cap | −36.49% | +28.92% | −47.01% |
| Last loss, 4× cap | −68.47% | +30.32% | −68.81% |
| Doubling, 4× cap | −68.11% | +32.69% | −70.45% |

¹ Sum of the 12 net losses as a percentage of the initial 1 BTC. Drawdown uses the previous peak. The full spot proxy runs from 1 January 2019 through 17 December 2026 with 5 bp per fill and an assumed 5% annual borrowing charge for shorts. The first 11 losses occurred before the perpetual backtest started. A continuous run avoids resetting size at that cutoff. Actual short availability, fees and financing are uncertain. The spot proxy and perpetual sample overlap.

For comparison, the worst run **within the perpetual test** lasted five trades from 14 January to 12 July 2024. Fixed size lost 7.77% of initial equity, loss-based 2× lost 12.49% and doubling 2× lost 12.62%.

[Worst runs by trade](results/audit_streaks.csv) · [Results and assumptions by period](results/audit_periods.csv)

## Loss magnitude adds little at 2×

The proportional rule adds the last net loss divided by a hypothetical 5% move to the 0.25 BTC base. The 5% assumption governs exposure. It has no demonstrated forecasting power.

- In the perpetual sample, 17 trades followed losses across only eight losing runs. Eight were profitable and seven covered the preceding loss. The median next return was −1.06% of entry notional.
- The rank correlation between **last loss in BTC** and **next net P&L divided by entry notional** was −0.034 under loss-based 2×. Removing the final trade, which the simulation closed at the sample cutoff, gives 0.000 across 16 observations. The estimate is too imprecise to rule out an effect.
- Nine of the 17 increased positions hit the cap. A 0.0125 BTC loss and a 0.04 BTC loss both lead to a 0.50 BTC position.
- A simpler comparison keeps the base size after wins and uses **0.43033 BTC after every loss**. This matches the time-weighted average position on the 905 days after losses. It earned **29.09%** against **29.60%** for proportional sizing. The difference was just **0.51 percentage points**. Subtract the July 2025 long from both paths while keeping all other sizes unchanged and the difference falls to −2.70 points.

The comparison uses hindsight to isolate the effect of loss magnitude. It does not specify a tradable optimal size. The original comparison with one fixed position for every trade combined the effect of increasing after a loss with the effect of varying the increase.

![Contributions by year and all 17 trades following losses](results/audit.png)

[Loss diagnostics](results/audit_loss.csv) · [Annual contributions](results/audit_years.csv) · [Trade ledger](results/signal_trades.csv)

## The market period matters more than the headline return

**2025 contributed 32.10 percentage points** of the 29.60% gain for loss-based 2×. All other dates combined contributed −2.50 points. For doubling 2× the corresponding numbers were +31.91 and +3.50 points. This attribution includes open P&L at each year-end and preserves the actual sizing sequence.

There was also a strong directional imbalance. Of the 905 days in trades following a loss, **711 were short**. Losing longs frequently increased short exposure while ETH/BTC was declining. At fixed size the shorts contributed +13.57 points and the longs −0.85 points.

| Perpetual strategy | Cumulative return | Max drawdown | Return at equal realized volatility¹ |
|---|---:|---:|---:|
| Fixed, both directions | +12.72% | −12.40% | +7.15% |
| Last loss, 2× cap | +29.60% | −18.62% | +9.78% |
| Doubling, 2× cap | +35.42% | −20.91% | +10.92% |
| Short only on negative signals, fixed | +13.57% | −6.74% | +10.55% |
| Continuous short, fixed ETH quantity | +14.27% | −7.31% | +13.82% |

¹ Scale each entire path in hindsight so the sample standard deviation of daily BTC P&L times √365 is 0.05 BTC. This isolates differences in realized volatility. It does not equalize tail risk, direction or liquidity. The continuous short opened once at 0.25 BTC notional. In the earlier spot proxy through May 2023, a continuous short **lost 30.88%**. The comparison illustrates regime dependence and offers no case for permanently shorting the pair.

With the same spot assumptions in both periods, doubling 2× returned **−0.13% through May 2023** and **+30.44% from June 2023**. The respective drawdowns were 36.91% and 21.90%. Even free borrowing left the earlier drawdown at 35.24%.

## Execution is unverified

The daily simulation uses the previous completed close and charges 7 bp per fill including modeled slippage. Recorded funding belongs to the position held when the charge occurs. I found no use of a future close in the entry decision. At a reversal, the loss-based rule needs the old trade's actual exit price to determine the exact new size. The simulation prices both fills at the same opening price plus costs.

[Binance one-minute perpetual candles](data/signal_opening.csv) show how the modeled turnover compares with **all** historical ETH volume immediately after midnight UTC. A reversal requires the absolute change in signed ETH quantity, including the exit.

| Model | Turnover above first 5 minutes | Above first 15 minutes |
|---|---:|---:|
| Fixed | 8 of 27 | 4 of 27 |
| Last loss, 2× cap | 13 of 27 | 7 of 27 |
| Doubling, 2× cap | 14 of 27 | 7 of 27 |

On 10 October 2026, both 2× variants required 17.21 ETH of turnover against 0.04 ETH traded in five minutes and 2.75 ETH in 15 minutes. Recorded volume cannot establish available depth or the price of an additional order. Simulated costs rising to 15 bp per fill still left doubling 2× profitable at +33.67%. The missing information is the actual cost and delay for these quantities, including partial fills. Daily closing drawdowns also omit intraday risk.

[Turnover by date](results/audit_fills.csv) · [Cost and delay checks](results/signal_checks.csv)

## What survived the checks

All 125 combinations of fast EMA 10–14, slow EMA 24–28 and signal EMA 7–11 returned positive results with fixed sizing and both 2× methods. The median setting changed only 15 of 1,296 daily directions. The tests share most of their observations.

Subtracting each run's two largest gains left **zero of 125** loss-based 2× variants and **six of 125** doubling 2× variants profitable. This measures concentration while holding other sizes constant. Trend following often depends on rare winners. The concern is how few independent trends the history contains. The earlier order shuffle also reuses those winners and assumes trades within each direction can be rearranged. The choice among several signals, mappings and sizing rules was made after seeing the results.

[Nearby MACD settings](results/audit_nearby.csv) · [Original shuffle diagnostic](results/signal_order.csv)

## Weekly options have a separate problem

Direction of ETH/BTC and the difference between two assets' absolute moves at expiry are different bets. Nine of ten weekly switch variants lost money. The one positive result, inverse mapping with 4× doubling, made $1,858 over 104 weeks with a $6,085 settlement drawdown.

Requiring a recorded trade for every selected call and put in the pre-entry window leaves 79 weeks. Recalculating sizing after each eligible settlement gives **−$3,714 and a $7,122 drawdown**. This changes the sample and size sequence. Even eight recorded trades cannot demonstrate simultaneous executable quotes. Separately, repricing all weeks with 5 bp slippage per leg instead of 3 bp turned the $1,858 gain into a $728 loss.

[Printed option sides](results/audit_options.csv) · [Costs](results/signal_options_costs.csv) · [Option data limitations](METHOD.md)

## What would change the assessment

Freeze the signal and sizing rules before collecting new observations. Record executable bid and ask depth, the exit fill, the remaining position and the subsequent entry fill. Compare fixed size, a constant increase after losses and proportional sizing at comparable risk. Check that improvements persist in rising and falling ETH/BTC markets and remain within an independently chosen drawdown budget. No forward sample has validated those conditions.

## Reproduce

Run from the repository root with Python 3.11+. The first four commands are offline. The figure uses the optional packages in `requirements-charts.txt`.

```bash
python cta.py
python audit.py
python audit_fills.py
python -m unittest -q
python audit_chart.py
```

To refresh the opening windows from Binance, use `python audit_fills.py --refresh`. The bundled file contains aggregates of the first 15 one-minute ETHBTC perpetual candles on each entry day. A missing VWAP means no volume was recorded during that window.
