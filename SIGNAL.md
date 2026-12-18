# ETH/BTC on the daily MACD signal line

**[Critical review](AUDIT.md)** · The longer spot simulation contained 12 consecutive losses. Both 2× rules lost 36.49% of starting capital during that run. The review also checks loss size, market direction and execution volume.

**The 2× loss-based rule earned 29.60% in BTC with an 18.62% maximum drawdown.** A constant position with the same average entry notional earned 19.12% with an 18.34% drawdown. The extra return depended on a few well-timed trades. With just 27 observations and weak results in an earlier spot test, I would keep this as a paper strategy.

[Chart](results/signal.png) · [Summary](results/signal_summary.csv) · [Trades](results/signal_trades.csv) · [Daily signals and equity](results/signal_daily.csv)

## Entry and exit

1. At each UTC close, calculate the MACD line on Binance ETH/BTC spot as EMA(12) minus EMA(26). The **signal line** is the 9-day EMA of that difference. Both price EMAs start at the first daily close on 14 July 2017, and the signal starts at zero.
2. At the next UTC open, hold **long ETH/BTC above zero**, **short below zero** and **flat at zero**. Only the signal line's sign matters. Trade the BTC-settled ETHBTC perpetual.
3. Keep the ETH quantity unchanged until the sign changes. At a reversal, close the old trade, include funding and both fills' costs, and use that net result immediately to size the opposite position. Flat days preserve the next size.

## One sizing rule across longs and shorts

Each simulation starts with 1 BTC and a base entry of 0.25 BTC. The caps of 2× and 4× limit entry notional to 0.50 and 1.00 BTC. Base size stays constant throughout.

- **Fixed** opens every trade at 0.25 BTC.
- **Loss-based** uses only the last trade's realized loss in BTC at its actual size. A smaller loss can reduce the next position even during a losing streak.
- **Doubling** uses twice the previous entry notional after any loss, up to the cap. A win or breakeven resets either progression to 0.25 BTC.

```text
last_loss = max(0, −last_net_pnl_btc)
next_btc = min(cap × 0.25, 0.25 + last_loss / 0.05)
```

The **5%** is an illustrative sizing assumption. Before the cap and new costs, a favorable 5% move on the additional exposure would offset just the previous loss. The next move can be smaller or adverse. This rule carries no running deficit.

For example, the short closed on 7 December 2026 lost **0.00761924 BTC** after costs and funding. The next long opened at **0.402385 BTC** of notional under either loss-based cap. A loss of 0.0125 BTC already reaches the 2× limit.

## Perpetual results

From **1 June 2023 through 17 December 2026**, 3 of 14 longs and 7 of 13 shorts made money. The longest losing streak was five trades. Returns are cumulative in BTC after funding and 7 bp of assumed costs per fill. Long and short contributions are percentages of the initial 1 BTC. Drawdown uses daily closing equity relative to its previous peak.

| Sizing | Long | Short | Return | Max drawdown | Return excluding two best trades¹ |
|---|---:|---:|---:|---:|---:|
| Fixed | −0.85% | +13.57% | +12.72% | −12.40% | −6.28% |
| Loss-based 2× | +7.80% | +21.80% | +29.60% | −18.62% | −8.39% |
| Doubling 2× | +7.88% | +27.54% | +35.42% | −20.91% | −2.58% |
| Loss-based 4× | +25.96% | +30.42% | +56.37% | −26.51% | −14.73% |
| Doubling 4× | +23.38% | +47.55% | +70.93% | −32.25% | −3.42% |

¹ Subtract the two largest realized gains from each path and keep all other sizes unchanged. For loss-based 2×, the December 2024 to May 2025 short earned 0.14968 BTC and the July to September 2025 long earned 0.23026 BTC. Together they exceeded the 0.29602 BTC total gain.

With the [earlier raw MACD line](TWO_SIDED.md), fixed sizing produced 41 trades, +6.44% return and −20.70% drawdown on the same dates. The smoothed signal reduced turnover to 27 trades. A continuous short of 0.25 BTC at inception [earned 14.27%](CTA.md) during a declining ETH/BTC market.

![Signal-line sign and closing equity under fixed and shared sizing](results/signal.png)

## Does increasing size add value?

A fixed position matched to the time-weighted average entry notional isolates how much return could come from holding a larger position throughout. This comparison uses full-sample information available only in hindsight.

| Sizing | Average entry¹ | Fixed at this size | Extra return from varying size | Shuffles at least as good |
|---|---:|---:|---:|---:|
| Loss-based 2× | 0.376 BTC | +19.12% | +10.48 points | 11.29% |
| Doubling 2× | 0.425 BTC | +21.60% | +13.82 points | 4.56% |
| Loss-based 4× | 0.501 BTC | +25.49% | +30.88 points | 5.79% |
| Doubling 4× | 0.649 BTC | +33.02% | +37.92 points | 5.82% |

