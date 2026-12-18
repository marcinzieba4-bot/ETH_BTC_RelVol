# Trading ETH/BTC on daily MACD

> This earlier study uses the raw MACD line. The [current study](SIGNAL.md) uses the 9-day signal line and shares sizing across both directions.

**The short-only rule with a 2× cap merits a paper test.** It made 25.85% in BTC with a 16.90% peak-to-trough drawdown. It had just 20 trades and two of them generated more than the total profit. The fixed-size signal underperformed a continuous short, and the 4× progression increased risk considerably.

For the long and short contributions, [see the two-sided results](TWO_SIDED.md). The two-sided figures below use one shared loss counter.

## Trading rules

1. Compute the MACD line on Binance ETH/BTC daily spot closes as EMA(12) minus EMA(26). The line uses the price in BTC per ETH. Use its sign directly. No histogram or 9-day signal-line crossover is involved.
2. **Short only** sells the ETHBTC perpetual at the next UTC open after a negative close of the MACD line. Hold the same ETH quantity until the first nonnegative signal, then exit at the next open. **Two-sided** also goes long while the line is positive. Both are flat on zero.
3. Start with **1 BTC** and open each fixed-size trade with **0.25 BTC** of notional. Keep quantity constant until exit. A signal lasting 40 days counts as one trade.
4. For the **2× cap**, increase the next entry to 0.50 BTC after a realized net loss. Stay there through further losses. For the **4× cap**, step from 0.25 to 0.50 to 1.00 BTC and stop increasing. A nonnegative trade resets both to 0.25 BTC. Flat days leave the next size unchanged. A winning trade can still leave earlier losses unrecovered.

## Perpetual results

From **1 June 2023 through 17 December 2026**, with recorded funding and 7 bp of assumed cost per fill. Returns are cumulative in BTC. Drawdown uses daily closing account equity including open P&L.

| Strategy | Trades | Net return | Max drawdown | Worst trade¹ | Longest loss run |
|---|---:|---:|---:|---:|---:|
| Short only, fixed | 20 | +9.86% | −10.43% | −2.75% | 5 |
| Short only, 2× cap | 20 | **+25.85%** | **−16.90%** | −4.71% | 5 |
| Short only, 4× cap | 20 | +22.24% | −28.46% | −9.42% | 5 |
| Two-sided, fixed | 41 | +6.44% | −20.70% | −2.75% | 11 |
| Two-sided, 2× cap | 41 | +14.27% | −37.77% | −5.50% | 11 |
| Two-sided, 4× cap | 41 | +42.51% | −62.94% | −9.42% | 11 |

¹ Trade P&L as a percentage of the initial 1 BTC. The caps multiply the base stake. As equity declines, the same stake can represent more leverage. The two-sided 4× strategy reached 2.23 times account equity at entry. Eleven consecutive losses would require a 2,048× next stake under uncapped doubling.

![Price, short regimes and account equity](results/cta.png)

### How much did doubling help?

The short-only 2× version won 9 of 20 trades. It held a short on 839 of 1,296 days. A constant **0.4225 BTC** entry size would have matched its average exposure measured in entry notional times days held. This retrospective comparison returned **16.67%** with **17.12%** drawdown. Doubling added 9.18 percentage points in this particular trade sequence.

The biggest short ran from 20 December 2024 to 10 May 2025 and earned 0.1755 BTC at double size. The next largest earned 0.1241 BTC. Subtract those two P&Ls and the remaining trades sum to **−4.10%** of starting equity. This concentration check holds other trades at their observed sizes. It does not simulate a different trading path.

In 10,000 random reorderings, 6.37% produced a 2× advantage over matched fixed sizing at least as large as observed. The corresponding fraction for 4× was 51.52%. Each simulation shuffles whole trade outcomes together with holding periods within direction, recomputes doubling, and re-matches average exposure. The exercise loses serial dependence and tests the same observed trades. It gives no independent estimate of future profits.

### What changes the conclusion?

| Check | Fixed short | Short, 2× cap | Short, 4× cap |
|---|---:|---:|---:|
| Perpetual baseline | +9.86% | +25.85% | +22.24% |
| Perpetual, 15 bp per fill | +9.07% | +24.63% | +20.61% |
| Perpetual, one extra day of delay | +8.11% | +25.28% | +26.66% |
| Perpetual, reset every Friday | +9.30% | +15.99% | −1.94% |
| Spot proxy, Jan 2019 – May 2023 | −2.62% | −2.80% | −5.19% |
| Spot proxy, Jan 2019 – Dec 2026 | +6.76% | +22.75% | +17.60% |
| Same spot proxy with 5% annual ETH borrow | +1.63% | +12.07% | +0.65% |

