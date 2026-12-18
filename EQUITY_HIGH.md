# Slow H4 ETH/BTC — reset sizing at the previous equity high

**For the best three-year Calmar with the new exit, I would paper test 2× doubling.** It led on Calmar in 200 of 201 starts. It also improved Calmar and shortened the longest wait for an account high versus the previous 2× last-loss exit on every start. The median longest drawdown fell by about 100 days.

**For faster recovery, volatility-adjusted 4× is the stronger candidate.** Compared with 2× under the new exit, it cut the median longest drawdown by 79 days. Median Calmar slipped from 0.544 to 0.518 and the worst drawdown deepened from 20.7% to 29.8%. Standard 4× offered little additional benefit.

[Start-date chart](results/high.png) · [Summary](results/high_summary.csv) · [All runs](results/high_starts.csv) · [Matched comparisons](results/high_pairs.csv) · [Recovery orders](results/high_cycles.csv) · [Trades](results/high_trades.csv)

## What the three-year comparison shows

The primary test uses 201 fresh accounts per rule, starting every midnight UTC from **1 June to 18 December 2023**. Each account starts with 1 BTC and runs for 36 calendar months. The market history ends on 17 December 2026. Returns include historical funding and 3 basis points per fill. Calmar is annualized compound BTC growth divided by absolute maximum drawdown over the same period.

| Sizing with equity-high exit | Median Calmar | Lowest Calmar | Median max drawdown | Worst drawdown | Median longest drawdown | Longest drawdown across starts |
|---|---:|---:|---:|---:|---:|---:|
| 2× | **0.544** | **0.354** | **−16.8%** | **−20.7%** | 290.3 days | 315.8 days |
| 4× | 0.501 | 0.313 | −23.3% | −31.3% | 211.7 days | 252.8 days |
| Volatility-adjusted 4× | 0.518 | 0.333 | −22.5% | −29.8% | **211.3 days** | **250.5 days** |

**Recovery runs from the previous equity high to the first H4 close that equals or exceeds it.** Each run contributes its longest such wait, including time spent declining. Measuring only the rebound from the deepest trough gives medians of 134.5 days for 2×, 55.8 for 4× and 76.2 for volatility-adjusted 4×. The trough occurred earlier for the volatility-adjusted rule.

An order can fill intrabar and the reopened position can move before the close. Measured from the locked high to the actual fee-covered size reset, the median longest waits were **289.7 days for 2× and 208.5 days for both 4× rules**. An intrabar fill is timestamped at the end of its four-hour bucket. All longest drawdowns and longest reset waits in the primary equity-high test completed within their windows. Some shorter drawdowns were still open.

## What changed versus the last-loss exit?

| Sizing | Median Calmar, last loss → high | Median longest drawdown, days | Median max drawdown | Starts with improvements in both Calmar and time |
|---|---:|---:|---:|---:|
| 2× | 0.415 → **0.544** | 390.5 → 290.3 | −14.2% → −16.8% | **201/201** |
| 4× | 0.650 → 0.501 | 360.2 → 211.7 | −11.7% → −23.3% | 60/201 |
| Volatility-adjusted 4× | 0.645 → 0.518 | 360.2 → 211.3 | −11.7% → −22.5% | 0/201 |

The new target shortened the longest drawdown in all 603 matched comparisons. With the previous exit, the longest observed drawdown was still open at the three-year cutoff in 72 runs for each 4× rule. [Following existing drawdowns through the remaining data](results/high_followup.csv) confirmed the same direction of improvement in all 603 comparisons. Follow-up excludes new peaks after the cutoff and never enters Calmar.

The [previous volatility-adjusted strategy](ADAPTIVE.md) remains attractive if a higher Calmar and shallower drawdowns matter more than speed. With its new exit, the median fraction of H4 closes at least 10% below peak rose from **0.58% to 12.56%**.

![Three-year Calmar and time below the previous account high by daily starting date and exit rule](results/high.png)

## Sensitivity to start date

Each cell shows **Calmar / longest drawdown in days** with the equity-high exit. These are the eight dates from the [original start-date study](CALMAR.md).

| 2023 start | 2× | 4× | Volatility-adjusted 4× |
|---|---:|---:|---:|
| 1 Jun | 0.544 / 290.3 | 0.513 / 211.7 | 0.530 / 211.3 |
| 1 Jul | 0.543 / 290.3 | 0.510 / 211.7 | 0.528 / 211.3 |
| 1 Aug | 0.569 / 289.7 | 0.501 / 211.7 | 0.518 / 211.3 |
| 1 Sep | 0.595 / 289.7 | 0.519 / 211.7 | 0.537 / 211.3 |
| 1 Oct | 0.597 / 290.3 | 0.521 / 211.7 | 0.539 / 211.3 |
| 1 Nov | 0.394 / 315.8 | 0.338 / 252.5 | 0.357 / 250.5 |
| 1 Dec | 0.427 / 315.2 | 0.358 / 252.5 | 0.379 / 250.3 |
| 18 Dec | 0.398 / 315.8 | 0.340 / 252.5 | 0.357 / 250.3 |

