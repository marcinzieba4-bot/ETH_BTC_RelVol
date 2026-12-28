# ETH / BTC trend and relative volatility

## Published strategy: ETH/BTC Trend

**[Strategy page](https://zembihf.xyz/Strategies/ETHBTCTrend/)** · **[What is on now](https://zembihf.xyz/Strategies/ETHBTCTrend/status/)** · **[Study](DAILY.md)** · Long ETH/BTC while the daily MACD line, EMA(12) − EMA(26), is above zero, short while it is below, always 0.25 BTC per 1 BTC of capital. In BTC it made 23.3% from 2019 to 2022, with a gain in each year, and 1.4% from 2023 to 17 December 2026, with a 28.5% largest drawdown. Its use is as an uncorrelated part of a portfolio. Doubling once after a loss is tracked as an option. It shortens recovery a little and deepens the worst drawdown a lot. Two fresh model accounts start on 29 December 2026, the first day nobody had seen when the rule was chosen. The slow four-hour version shown earlier was withdrawn because it lost money at fixed size before 2023. Its journal is in [live/h4](live/h4).

A daily job just after the 00:00 UTC close runs one command, then commits `live/`:

```bash
python live_refresh.py
```

It downloads new Binance days, updates both accounts and the [journal](live/nav.csv), logs the [signal](live/signals.csv), rebuilds both pages and patches the Strategy Desk, the strategies page and the desk feed on the site. The signal is current to the last daily close. The accounts are marked a day later, because Binance publishes perpetual prices the next morning. Recorded days are never rewritten. Funding is estimated from the premium index until Binance publishes the month, and any change to a recorded day goes to [revisions.csv](live/revisions.csv). `python live_refresh.py --local` skips the site, and `python live_deploy.py --dry-run` writes the patched site files to `live/patched/`. Uploading needs `boto3`, `AWS_Key` and `AWS_Pass`.

## Four-hour MACD with an EMA300 filter

**[Study](H4_FILTER.md)** · Long or short on the four-hour MACD signal line (12/26/9) only when the close is on the same side of EMA300, otherwise flat. With a martingale from 25% up to 100% it made 86.6% in BTC from 2023 to 27 December 2026 with an 11.9% drawdown, against 78.3% and 34.8% for the slow version. At fixed size it made 16.3% since 2023 and 44.2% from 2019 to 2022. Not published on the site.

## Monthly call spreads over the full history

**[10% OTM wings across 90 monthly expiries](WINGS.md)** · The final 24 trades gained $2,236, while the combined history lost $5,810 with a 43.24% settlement drawdown. The 52 last-Friday entries alone lost $730. The account never regained its original high in the full simulation. [Equity and monthly calendar](results/wings.png) · [Month-by-month ledger](results/wings_monthly.csv) · [Calmar and recovery](results/wings_summary.csv)

## Monthly options on the slow four-hour signal

**[Two ways to express the ETH/BTC signal with monthly options](MONTHLY.md)** · Over 24 monthly expiries, selling a put on the expected winner and a call on the other asset lost $4,316. Buying the winner’s call and selling the other call lost $4,146. Both finished 581 days below their April 2025 equity high. Adding 10% wings to the call pair earned $2,236, but lost $4,809 in an earlier bid/ask sample. [Chart](results/monthly.png) · [Monthly comparison](results/monthly_comparison.csv) · [Full results](results/monthly_summary.csv)

## Exit when the previous equity high is restored

**[Equity-high recovery on slow H4](EQUITY_HIGH.md)** · Switching from last-loss recovery to a fee-covered equity high improved both Calmar and the longest time underwater for 2× doubling on all 201 three-year starts. With the new exit, 2× led on median Calmar (0.544), while volatility-adjusted 4× shortened the median longest drawdown from 290 to 211 days at the cost of deeper losses. All three-year starts shared the same January 2024 peak. [Chart](results/high.png) · [Results](results/high_summary.csv) · [Recovery orders](results/high_cycles.csv)

## Adaptive sizing and time to regain an equity high

**[Slow H4 across 201 three-year starts](ADAPTIVE.md)** · Combining volatility and drawdown limits cut the worst drawdown from 26.1% with 4× doubling to 18.9%. It never shortened the longest wait for a new high. Volatility-only sizing nearly matched the 4× median Calmar (0.645 vs 0.650) and improved both Calmar and recovery in 60 starts. Its advantage depended heavily on one reversal. [Chart](results/adaptive.png) · [Results](results/adaptive_summary.csv) · [Follow-up](results/adaptive_followup.csv)

## Calmar ratio and recovery speed

**[Which ETH/BTC rule works best?](CALMAR.md)** · Slow four-hour MACD with doubling up to 4× base and a reset after recovery ranked second on full-period Calmar (0.576) and first on average recovery time capped at 90 days. The median loss recovered in 3.5 days. The account took 360 days to regain a previous high. A later start raised maximum drawdown from 11.62% to 25.70%, making the 2× cap worth paper testing alongside it. [Chart](results/calmar.png) · [Rankings](results/calmar.csv) · [Start dates](results/calmar_starts.csv)

## Exit after recovering the last loss

**[Taking profit on H4 and daily signals](RECOVERY.md)** · Close the position when net profit covers the last loss and costs. Compare waiting for a signal change with immediately reopening at normal size. With 2× doubling, the H4 wait rule recovered 60 of 95 eligible losses within 30 days. It earned 7.98% at 3 bp per fill but lost 6.61% at 10 bp. [Chart](results/recovery.png) · [Results](results/recovery_summary.csv)

## Four-hour ETH/BTC recovery study

**[Four-hour MACD and shared martingale](H4.md)** · At 3 bp per fill, doubling up to 4× shortened median realized recovery from 59.2 to 47.7 days. Maximum drawdown rose from 17.11% to 32.02%. Every H4 account was still below its previous peak after 480 days. [Chart](results/h4.png) · [Trades](results/h4_trades.csv) · [Recovery ledger](results/h4_losses.csv)

## Daily ETH/BTC trend

**[Critical review](AUDIT.md)** · The longer spot simulation contained 12 consecutive losses. Both 2× rules lost 36.49% of starting capital during that run. The review also checks loss size, market direction and execution volume.

**[MACD signal line with shared position sizing](SIGNAL.md)** · Go long above zero and short below zero using the 9-day EMA of MACD(12,26). Size the next trade from the last realized net loss across both directions. [Chart](results/signal.png) · [Trades](results/signal_trades.csv) · [Weekly options switch](SIGNAL.md#weekly-straddles)

From 1 June 2023 to 17 December 2026 the 2× loss-based rule gained **29.60% in BTC** with an **18.62% drawdown**. Fixed sizing gained 12.72% with a 12.40% drawdown. Just two of the 27 trades accounted for more than all the profits. The results warrant paper testing only.

Earlier studies use the unsmoothed MACD line. See [both directions](TWO_SIDED.md) and [short only](CTA.md) for historical comparisons.

## Weekly options

**Research decision — paper trade only.** At the assumed 3 bp of slippage per leg and standard fees, both directions lost money. Buying BTC and selling ETH improved the bare straddles from −$38.28 to −$15.65 per week. It also exposed the trade to much larger single-week losses.

[Long BTC / short ETH results](REVERSE.md) · [Long ETH / short BTC results](#long-eth--short-btc) · [Method](METHOD.md)

This is a trade on **how far the two assets finish from their strikes**. ETH can move sharply midweek and return to its strike for a zero gross payoff. The position has no dynamic delta hedge and does not directly capture the difference in realized variances.

## Long ETH / short BTC

Review each Friday at 09:00 UTC. Use Deribit inverse options expiring together the following Friday at 08:00 UTC. For each asset choose the listed strike nearest its forward as the center. Round each wing to the nearest available out-of-the-money strike.

| Asset | At the center | Below the center | Above the center |
|---|---|---|---|
| ETH | Buy call and put | Sell put near −10% | Sell call near +10% |
| BTC | Sell call and put | Buy put near −5% | Buy call near +5% |

Use the same underlying quantity on all four legs **within each asset**. Match ETH and BTC in entry USD index notional. Keep BTC fully covered even when testing a smaller ETH wing sale. Hold to expiry. The fixed-size options test resets to the base size every week. Tighter BTC wings limit the short exposure sooner. Wider ETH wings leave room for ETH to keep earning after the BTC payout has stopped growing.

### What the wings cost

The test covers **104 consecutive weeks** from 13 December 2024 through 11 December 2026. Each week resets to $10,000 per asset, with fractional quantities to isolate the structures. These are modeled USD changes, with no compounding. Entry premiums use reconstructed marks with 3 basis points of adverse execution per leg. Net P&L includes trading and delivery fees.

| Weekly structure | Mean opening debit¹ | Mean net P&L | Win rate | Worst week | Best week |
|---|---:|---:|---:|---:|---:|
| Bare straddles, risk benchmark only | $232.77 | −$38.28 | 34.6% | −$1,032 | +$2,024 |
| Buy BTC protection | $391.38 | −$51.29 | 29.8% | −$784 | +$2,146 |
| Also sell half-size ETH wings | $329.43 | −$59.38 | 29.8% | −$709 | +$1,264 |
| Also sell full-size ETH wings | $267.49 | **−$67.48** | 36.5% | **−$633** | +$517 |

¹ Net premium plus entry fees. The half-size case keeps half of the additional ETH payoff beyond either wing.

The BTC wings cost $152.63 and paid $146.00 per week on average. Selling full ETH wings brought in $129.65 and surrendered $139.76 per week on average. These comparisons include modeled slippage and exclude fees. The ETH sale reduced net P&L by **$16.18 per week** after its additional fees. The biggest improvement was the smaller single-week loss. Repeated small losses still produced a large drawdown.

![Comparison of cumulative P&L and drawdowns](results/comparison.png)

- **Before costs**, the fully winged package paid $203.70 against a reconstructed mark debit of $219.75, a $16.05 shortfall. Trading at marks with eligible combo fee discounts still lost $31.74 per week including fees.
- All nine combinations of ETH widths 7.5%, 10%, 12.5% and BTC widths 4%, 5%, 6% had negative sample means. The full-wing baseline lost $34.53 per week in the first 52 weeks and $100.42 in the second 52.
- Matching net option vega after wings required a median 1.51 times and as much as 6.32 times the BTC notional relative to ETH. It lost $46.24 per week on average and increased the worst observed loss to $741. Equal dollar sizing keeps risk easier to interpret. It leaves residual exposure to a common volatility move.

[Weekly ledger](results/weekly.csv) · [Summary](results/summary.csv) · [Width, cost and sizing tests](results/sensitivity.csv) · [Data and calculations](METHOD.md)

## When to skip

For a paper test, price the full eight-leg structure each week and only consider it if the debit leaves room for a gain.

1. Apply each of the **previous 26** completed weeks’ paired ETH and BTC settlement returns to today's index prices. Value today's exact strikes at those 26 pairs of hypothetical delivery prices.
2. Average the net intrinsic payouts after delivery fees. Subtract **25 bp of ETH notional** for a buffer. This gives the maximum debit including entry fees. Skip if the quoted debit exceeds it.
3. Require all eight quotes, sufficient displayed size, a risk budget that fits a whole lot, and a positive payoff at both ETH wings even against the wider BTC loss plus costs. Check collateral and margin separately.

The price test alone passed **4 of 78** eligible weeks, all from 26 December 2025 through 30 January 2026. Two won and two lost, totaling +$294.72. Removing the best observation turns that into a loss. With 6 bp of slippage per leg and standard fees, none passed. A simpler rule buying whenever the ETH/BTC ATM implied-volatility ratio was below its previous 26-week median lost $57.95 per trade across 46 entries. These are exploratory tests on the same history. There is too little independent evidence to deploy the filter.

## Example with quoted prices

The [saved ticket](results/example.txt) uses public bids and asks observed on **17 December 2026 at 22:46 UTC** for expiry 25 December. This Thursday snapshot illustrates pricing outside the entry window. It is not a current order or fill.

| Leg | Quantity per option | Strikes |
|---|---:|---|
| Buy ETH straddle | 3 ETH | 1,470 put and call |
| Sell ETH wings | 3 ETH | 1,330 put and 1,600 call |
| Sell BTC straddle | 0.1 BTC | 46,000 put and call |
| Buy BTC wings | 0.1 BTC | 44,000 put and 48,000 call |

**Skip.** The $98.93 premium and $10.79 entry fees add up to $109.72. The trailing payout estimate is $56.80, giving a $45.75 debit limit after the buffer. With BTC at its center, ETH needs to finish more than $36.57 from 1,470 to cover the entry cost. At or beyond either BTC wing, ETH needs a move of more than $103.24. Both thresholds exclude delivery fees.

The maximum BTC intrinsic loss is $200. The worst outcome before delivery fees is **−$309.72** when ETH finishes at 1,470 and BTC reaches or passes a wing. The following scenarios include estimated delivery fees.

| ETH delivery / BTC delivery | 44,000 | 46,000 | 48,000 |
|---|---:|---:|---:|
| 1,330 | +$109.02 | +$309.68 | +$108.96 |
| 1,470 | −$310.38 | −$109.72 | −$310.44 |
| 1,600 | +$78.90 | +$279.56 | +$78.84 |

Deribit inverse options settle in coin. These USD figures assume conversion of premiums at entry and intrinsic payouts at delivery. Coin collateral, changing USD delivery fees, liquidation and incomplete fills can all change account losses. A capped expiry payoff does not guarantee a margin limit.

## Run locally

Python 3.11+ is sufficient for the research, tests and read-only quote tool. Run from the repository root. No keys are required. No code submits orders.

```bash
python -m unittest -v
python h4.py
python recovery.py
python cta.py
python cta.py --latest
python research.py
python ticket.py
python ticket.py --reverse
```

Run `python cta.py` for the signal-line study and `python cta.py --latest` for the latest completed daily signal. Use `python cta.py --legacy` to reproduce the earlier MACD line studies.

The default ticket buys ETH and sells BTC. Add `--reverse` to buy BTC, sell ETH and reverse the wings at the same strikes. For a fresh paper ticket, replace the example date with the desired future Friday. The tool fills missing completed weeks from public data in memory, then checks live quotes. The eligible window runs from 09:00 until 09:10 UTC on the Friday seven days before expiry. The $500 example is a hypothetical stress budget, not an account allocation.

```bash
python ticket.py --expiry 2026-12-25 --risk 500
```

To rebuild the figures, install the optional plotting dependencies and run `python h4_chart.py`, `python signal_chart.py` and `python charts.py`. See [METHOD.md](METHOD.md) for historical refresh commands and limitations.
