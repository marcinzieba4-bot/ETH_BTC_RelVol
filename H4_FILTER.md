# Four-hour MACD with an EMA300 filter and a capped martingale

**The fast rule (12/26/9) beat the slow one (72/156/54): the same kind of gain since 2023 with a third of the drawdown. It also made money at fixed size, both before and after 2023. Optimizing the settings adds little and did not work ahead of time. Nearly half of the martingale's gain came from the order in which trades happened to fall.**

![Accounts since 2023](results/h4_filter.png)

## The rule

- **Long:** MACD signal line above zero and close above EMA300. **Short:** signal line below zero and close below EMA300. **Flat:** the two disagree.
- Decided on a closed four-hour candle, traded at the next open. No stop or target.
- **Size:** 25% of initial equity, doubled after each losing trade up to 100%, back to 25% after a profitable one. Longs and shorts share the sequence.
- **Costs:** 3 bp per fill plus historical funding. Results are in BTC on a 1 BTC account, through 27 December 2026.

Binance's ETHBTC perpetual starts on 1 June 2023. January to May 2023 uses spot prices with ETHUSDT minus BTCUSDT funding, and so do 2020 to 2022. 2019 has no funding files, so either side is charged 5% a year.

## Results since 2023

| | 12/26/9 | Slow 72/156/54 |
|---|---:|---:|
| Return, martingale | **+86.6%** | +78.3% |
| Return a year | +16.9% | +15.6% |
| Largest drawdown | **−11.9%** | −34.8% |
| Calmar ratio | **1.42** | 0.45 |
| Longest wait for a new high | **420 days** | 739 days |
| Trades, share that won | 213, 26% | 129, 19% |
| Longest losing run | 9 trades | 14 trades |
| Return, fixed 25% | +16.3% | +16.4% |
| Drawdown, fixed 25% | −9.1% | −13.0% |
| Longest wait, fixed 25% | 490 days | 789 days |

| Fresh account each year, martingale | 2023 | 2024 | 2025 | 2026 |
|---|---:|---:|---:|---:|
| 12/26/9 | +9.0% | +18.2% | +46.7% | +12.5% |
| Slow 72/156/54 | −18.7% | +9.1% | +78.0% | +12.9% |

## Before 2023

| 2019 to 2022 | 12/26/9 | Slow 72/156/54 |
|---|---:|---:|
| Return, fixed 25% | +44.2% | +18.6% |
| Drawdown, fixed 25% | −14.3% | −13.9% |
| Return, martingale | +138.9% | +62.2% |
| Drawdown, martingale | **−35.8%** | −34.6% |

The fast rule passes at fixed size. Its martingale drawdown was three times what it has been since 2023: from February to June 2019, 28 of 31 trades lost, the last 13 in a row. Size for −36%, not −12%.

## Capping the martingale lower

| 12/26/9 since 2023 | Return | Drawdown | Calmar | Longest wait |
|---|---:|---:|---:|---:|
| Up to 100% | +86.6% | −11.9% | 1.42 | 420 days |
| Up to 50% | +36.1% | −11.4% | 0.70 | 490 days |
| Fixed 25% | +16.3% | −9.1% | 0.42 | 490 days |

From 2019 to 2022 the 50% cap had the best Calmar ratio of the three: 0.79 (+98.4%, −23.6% drawdown) against 0.68 for the 100% cap and 0.67 at fixed size.

## Optimizing for Calmar and recovery time

8,800 combinations were tried: fast 6 to 72, slow 18 to 208, signal 5 to 54, filter off or 100 to 1,200. Only three beat 12/26/9 with EMA300 on both goals.

| Martingale since 2023 | Return | Drawdown | Calmar | Longest wait | 2019–2022 Calmar |
|---|---:|---:|---:|---:|---:|
| 12/26/9, EMA300 (yours) | +86.6% | −11.9% | 1.42 | 420 days | 0.68 |
| 10/26/12, EMA300: highest Calmar | +92.6% | −11.2% | 1.60 | 419 days | 0.68 |
| 10/26/12, EMA250: balanced | +81.6% | −12.2% | 1.32 | 395 days | 0.91 |
| 12/39/7, EMA250: shortest wait | +65.6% | −16.1% | 0.84 | 298 days | 0.85 |

The balanced one is, among the nine settings no other beats on both goals, the one whose neighbours also scored best.

**These gains are too small to act on, because past winners did not stay winners:**

- Settings that did best in 2023–2024 tended to do worst in 2025–2026 (rank correlation −0.61). Between 2019–2022 and the years since, there was almost no link (+0.13).
- Picking each year's settings from earlier data only made −38% to +51% in total over 2023 to 2026, depending on the method. Leaving 12/26/9 with EMA300 alone made +86%.
- The typical setting had a Calmar ratio of 0.25. Yours ranks 5th of 8,800, so expect less than 1.42 from here.
- The filter length matters most. With 12/26/9, EMA200 to EMA300 gave a Calmar ratio of 1.1 to 1.4. EMA400 gave 0.4.

