# Daily MACD on ETH/BTC: fixed size first, doubling second

> No longer the published rule. On 28 December 2026 the [four-hour rule with an EMA300 filter](H4_FILTER.md) replaced it, before any live account had started.

The four-hour strategy published on 28 December 2026 lost money before 2023, so it was withdrawn. This study applies a stricter order: use the **daily MACD line crossing zero**, require a profit at **one constant size** in every period, and only then test doubling as a way to recover faster.

![Both accounts since 2019](results/daily.png)

## Result

The rule passes. It made money at fixed size in each year from 2019 to 2022. Since 2023 it has been about flat. In BTC per 1 BTC of capital, 10 bp per fill, funding included:

| Period | Fixed size | Drawdown | Recovery sizing (2× cap) | Drawdown |
|---|---:|---:|---:|---:|
| June 2016 – 2018 | +209.0% | −34.9% | +166.1% | −67.3% |
| 2019 – 2022 | **+23.3%** | −14.3% | +54.6% | −14.8% |
| 2023 – 17 Dec 2026 | **+1.4%** | −23.9% | +16.0% | −43.2% |
| 2019 – 17 Dec 2026 | **+24.8%** | −28.5% | +57.5% | −35.7% |

| Year | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Fixed size | +2.3% | +10.3% | +8.0% | +1.3% | −6.5% | −12.5% | +20.0% | +3.0% |

## Rule

Daily spot closes at 00:00 UTC. MACD line = EMA(12) − EMA(26), with no smoothing. Long ETH/BTC above zero, short below, traded at the next open. Always 0.25 BTC per 1 BTC of starting capital.

*Recovery sizing:* 0.50 BTC after a losing trade, back to 0.25 at the first open after a daily close at the account's previous high. Never more.

## What was wrong before

- **The four-hour signal itself.** At fixed size it lost 5.1% from 2019 to 2022 and 15.2% to May 2023. Doubling turned the first number into +15.8% and hid the problem. See [results/early_spot.csv](results/early_spot.csv).
- **An invented cost.** The earlier test charged every short 5% a year. Binance publishes funding for ETHUSDT and BTCUSDT since January 2020, and the difference between the two is the real carry of an ETH/BTC position. In 2020 and 2021 it *paid* shorts 10% and 7% a year. Correcting it did not rescue the four-hour rule.
- **A late start.** Daily ETH/BTC prices exist from March 2016. The new test uses them.

## Which line crosses zero

The first daily version used the smoothed signal line, EMA(9) of the MACD line. The MACD line itself reacts sooner and did better before 2023.

| At fixed size | 2016 – 2018 | 2019 – 2022 | 2023 – now |
|---|---:|---:|---:|
| **MACD line crosses zero** (used) | +209.0% | +23.3% | +1.4% |
| Signal line crosses zero | +187.9% | +7.3% | +2.1% |
| MACD line crosses its signal line | +82.6% | +49.3% | −9.2% |

## How solid is it?

- **Before 2023, solid enough.** Ending in May 2023 instead, inside a losing stretch, still gives +18.9%. A full day of delay leaves +14.9% for 2019 – 2022, and double the cost +21.3%. [Delays](results/daily_delay.csv)
- **Since 2023, not.** A day of delay turns +1.4% into −4.6%, and double the cost into −0.9%.
- **Similar settings agree.** With a slow average of 35 days or less, 22 of 24 combinations made money in 2019 – 2022. With a longer one, 9 of 44 did. Since 2023, 62 of all 68 did, mostly by small amounts. [Grid](results/daily_grid.csv)
- **Two trends made it.** Since 2019 the best two earned 0.31 BTC. The other 85 together lost 0.06.

## Does doubling shorten recovery?

A little. In 72 two-year accounts started monthly from 2019 to 2024, the average longest wait for a new high fell from 456 to 403 days. It was shorter in 43 of them and never longer, but in half of all accounts it saved 11 days or less. The worst drawdown went from −32% to −60%. [Starts](results/daily_starts.csv)

It helped accounts opened in 2019 and 2024, when a trend followed soon. For accounts opened in 2022 and 2023 it saved almost no time and roughly doubled the loss.

Part of the extra return is only a bigger position. A constant 1.8×, the average size recovery sizing held, made +44.8% with a −42% drawdown since 2019, against +57.5% and −36%. From 2016 to 2018 the constant size did better. A 4× cap took the drawdown since 2019 to −65%.

## In a portfolio

Average monthly correlation with the 11 other strategies published on zembihf.xyz is −0.01, from −0.46 (Looped Basis, 40 months) to +0.22 (WeekendETH). [Correlations](results/portfolio_correlation.csv)

| Equal parts, evened out monthly | Drawdown since 2019 | Longest wait | Drawdown since 2022 | Longest wait |
|---|---:|---:|---:|---:|
| Other strategies only | −10.1% | 7 months | −4.6% | 4 months |
| plus this one, fixed size | −8.1% | 7 months | −4.7% | 4 months |
| plus this one, recovery sizing | −7.4% | 5 months | −4.8% | 4 months |
| This one alone, fixed size | −28.3% | 67 months | −26.2% | 51 months |
| This one alone, recovery sizing | −44.9% | 50 months | −44.9% | 50 months |

- Doubling is far safer inside a portfolio: its worst month cost 10.0% of this strategy's capital but 0.9% of an 11-part portfolio.
- It is also needed less there. The portfolio recovered in months with or without it.
- Moving money between strategies every month did more: since 2022 the drawdown was −4.8% against −12.7% when money was never moved. Leaving it earned more (42.9% against 33.3% a year) because Skew Momentum and CandleCTA grew very large.
- Adding this strategy lowered the portfolio's yearly return, since it earns less than the others.

The other series are published backtests, mostly chosen with hindsight. The correlation is informative, the level of return is not. [All portfolios](results/portfolio.csv)

## Reproduce

```bash
python daily_data.py            # prices and funding before June 2023
python daily.py                 # all tables
python h4_early.py              # the withdrawn four-hour rule, corrected
python portfolio.py --refresh   # correlations and portfolios
```

Until June 2023 the test trades spot prices with the funding difference of the two USDT perpetuals, and assumes 5% a year against either side before 2020. After that it uses the ETHBTC perpetual and its own funding. Liquidation and order-book depth are not modeled.
