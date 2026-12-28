# Can a 50-day filter improve ETH/BTC MACD?

**For shorter drawdowns, I would paper test four-hour MACD(12, 26, 9) with an EMA of 300 four-hour closes.** It spent less time in its longest drawdown than the original daily strategy in 17 of 19 two-year comparisons. It had a higher Calmar in only eight. The slower four-hour MACD(72, 156, 54) with the same filter led on median Calmar, but shortened the longest drawdown in only three of those starts.

The daily version also improved. Keeping the original daily MACD and adding a 50-day EMA cut the full-period maximum drawdown from 33.66% to 20.71%. It did not recover its previous high by the cutoff.

[Execution results](results/filters_volume.csv) · [Trades](results/filters_volume_trades.csv) · [Two-year starts](results/filters_volume_starts.csv) · [Equal split](results/filters_split.csv) · [All filter candidates](results/filters_selection.csv)

## Rules to test

1. Compute the MACD **signal line** from completed Binance ETH/BTC spot candles. For standard four-hour MACD this is the 9-bar EMA of EMA(12) minus EMA(26). Compute a separate EMA(300) on those closes. This spans approximately 50 days.
2. Hold **long** when the signal is positive and the close is above EMA(300). Hold **short** when both comparisons are negative. Otherwise exit to cash. Re-enter when the conditions agree again. A flat period preserves the next size. Use the same rule with 72, 156 and 54 bars for the slow version. The daily alternative uses MACD(12, 26, 9) and EMA(50) on daily closes.
3. Start with 1 BTC and a fixed base of 0.25 BTC per entry. After any realized net loss, double the target notional for the next trade to 0.50 and then 1.00 BTC. A non-loss resets it to 0.25 BTC. Share this sequence across directions. The 4× cap is relative to the base. It can still exceed remaining account equity after losses.
4. Start executing after the candle closes. Hold the acquired ETH quantity until the rule changes. Include funding on the outstanding position, 3 bp per fill and the cost of closing. There is no separate take-profit or equity recovery order.

## Full perpetual history with volume limits

The simulations run from **1 June 2023 through 27 December 2026 UTC**. The execution model restricts fills to 10% of each 15-minute interval's recorded turnover. All returns are in BTC. The comparison uses the same capped doubling rule throughout.

| Rule | Return | CAGR | Max drawdown | Calmar | Longest drawdown |
|---|---:|---:|---:|---:|---|
| Daily MACD | +73.50% | 16.66% | 33.66% | 0.495 | 490 days, open |
| Daily + EMA(50) | +77.30% | 17.37% | 20.71% | 0.839 | 490 days, open |
| Standard 4h + EMA(300) | +63.58% | 14.75% | 14.57% | 1.013 | 420 days, recovered |
| Slow 4h + EMA(300) | +98.34% | 21.11% | 20.69% | 1.021 | 490 days, open |
| Half in each filtered 4h strategy | +80.96% | 18.04% | 14.46% | 1.247 | 490 days, open |

![Equity, drawdown and recovery of the five volume-limited strategies](results/filters_volume.png)

The standard four-hour strategy regained its 11 October 2025 high on **4 December 2026**. It finished 2.81% below a newer peak after 22 days. It spent 7.84% of four-hour closes at least 10% below its high, compared with 44.22% for daily MACD. It won 51 of 188 trades. Its longest losing streak was nine trades. Short trades provided 56.95 of the 63.58 percentage points of profit. Removing its two best trades while leaving all other sizes unchanged still gave +35.96%.

The equal split was an additional exploratory comparison. Each half starts with 0.5 BTC, uses half the trade sizes and gets half the participation budget. Each keeps its own sizing sequence across long and short trades. Neither half gets credit for netting orders against the other. The split had the highest full-period Calmar in the table, but finished 5.73% below its high.

### How much does sizing matter?

| Standard 4h + EMA(300) | Return | Max drawdown | Calmar | Longest drawdown |
|---|---:|---:|---:|---|
| Fixed 0.25 BTC | +17.28% | 9.06% | 0.503 | 490 days, open |
| Double to 2× base | +29.15% | 12.39% | 0.599 | 490 days, open |
| Double to 4× base | +63.58% | 14.57% | 1.013 | 420 days, recovered |

The same fixed-size daily benchmark gained 14.00% with a 12.79% drawdown and 0.292 Calmar. Doubling amplified returns and loss exposure. In the longer 2019–2026 spot proxy the standard filtered 4h strategy with 4× doubling experienced 13 consecutive losses and a 35.48% drawdown. That check uses immediate fills, assumed 5% annual borrowing on shorts and no perpetual funding. From a January 2023 spot start, it returned 76.93% with a 12.97% drawdown. Spot and perpetual observations overlap.

## Stability across start dates

Each of 19 accounts started at midnight on the first of a month from June 2023 through December 2024. Each ran for exactly two calendar years with warm indicators and a fresh account. The comparisons use 3 bp per fill and the 10% participation limit. These overlapping windows share market events.

| Rule | Median Calmar | Median longest drawdown | Higher Calmar than daily | Shorter longest drawdown | Both |
|---|---:|---:|---:|---:|---:|
| Daily | 1.478 | 288 days | — | — | — |
| Daily + EMA | 1.536 | 251 days | 11 | 5 | 5 |
| Standard 4h + EMA | 1.262 | 243 days | 8 | 17 | 7 |
| Slow 4h + EMA | 1.968 | 310 days | 18 | 3 | 3 |
| Equal split | 1.873 | 310 days | 14 | 4 | 4 |