## What could go wrong

- **The martingale got a lucky order.** The same 213 trades in random order made +48% in the middle case and +78% or more only one time in twenty. A constant 69% position, the martingale's average, made +45.4% with an −18.8% drawdown.
- **It has to be on time.** One candle late, the martingale made +34.1% with a −21.4% drawdown. Fixed size barely changed: +14.4%.
- **All the profit came from trades at 100% size:** +1.01 BTC. Trades at 25% and 50% lost 0.14 BTC together. One long trade in July 2025 made 0.32 BTC.
- **Costs:** at 5 bp per fill +80.7%, at 10 bp +64.9%.
- Drawdowns use four-hour closes. Liquidation and order book depth are not modeled.

## Looking for mistakes in the backtest

A result this good is often a mistake, so [h4_filter_audit.py](h4_filter_audit.py) tries to break it with data and code the study did not use. **No mistake was found. The headline is on the high side of what the rule normally gives.**

| Since 2023 | Martingale | Drawdown | Fixed 25% |
|---|---:|---:|---:|
| As published | +86.6% | −11.9% | +16.3% |
| Candles rebuilt from raw one-minute files | +86.6% | −12.0% | +16.3% |
| Average price real takers got in the first 5 minutes, 3 bp fee | +83.1% | −12.1% | +16.2% |
| The same at a 5 bp fee, close to Binance's standard rate | +77.2% | −13.0% | +14.0% |
| Signal from the perpetual's price instead of spot | +82.9% | −11.8% | +16.8% |
| Every trade 30 minutes late | +90.6% | −11.1% | +17.6% |
| Every trade 1 hour late | +80.1% | −12.6% | +14.7% |
| Every trade 2 hours late | +41.0% | −20.0% | +13.7% |
| Candles starting at 24 different times, worst | +26.9% | −30.7% | +5.2% |
| Candles starting at 24 different times, middle | +69.2% | −18.6% | +11.4% |
| Candles starting at 24 different times, best | +92.2% | −11.9% | +17.4% |

Each column of the last three rows is ranked on its own.

- **Prices and funding are right.** 19,682 candles were rebuilt from raw files, checked against Binance's published SHA-256 sums. The signal price is identical since 2019, and so are the results.
- **Fills are realistic.** At the 375 perpetual fills, takers on our side paid 0.2 bp more than the study's price over the first five minutes. Within 0.2% of the price the book held 4.8 BTC at a typical signal and 2.5 BTC in the thinnest tenth, so split orders above about 2 BTC.
- **No look-ahead.** On the same price moves in random order, the rule earned nothing on average (−1.4% at fixed size, −3.4% with the martingale, before costs).
- **Luck is an unlikely explanation, but not ruled out since 2023 alone.** Random prices matched the fixed-size result 8.8% of the time since 2023 and 0.5% since 2019. For the martingale it was 2.4% and 0.15%.
- **Midnight was a lucky start.** All 24 candle start times made money in both periods, but midnight beat 21 of the other 23 since 2023. From 2019 to 2022 the worst start time had a −49% martingale drawdown.
- **Three trades matter a lot.** Without them, fixed size made nothing since 2023 and the martingale made 26.7%.
- **Other coins agree less than before.** At fixed size the same rule made money on all 12 other pairs from 2019 to 2022, but on 11 of 18 since 2023, and on only 6 of the 12 that trade against BTC. On LTC/BTC it lost 41%, and the martingale lost more than the whole account.

**What to expect:** +48% (random trade order) to +69% (typical start time) over four years like these, and a drawdown of a third to a half at some point.

## Next to the other strategies

Monthly correlation with the 11 other published strategies averages +0.08. In equal parts evened out monthly since 2022, adding the martingale took the portfolio's largest drawdown from −4.6% to −4.3%, and its own worst month cost the portfolio 0.8%. With the daily MACD rule the correlation is +0.59, so treat the two as one bet.

## On the site

This rule has been the published [ETH/BTC Trend](https://zembihf.xyz/Strategies/ETHBTCTrend/) strategy since 28 December 2026. It replaced the [daily MACD line](DAILY.md), which made less at fixed size both before 2023 (+23.3%) and since (+1.4%). Two fresh model accounts, martingale and fixed size, start on 29 December 2026 at 00:00 UTC.

## Reproduce

```bash
python h4_filter_study.py   # about a minute
python h4_filter_audit.py   # downloads 200 MB of raw files once, then about a minute
python h4_filter_chart.py
python -m unittest test_h4_filter
```

The tests rebuild the account candle by candle with separate code, compare it with the repository's older simulator, and check that later prices never change earlier trades. Files: [summary](results/h4_filter.csv), [all settings](results/h4_filter_grid.csv), [year-by-year choice](results/h4_filter_walk.csv), [trades](results/h4_filter_trades.csv), [other figures](results/h4_filter_facts.csv), [audit](results/h4_filter_audit.csv), [audit figures](results/h4_filter_audit_facts.csv), [other coins](results/h4_filter_audit_coins.csv).
