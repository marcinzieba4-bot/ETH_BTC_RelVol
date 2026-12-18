# Slow H4 ETH/BTC — how long until the account regains its high?

**The combined volatility and drawdown rule reduced losses but did not speed up recovery versus 4× doubling.** Its worst drawdown across 201 three-year starts fell from 26.1% to 18.9%. Its median Calmar fell from 0.650 to 0.613. Once we followed existing drawdowns beyond each cutoff, its longest time below a peak was the same as 4× in 133 starts and longer in 68.

**I would paper test the volatility-only rule against 4×.** It gave up 0.005 in median Calmar, improved the worst Calmar from 0.110 to 0.457 and shortened the longest drawdown in the 60 difficult starts. Much of that improvement traces to a single February 2024 reversal. A longer volatility lookback lost most of the advantage.

[Chart](results/adaptive.png) · [Summary](results/adaptive_summary.csv) · [All starts](results/adaptive_starts.csv) · [Follow-up to prior high](results/adaptive_followup.csv) · [Trades](results/adaptive_trades.csv)

## Three-year accounts at 3 bp per fill

Each run starts with 1 BTC, no position and no previous losses. Start a fresh account every midnight UTC from **1 June through 18 December 2023**. Each runs for 36 calendar months with the same slow four-hour signal, recovery exit, historical funding and fees. The windows overlap by at least 896 days, so these 201 starts largely share one market history.

| Sizing | Median Calmar | Lowest Calmar | Worst drawdown | Median days from deepest trough to prior high | Median longest drawdown | Longest observed |
|---|---:|---:|---:|---:|---:|---:|
| 2× doubling | 0.415 | 0.191 | −18.08% | 322.8 | 390.5 days | 419.2 days |
| 4× doubling | **0.650** | 0.110 | −26.12% | **24.8** | 360.2 days | 453.7 days |
| **Volatility + drawdown** | **0.613** | **0.138** | **−18.88%** | **25.5** | **360.2 days** | **453.7 days** |
| Volatility only | 0.645 | **0.457** | **−12.92%** | **24.8** | 360.2 days | **360.2 days** |
| Drawdown only | 0.618 | 0.126 | −19.19% | 25.5 | 360.2 days | 455.2 days |

**Two recovery clocks matter.** The first starts at the bottom of the deepest drawdown and stops when the account regains its old high. The second runs from the previous equity high through the entire decline and recovery. Each account contributes its longest such period. The deepest decline and longest wait can occur at different times. Both clocks use four-hour closing equity in BTC.

In the 4× account started on 1 June, the deepest decline began in April 2025, bottomed in July and recovered in August. That took **108 days peak to peak** and **24.8 days from the trough**. A later 6.2% decline kept the account below its high from 24 August 2025 until 20 August 2026, a wait of **360.2 days**.

The chart stops at each three-year cutoff. The longest drawdown at that point was still open in **72 of 201** runs for 4× and volatility only, **45** for the combined rule and **zero** for 2×. The table follows all drawdowns already in progress through the remaining data, ending 17 December 2026. Every one of those unfinished longest spells recovered on 20 August 2026. New peaks after each cutoff are excluded. Some shorter spells remained open at the end of the data. The extra observations never enter Calmar.

![Calmar and longest time below the previous account high by daily starting date](results/adaptive.png)

## How the start date changed the winner

Each cell gives **Calmar / longest days below a high**, rounded to the nearest day, including follow-up. These are the eight starts used in the [previous comparison](CALMAR.md).

| 2023 start | 2× | 4× | Volatility + drawdown | Volatility only |
|---|---:|---:|---:|---:|
| 1 Jun | 0.414 / 391 | 0.648 / 360 | 0.615 / 360 | 0.644 / 360 |
| 1 Jul | 0.422 / 391 | 0.657 / 360 | 0.624 / 360 | 0.652 / 360 |
| 1 Aug | 0.429 / 391 | 0.666 / 360 | 0.635 / 360 | 0.661 / 360 |
| 1 Sep | 0.463 / 391 | 0.705 / 360 | 0.678 / 360 | 0.701 / 360 |
| 1 Oct | 0.467 / 391 | 0.712 / 360 | 0.686 / 360 | 0.708 / 360 |
| 1 Nov | 0.242 / 419 | 0.146 / 454 | 0.181 / 454 | 0.519 / 360 |
| 1 Dec | 0.279 / 419 | 0.171 / 454 | 0.215 / 454 | 0.576 / 360 |
| 18 Dec | 0.239 / 419 | 0.144 / 454 | 0.176 / 454 | 0.515 / 360 |

Among the three requested rules, **4× had the highest Calmar in 141 starts and 2× in 60**. Combined sizing beat 2× on both Calmar and longest recovery in 125 starts. It beat 4× on Calmar in 60 starts, with no faster peak-to-peak recovery in any start. The volatility-only control matched the 4× longest wait in 141 starts and improved both metrics in the other 60.