A continuous short opened once at 0.25 BTC notional earned **14.27%** with a **7.31%** drawdown over the perpetual window. ETH/BTC was in a pronounced decline. The fixed-size short-only rule earned less and suffered a deeper drawdown. Going **long** when MACD was below zero instead lost **11.25%** at fixed size.

The weekly check reviews Thursday's close, exits and reopens each eligible Friday at 00:00 UTC, charges both fills and updates size on the completed week. The spot proxy assumes 5 bp per fill. It excludes borrowing except in the 5% scenario, which charges daily ETH debt at closing prices on ACT/365. Actual historical borrow costs and availability are unknown. The earlier sample is a useful stress test for a signal that benefited from the more recent decline.

## Testing the same signal on weekly options

Thursday's completed MACD was negative before **64 of 104** Deribit Friday entries. All six fixed-size structures lost on average in those weeks. The table shows average USD P&L per qualifying trade at $10,000 per asset using the [existing option model](METHOD.md).

| Long straddle / short straddle | Bare | Protect short only | Both wing pairs |
|---|---:|---:|---:|
| ETH / BTC | −$15.72 | −$5.96 | −$38.23 |
| BTC / ETH | −$38.14 | −$30.38 | −$65.05 |

On the fully winged long BTC / short ETH structure, fixed size lost $4,163 across the 64 trades. The 2× cap lost $5,208. The 4× cap lost $3,696 and increased maximum settlement drawdown from $4,971 to $7,614. By comparison, the same fixed-size structure gained $473 over the other 40 weeks. The directional result alone gives little reason to use negative MACD as a straddle entry signal.

Options use the prior Thursday close and the original Friday 09:00 UTC entry. A skipped week preserves the next size. After the prior Friday's options settle, apply the sizing rule separately to each structure and regime. The matched benchmark for these equal-length trades uses the average multiplier. Estimated fills scale linearly with size, which can understate actual trading costs. No options account capital is assumed.

## Data and reproducibility

- [Binance ETHBTC perpetual](https://www.binance.com/en/support/announcement/detail/ba576fbe12fa49b28fbee1b7e380e8b7) is linear, BTC-margined and BTC-settled. The spot series starts 14 July 2017. Seed each EMA with the first close and update with smoothing factor 2/(period+1). The tradable test starts in June 2023 after launch.
- [Market data](cta_data.py) uses Binance public daily spot and perpetual candles and 3,888 [funding events](https://www.binance.com/en/support/faq/detail/360033525031). For 457 early records with missing marks, use the corresponding eight-hour mark candle open. Funding in BTC equals minus signed ETH quantity times mark times rate. Assign midnight funding to the old position and 08:00 and 16:00 funding to the new one. The daily cache stores mark times rate per ETH for midnight and the sum for later events.
- Price P&L is signed ETH quantity times the change in ETHBTC. Charge 7 bp on actual entry and exit value, including assumed fees and slippage. Close any remaining position at the last available close. Daily drawdowns omit intraday moves. The model allows fractional ETH and omits liquidation, margin constraints, changing fee tiers, market impact and collateral yield. Next-open fills are a modeling assumption. Caps limit initial trade size, not maximum loss.
- [Summary](results/cta_summary.csv) · [Trades](results/cta_trades.csv) · [Daily equity](results/cta_daily.csv) · [Robustness](results/cta_checks.csv) · [Order test](results/cta_order.csv) · [Options summary](results/cta_options.csv) · [Options ledger](results/cta_options_weekly.csv). In the daily file, MACD belongs to the preceding close and spot price to the current close. The ledger reports BTC for the perpetual and USD for options.

From the repository root, `python cta.py --legacy` reproduces the tables offline. Run `python cta_chart.py` with the optional plotting dependencies for the figure and `python -m unittest -v` for the checks.

`python cta.py --latest` now reads the most recent completed UTC MACD signal line, fetching missing spot bars in memory. It submits no orders. To rebuild the cache, use `python cta_data.py` or specify `--through YYYY-MM-DD` for a later completed day. The weekly options sample remains fixed until refreshed separately.
