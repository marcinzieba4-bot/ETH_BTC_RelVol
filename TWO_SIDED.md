# ETH/BTC on both sides of zero

> This earlier study uses the raw MACD line. The [current study](SIGNAL.md) uses the 9-day signal line and shares sizing across both directions.

**The fixed-size strategy gained 6.44% in BTC with a 20.70% drawdown.** Shorts earned 9.86% of starting capital and longs lost 3.43%. Of 41 trades, 3 of 21 longs and 9 of 20 shorts made money. The best trade was a long, and removing its contribution would turn every tested sizing rule negative.

## One position at a time

Calculate EMA(12) minus EMA(26) on the daily ETH/BTC spot close. At the next UTC open, go **long ETH/BTC** above zero, **short ETH/BTC** below zero and flat at exactly zero. Hold the ETH quantity until the direction changes. At a reversal, close the old trade, pay its costs and size the next trade. A long profits when ETH gains against BTC. A short profits when ETH loses ground against BTC.

The Binance ETHBTC perpetual test runs from 1 June 2023 through 17 December 2026. Start with 1 BTC and use a base entry size of 0.25 BTC. Each fill costs an assumed 7 bp. Returns include historical funding and use BTC as the unit of account. Drawdowns use daily closing equity. The [data and methods](CTA.md#data-and-reproducibility) cover timing and limitations, including the absence of intraday liquidation modeling.

## What happens after a loss?

- **Shared** doubles the next entry after a net loss, including a reversal to the other side. A losing long immediately increases the short.
- **Separate** keeps one multiplier per direction. A losing long increases only the next long. The short uses its own last result.

Size stays at the cap until a nonnegative result resets the applicable multiplier. The 2× and 4× caps limit entry size to 0.50 and 1.00 BTC. Neither limits the percentage of remaining equity at risk.

| Sizing | Long contribution | Short contribution | Combined return | Max drawdown | Excluding best trade¹ |
|---|---:|---:|---:|---:|---:|
| Fixed | −3.43% | +9.86% | +6.44% | −20.70% | −5.87% |
| Shared 2× | −3.14% | +17.41% | +14.27% | −37.77% | −10.34% |
| Separate 2× | −6.27% | +25.85% | +19.58% | −36.99% | −5.03% |
| Shared 4× | −2.56% | +45.07% | +42.51% | −62.94% | −6.70% |
| Separate 4× | −9.16% | +22.24% | +13.07% | −69.54% | −36.14% |

¹ Subtract the 10 July – 24 September 2025 long while leaving subsequent sizes unchanged. Contributions use the same starting balance and are rounded independently. The final open position is marked out at the last close for this historical test.

![Net contributions by side, returns and drawdowns](results/two_sided.png)

**Why the 4× results diverged.** The two shorts opened on 8 July and 20 December 2024 were each twice as large under shared sizing as under separate sizing. Those two trades alone added 29.95 percentage points to the shared result relative to separate sizing. The total difference was 29.44 points. It would be risky to depend on that sequence repeating.

**Exposure check.** For separate 2×, matching the time-weighted average entry size of each direction required a constant 0.4781 BTC long and 0.4225 BTC short. That retrospective control returned 10.12%, compared with 19.58% for the doubling rule. Increasing cost to 15 bp per fill left the separate 2× result at 16.80%. Delaying fills by one more day left 16.07%. The same 2× short-only strategy earned 25.85% with a 16.90% drawdown in the baseline window.

**Earlier market conditions.** In the January 2019 – May 2023 spot proxy the fixed-size mix earned 22.59%, with longs contributing +25.21% and shorts −2.62%. That simulation uses spot fills at 5 bp per side and excludes borrowing. The sources and assumptions differ from the perpetual test. The opposite contributions in that period make the case for evaluating both sides across more than one market cycle.

## Weekly straddles

A second test switches the fully winged option package each Friday. A positive Thursday MACD buys the ETH straddle and sells the BTC straddle. A negative MACD does the reverse. Wings stay near ±10% ETH and ±5% BTC and flip with the centers. Each unit uses $10,000 per asset. An exact zero skips the week. These trades depend on absolute moves at expiry, so the directional signal has a different interpretation.

Across 104 weeks, the rule lost **$8,734** at fixed size. Reversing the mapping lost **$1,973**. In the inverse mapping the shared and separate 4× rules made about $469 and $467, with settlement drawdowns of $6,306 and $6,783. An extra 0.30 bp per leg applied to the observed trades would consume both gains. The [options methodology](METHOD.md) describes the reconstructed marks.

## Reproduction

Run `python cta.py --legacy` for both account paths and the weekly option switch tests, `python two_sided_chart.py` for the plot and `python -m unittest -v` for the checks. The read-only `python cta.py --latest` command now prints the target based on the 9-day signal line.

[Summary](results/two_sided_summary.csv) · [Trade ledger](results/two_sided_trades.csv) · [Daily equity](results/two_sided_daily.csv) · [Timing and cost checks](results/cta_checks.csv) · [Options](results/cta_switch.csv) · [Weekly ledger](results/cta_switch_weekly.csv)