The windows overlap by at least 896 days. **Every longest drawdown in the 603 primary equity-high runs began at the same 9 January 2024 peak.** The start dates change the entry price, sizing and recovery target while largely replaying the same market episode. Moving the start from 7 to 8 October lowered volatility-adjusted Calmar from 0.510 to 0.395 and extended its longest drawdown from 211.7 to 250.3 days.

## Shorter windows and higher costs

Each cell gives **median Calmar / median longest observed drawdown in days** with the equity-high exit. Recalculate every position and target at the stated cost.

| Window | Starts | Cost per fill | 2× | 4× | Volatility-adjusted 4× |
|---|---:|---:|---:|---:|---:|
| 36 months | 201 | 3 bp | 0.544 / 290.3 | 0.501 / 211.7 | 0.518 / 211.3 |
| 36 months | 201 | 4 bp | 0.540 / 290.3 | 0.498 / 211.7 | 0.515 / 211.7 |
| 36 months | 201 | 10 bp | 0.518 / 293.2 | 0.483 / 231.0 | 0.502 / 211.7 |
| 24 months | 567 | 3 bp | 1.057 / 284.5 | 1.215 / 160.8 | 1.200 / 160.8 |
| 12 months | 932 | 3 bp | 1.109 / 170.8 | 1.339 / 117.8 | 1.350 / 120.7 |

The ranking changed over shorter windows. The 4× rules led on median Calmar, but the worst one-year Calmar was −0.755 for 4× and −0.724 for volatility-adjusted 4×. At 12 months, the longest spell was still open for 413, 195 and 194 starts respectively in table order. At 24 months the counts were 135, 20 and 13. These unfinished durations are lower bounds.

## What the order does

1. Trade both directions of the Binance ETHBTC perpetual using the last completed spot MACD **signal line** (72, 156, 54). Enter long above zero and short below zero at the next H4 open. The normal entry is 0.25 BTC, with one sizing sequence across directions.
2. On the first realized net loss, lock the highest prior H4 closing equity, including the initial 1 BTC. Closing equity includes open P&L, paid entry fees and accrued funding. Hold the target fixed across later reversals. The account drawdown calculation independently tracks every H4 closing high.
3. Double after each loss up to 2× or 4× base. A partial win at a reversal retains the current multiplier until the target is met. Volatility-adjusted 4× applies `1 + (raw multiplier − 1) × min(1, σ90 / σ14)` at each new entry. Volatility uses the previous 90 or 14 days of completed four-hour spot log returns. The cap applies to order size and can exceed remaining equity.
4. Calculate the recovery order using the outstanding BTC deficit, accrued funding, entry cost, exit cost at the target price and the cost of reopening at base. Round in the profitable direction to a valid tick. If it fills, close the entire position and immediately reopen 0.25 BTC in the same direction. If a signal flips first, exit at the open and reset only when the net balance after a base entry would cover the locked high. Otherwise carry the outstanding deficit forward.

**Example from the 2× account started on 1 June 2023.** A short closed on 20 March 2026 for a 0.040435 BTC profit. The realized balance of 1.263836 BTC was still below the locked high of 1.301253, so the next long remained at 0.50 BTC. On 28 May a short closed with balance 1.301334 BTC. The new base entry cost 0.000075 BTC, leaving 1.301259 BTC after fees. The account had recovered the high and resumed at 0.25 BTC.

## Risk and reproducibility

- The largest entry relative to remaining equity in the 36-month accounts was 0.61× at 2×, 1.36× at 4× and 1.34× with volatility adjustment. Liquidations, intrabar equity lows, queue position and slippage beyond the assumed costs are unmodeled. The test assumes a resting order fills on touch and immediate re-entry at the same price. Requiring a one-tick trade-through left all three [full-period](results/high_full.csv) equity-high results unchanged at 3 bp.
- Profits depend heavily on two trends. Subtracting the two best signal periods while holding later sizes fixed leaves nonpositive P&L in 166 of 201 three-year 2× starts and every 4× start under either 4× sizing rule. Each signal period includes any base-size re-entry. This measures concentration only.
- Run `python equity_high.py` from the repository root with the bundled data, then `python equity_high_chart.py` with the [chart dependencies](requirements-charts.txt). Run `python -m unittest -q` for the checks. The account and order ledgers cover the full history and the latest fresh 36-month start. The latest possible data cutoff is 18 December 2026 at 00:00 UTC, exclusive.