For the 18 December start, combined sizing recovered from its deepest trough in 298 days versus 386 days for 4×. The smaller position delayed its trough. Both accounts regained the previous high about 454 days after the peak.

## What changed the result

**One order explains much of the apparent protection.** For the 18 December account, high short-term volatility reduced the volatility-only long on 14 January 2024 from 0.50 to 0.425 BTC. That smaller loss made the next short's recovery price easier to reach. On 12 February the perpetual traded down to 0.05118 BTC per ETH.

| Sizing | Short entered 4 Feb | Buyback target on 12 Feb | Result |
|---|---:|---:|---|
| 4× | 1.000 BTC | 0.05098 | Missed |
| Volatility + drawdown | 0.677 BTC | 0.05065 | Missed |
| Volatility only | 1.000 BTC | 0.05137 | Filled and resumed at base |

Cutting the next trade's size also increases the price move needed to earn back the last loss. In this example the drawdown adjustment made the target harder to reach. Changing the short volatility window from 14 to 28 days lowered the volatility-only worst Calmar from **0.457 to 0.130** and increased its worst drawdown from **12.92% to 25.04%**. The seven-day window gave 0.472 and 12.54%. [Lookback tests](results/adaptive_lookback.csv)

**One extra basis point mattered.** The following table gives the median three-year **Calmar / longest observed days** at each cost, measured at the cutoff. Every cost change reruns all sizes and targets.

| Rule | 3 bp | 4 bp | 10 bp |
|---|---:|---:|---:|
| 2× | 0.415 / 391 | 0.412 / 391 | 0.381 / 391 |
| 4× | 0.650 / 360 | 0.647 / 360 | 0.622 / 360 |
| Volatility + drawdown | 0.613 / 360 | 0.352 / 419 | 0.332 / 422 |
| Volatility only | 0.645 / 360 | 0.641 / 360 | 0.618 / 360 |

For the 1 June account, the 26 February 2024 high was 0.06054. The combined rule's long recovery target moved from 0.06052 at 3 bp to 0.06055 at 4 bp. Missing by a tick left the larger long open into a reversal. Over the [full 1,296 days](results/adaptive_full.csv), combined Calmar fell from 0.549 to 0.318. Two trends supplied 0.2243 BTC of its 0.2246 BTC profit at 3 bp, including their base-size re-entries.

**Shorter windows changed the ranking.** Across 567 two-year starts at 3 bp, combined sizing had median Calmar 0.876 versus 0.852 for 4×, with a longer median maximum wait of 316 versus 288 days. Across 932 one-year starts, the figures were 1.002 versus 0.974 and 189 versus 188 days. More than half the longest spells were unfinished in both one-year groups. Volatility-only lost money in 111 one-year starts and its worst drawdown reached 25.12%. The three-year results do not define a risk limit.

## Exact sizing and execution

- Use Binance ETHBTC perpetual and the last completed spot MACD **signal line** (72, 156, 54). Enter long above zero and short below zero at the next H4 open. Stay flat at zero.
- Base order size is 0.25 BTC. Double after consecutive net losses across long and short trades, capping at 0.50 BTC for 2× and 1 BTC for 4×. These caps refer to order size relative to starting capital. Exposure can exceed remaining equity.
- Combined sizing starts with the 4× progression. For a raw multiplier `m`, use `1 + (m − 1) × V × D`. The progression follows the consecutive loss count. A win or breakeven resets it. Only the extra risk above base is reduced.
- `V = min(1, σ90 / σ14)`. Each volatility is the population standard deviation of completed four-hour spot log returns over the preceding 90 or 14 days. Use 1 if short volatility is zero.
- `D = max(0, 1 − drawdown / 20%)`. Measure drawdown after closing the previous trade, before paying for the new entry, against the highest previous H4 closing equity including initial capital. A 10% drawdown halves the extra size and 20% removes it. Positions are sized at entry. These levels are research assumptions and do not stop an existing loss. Each single-factor control sets the other factor to 1.
- Keep the original [Resume rule](RECOVERY.md). After a loss, close once net profit covers the last loss, historical funding, trading costs and an immediate base-size re-entry. Reverse earlier if the signal flips. Targets assume a full fill on touch and immediate re-entry at that price. Intrabar drawdowns, queue priority, slippage beyond the assumed fee and liquidation are unmodeled.
- Calmar is compound annual BTC growth divided by absolute maximum drawdown, using 365.25 days per year and equity marked every four hours. Returns include closing costs at the horizon. Follow-up reruns the same account without forced liquidation at the horizon and measures episodes whose peaks predate that horizon. Counts in [paired results](results/adaptive_pairs.csv) use the cutoff. [Follow-up records](results/adaptive_followup.csv) track later recoveries separately.

Run `python adaptive.py` from the repository root using the saved data. Run `python adaptive_chart.py` with the [chart dependencies](requirements-charts.txt) and `python -m unittest -q` for the checks.