Calmar divides annualized growth by the absolute maximum drawdown. The clock runs from a four-hour closing equity high to the first close that regains it. Open episodes count through the cutoff, so a shorter observed drawdown can still be unresolved. The equal split comparison uses the [same two-year dates](results/filters_split.csv) as the [individual accounts](results/filters_volume_starts_summary.csv).

## How the candidates were chosen

The first screen used fixed size, 3 bp per fill and immediate fills at the next bar open. It compared eight candle and MACD settings against seven rules, giving **56 combinations**. The five standard clocks were 4h, 8h, 12h, daily and two-day, all with MACD(12, 26, 9). Slower 4h, 8h and 12h clocks used periods scaled to approximately the daily lookback. Buckets are aligned to UTC, with two-day boundaries measured from 1 January 1970.

| Rule | Position while the signal has a given sign |
|---|---|
| Plain | Hold that direction. |
| Confirm | Require the same sign at two successive closes. |
| Slope | Hold only when the signal is moving further from zero. |
| EMA | Hold only on the matching side of the approximately 50-day EMA. |
| Strong close | Enter after a candle in the signal direction closes in the outer quarter of its range. Stay until the sign changes. |
| Breakout | Enter on a close beyond the prior ten candles' highs or lows in the signal direction. Stay until the sign changes. |
| ATR | Hold only when the absolute signal line is at least one quarter of 14-bar Wilder average true range. |

The initial ranking gave equal weight to higher Calmar and shorter maximum time underwater in the January 2019–May 2023 spot proxy and June 2023–December 2024 perpetual blocks. The tied leaders were 4h and 8h slope confirmation. On a fresh account from January 2025 they returned −5.79% and +4.60% respectively, against +17.78% for daily. The best pre-2025 daily rule used EMA(50). Its 2025–26 fixed-size Calmar of 1.081 slightly trailed daily's 1.096.

**The final four-hour choices benefited from hindsight.** The filter screen continued into a sizing comparison on nine rules, then a liquidity check on four, then an equal split. The historical periods had also been examined in earlier research. The following later-period results are diagnostics. They do not establish an independent live edge.

On a **fresh January 2025 start**, 4× doubling with the volume limit produced Calmar of 1.313 for daily, 1.205 for filtered daily, 1.013 for filtered standard 4h, 2.130 for filtered slow 4h and 1.708 for the equal split. The standard 4h's faster recovery came with lower Calmar over this period.

[Screen ranks](results/filters_selection.csv) · [Period and sizing comparisons](results/filters_comparison.csv) · [Nearby settings](results/filters_nearby.csv)

## Where execution changes the answer

An immediate-fill simulation gave the standard filtered 4h rule **1.586 Calmar**. In 47 of its 373 simulated orders, even all the actual turnover during the first 15 minutes was smaller than the order. Repricing at the first 15-minute volume-weighted average price (VWAP) alone still assumes the full size can trade. The main table therefore limits both the entry and the exit.

The volume replay works a target BTC notional across successive 15-minute intervals at each interval's VWAP plus fees. The simulator cancels unfinished entries on a direction change, completes any outstanding exit, then uses the next interval for a new position. It charges funding only on filled ETH and marks every four hours. The last close marks any residual position at the closing price with a fee. The simulation omits impact beyond the assumed cost, margin calls, liquidation and lot rounding. VWAP and a participation ceiling are execution assumptions. Neither guarantees a fill.

- At **10 bp per fill** with the same volume limit, Calmar fell to 0.564 for standard 4h, 0.640 for slow 4h, 0.712 for the split and 0.727 for filtered daily. The 420-day recovery disappeared.
- At **1% participation** and 3 bp, the standard filtered 4h rule had a 1.430 Calmar but failed to recover its final drawdown. Different fills can change the next size and the entire later path.
- Delaying every immediate-fill order by a full four hours lowered standard filtered 4h Calmar to 0.425. Changing its EMA from 300 to 240 or 360 four-hour bars gave 1.173 and 0.579 respectively at the original immediate fills. The exact peak result is fragile.

The earlier [daily results](D1_2023.md) used the next open. The [immediate-fill chart](results/filters.png), [order participation](results/filters_orders.csv), [execution tests](results/filters_execution.csv) and [immediate-fill starts](results/filters_starts_summary.csv) retain that convention for comparison.

## Reproduce

Run the following from the repository root using Python 3.11 or newer. The chart also uses pandas and matplotlib.

```bash
python filters.py
python filter_fills.py
python filter_chart.py
python -m unittest -q
```

All inputs are bundled. The optional `python filter_data.py` and `python filter_opening.py` download the Binance spot ranges and 15-minute perpetual turnover. The former checks 20,706 observed H4 timestamps and open/close prices against the prior research. Gaps are preserved and each candle is released only at its scheduled boundary. The latter checks all 125,376 turnover intervals. One Binance open on 28 October 2024 at 20:00 UTC differed between the 15-minute and four-hour histories. None of the four featured immediate-fill rules placed an order at that time.
