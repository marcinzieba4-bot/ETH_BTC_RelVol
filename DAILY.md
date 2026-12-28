# Daily MACD on ETH/BTC: fixed size first, doubling second

The four-hour strategy published on 28 December 2026 lost money before 2023, so it was withdrawn. This study applies a stricter order: use the **daily** MACD signal, require a profit at **one constant size** in every period, and only then test doubling as a way to recover faster.

![Both accounts since 2019](results/daily.png)

## Result

The daily signal passes, narrowly. In BTC per 1 BTC of capital, 10 bp per fill, funding included:

| Period | Fixed size | Drawdown | Recovery sizing (2× cap) | Drawdown |
|---|---:|---:|---:|---:|
| June 2016 – 2018 | +187.9% | −32.6% | +123.6% | −56.9% |
| 2019 – 2022 | **+7.3%** | −15.8% | +38.7% | −18.3% |
| 2023 – 17 Dec 2026 | **+2.1%** | −19.8% | +10.7% | −36.3% |
| 2019 – 17 Dec 2026 | **+9.3%** | −28.9% | +42.9% | −36.5% |

About 1% a year at fixed size since 2019 is a small edge. It is worth holding only as one part of a portfolio.

## What was wrong before

- **The four-hour signal itself.** At fixed size it lost 5.1% from 2019 to 2022 and 15.2% to May 2023. Doubling turned the first number into +15.8% and hid the problem. See [results/early_spot.csv](results/early_spot.csv).
- **An invented cost.** The earlier test charged every short 5% a year. Binance publishes funding for ETHUSDT and BTCUSDT since January 2020, and the difference between the two is the real carry of an ETH/BTC position. In 2020 and 2021 it *paid* shorts 10% and 7% a year. Correcting it did not rescue the four-hour rule.
- **A late start.** Daily ETH/BTC prices exist from March 2016. The new test uses them.

## Rule

Daily spot closes at 00:00 UTC. MACD line = EMA(12) − EMA(26), signal line = EMA(9) of that. Long ETH/BTC above zero, short below, traded at the next open. Always 0.25 BTC per 1 BTC of starting capital.

*Recovery sizing:* 0.50 BTC after a losing trade, back to 0.25 at the first open after a daily close at the account's previous high. Never more.

## How solid is it?

- **Two trends made it.** Since 2019 the best two earned 0.30 BTC and the other 65 together lost 0.21.
- **Nearby settings mostly fail.** Of 180 combinations of fast, slow and signal lengths, all made money in 2016 – 2018, but only 40 in 2019 – 2022 and 151 since 2023. [Grid](results/daily_grid.csv)
- **Being late costs money.** Trading at 12:00 UTC gives −0.2% for 2019 – 2022, a full day late −12.0%. Since 2023 later was slightly better, so part of this is noise. [Delays](results/daily_delay.csv)
- **Other readings of the same MACD** made +23% (MACD line above zero) and +49% (MACD line above its signal line) in 2019 – 2022, and +1% and −9% since. They were looked at afterwards and are not a reason to switch.
- **The end date matters.** Ending in May 2023, inside a run of 12 losing trades, the fixed account from 2019 stands at −3.0%.

## Does doubling shorten recovery?

Yes. In 72 two-year accounts started monthly from 2019 to 2024, the typical longest wait for a new high fell from 427 to 298 days and was never longer. The worst drawdown went from −31% to −57%. [Starts](results/daily_starts.csv)

Part of the extra return is only a bigger position. A constant 1.8×, the average size recovery sizing held, made +16.8% with a −45% drawdown since 2019, so the timing helped. From 2016 to 2018 the same comparison went the other way. A 4× cap took the drawdown since 2019 to −57%.

## In a portfolio

Average monthly correlation with the 11 other strategies published on zembihf.xyz is +0.01, from −0.27 (Looped Basis) to +0.20 (CandleCTA). [Correlations](results/portfolio_correlation.csv)

| Equal parts, evened out monthly | Drawdown since 2019 | Longest wait | Drawdown since 2022 | Longest wait |
|---|---:|---:|---:|---:|
| Other strategies only | −10.1% | 7 months | −4.6% | 4 months |
| plus this one, fixed size | −8.4% | 7 months | −5.0% | 4 months |
| plus this one, recovery sizing | −7.6% | 5 months | −5.5% | 4 months |
| This one alone, fixed size | −25.2% | 67 months | −25.1% | 52 months |
| This one alone, recovery sizing | −41.9% | 52 months | −41.9% | 52 months |

- Doubling is far safer inside a portfolio: its worst month cost 10.4% of this strategy's capital but 0.9% of an 11-part portfolio.
- It is also needed less there. The portfolio recovered in months with or without it.
- Moving money between strategies every month did more: since 2022 the drawdown was −5.5% against −12.7% when money was never moved. Leaving it earned more (42.8% against 33.0% a year) because Skew Momentum and CandleCTA grew very large.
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