¹ Weight each trade's opening notional by days held. The [order check](results/signal_order.csv) randomly rearranges the 14 longs within long slots and 13 shorts within short slots 10,000 times. It keeps each trade's duration and fixed-size net P&L together. Each shuffle recalculates the entire sizing sequence and the matched benchmark. The last column measures how often the extra return matched or exceeded the observed result. It cannot establish a dependable edge across future market regimes.

## Sensitivity

| Test | Fixed return | Loss-based 2× return | Loss-based 2× drawdown | Loss-based 4× return |
|---|---:|---:|---:|---:|
| Baseline | +12.72% | +29.60% | −18.62% | +56.37% |
| 15 bp per fill | +11.65% | +28.48% | −19.27% | +55.34% |
| One additional day of delay | +16.88% | +30.90% | −17.61% | +51.57% |
| Close and reopen each Friday | −2.40% | −5.36% | −25.88% | −24.55% |
| Earlier spot proxy | −2.49% | +1.62% | −36.53% | −17.60% |

The Friday rule checks Thursday's close, then exits and resizes every Friday at 00:00 UTC even if the sign is unchanged. The earlier proxy uses ETH/BTC spot from 1 January 2019 through 31 May 2023 with 5 bp per fill and assumed 5% annual borrowing on shorts. Historical borrow availability and rates are uncertain.

Changing the reference move from 5% to 2.5% raised the loss-based 2× return to 34.49% with a 20.86% drawdown. At 10% it returned 28.14% with a 17.61% drawdown. [All scenarios](results/signal_checks.csv)

## Weekly straddles

This is a separate Deribit test of **104 weeks** from 13 December 2024 through 11 December 2026. A positive Thursday signal buys the ETH straddle and sells the BTC straddle. A negative signal reverses the legs. The inverse mapping swaps those choices. There were 45 positive and 59 negative signals.

Enter Friday at 09:00 UTC and settle the next Friday at 08:00 UTC. Sell both wings against each long straddle and buy both wings to cover each short straddle. Target ±10% on ETH and ±5% on BTC. Start at $10,000 per asset, then use the same shared rules in dollars. A $250 net loss raises each side to $15,000 under the 5% formula. Each mapping has its own simulated account. Results include reconstructed entry marks, 3 bp slippage per leg and trading and delivery fees.

| Sizing | Total net P&L | Inverse total net P&L |
|---|---:|---:|
| Fixed | −$9,848 | −$859 |
| Loss-based 2× | −$13,967 | −$1,510 |
| Doubling 2× | −$15,868 | −$861 |
| Loss-based 4× | −$16,434 | −$1,486 |
| Doubling 4× | −$22,612 | +$1,858 |

Only inverse doubling at 4× was profitable. It took a $6,085 settlement drawdown to earn $1,858, or $8.89 per $10,000 unit traded on each side. Repricing and recalculating the entire sizing sequence at 4 bp per leg reduced the profit to $191. At 5 bp it lost $728 with a $7,171 drawdown. Historical option marks cannot verify simultaneous executable fills.

[Options summary](results/signal_options.csv) · [Weekly ledger](results/signal_options_weekly.csv) · [Slippage tests](results/signal_options_costs.csv) · [Reconstruction and fees](METHOD.md)

## Data and reproduction

[Binance data](data/ethbtc_daily.csv) include 1,296 daily perpetual observations and the spot warm-up. Midnight funding applies to the old position, and later funding applies to the new one. The final trade closes at the sample's last close for accounting only. The daily CSV pairs each day's closing account equity and spot price with the **previous** close's raw MACD and signal line. In the trade file, direction +1 means long and −1 means short.

The simulation assumes fractional ETH and next-open fills. It omits intraday drawdowns, liquidation, margin constraints and market impact. At the 4× loss-based cap, entry exposure reached 1.22 times remaining equity. The cap limits entry size and leaves losses exposed to price moves. See the [funding and data notes](CTA.md#data-and-reproducibility).

Run with Python 3.11+ from the repository root. The first two commands use the bundled data. The chart needs the optional plotting dependencies.

```bash
python cta.py
python -m unittest -v
python -m pip install -r requirements-charts.txt
python signal_chart.py
```

`python cta.py --latest` prints the target direction using completed UTC spot bars and fetches missing days in memory. It submits no orders. Use `python cta.py --legacy` to reproduce the earlier raw MACD tables.
