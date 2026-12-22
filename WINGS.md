# ETH/BTC monthly call spreads with 10% wings

**The recent gain did not hold up over the full history.** A $20,000 account ended at $14,190 after 90 monthly expiries from June 2019 through November 2026. It reached a low of $11,352 on 30 August 2024 and never regained its starting balance. The 90-month series combines three sources with two entry schedules. Treat it as an illustration of the historical path. The last-Friday subset and a separate model using one pricing method also lost money.

[Monthly ledger](results/wings_monthly.csv) · [Annual results](results/wings_annual.csv) · [All comparisons](results/wings_summary.csv) · [DVOL model](results/wings_model.csv) · [Original two-leg comparison](MONTHLY.md)

![Equity at each monthly settlement and calendar of net dollar P&L](results/wings.png)

## The four calls

Use the sign of the ETH/BTC **MACD signal line** on completed four-hour Binance spot bars, computed as EMA(54) of EMA(72) minus EMA(156). A positive reading favors ETH. A negative reading favors BTC. A zero reading stays flat. No signal was zero at a roll.

| Signal | ETH at the money | ETH about 10% OTM | BTC at the money | BTC about 10% OTM |
|---|---|---|---|---|
| Up | Buy call | Sell call | Sell call | Buy call |
| Down | Sell call | Buy call | Buy call | Sell call |

Use one expiry for all four calls. The upper call on each asset has the same absolute quantity as its ATM call. Each vertical spread uses $10,000 in underlying index notional at entry. Hold to expiry, then return to the same fixed size with no loss multiplier. There is no intramonth switching or recovery exit.

For an up signal, the ETH spread earns the positive amount above its lower strike, capped at its strike width. The BTC spread owes that amount on BTC. A down signal swaps the sides. Net P&L includes the difference in premiums, entry slippage and fees. A strong rally in both assets can push both spreads to their caps, leaving little relative payoff. The actual widths depend on the listed strikes. A 10% target does not guarantee a $1,000 maximum loss on every trade.

## Calmar and recovery

Each comparison starts with $20,000. Equity carries across all 90 expiries in the first row. The other rows restart at their own first trade. They overlap and cannot be added.

| History | Months | Net P&L | Max drawdown | Calmar | Days below peak at end |
|---|---:|---:|---:|---:|---:|
| Combined, Jun 2019 – Nov 2026 | 90 | −$5,810 | 43.24% | −0.104 | 2,736 |
| Last-Friday entries only, Jul 2022 – Nov 2026 | 52 | −$730 | 18.88% | −0.045 | 1,519 |
| Recent reconstructed marks, Nov 2024 – Nov 2026 | 24 | +$2,236 | 3.75% | 1.455 | 392 |
| Single DVOL model, Mar 2021 – Nov 2026 | 68 | −$1,902 | 24.70% | −0.071 | 2,072 |
| DVOL model on the same recent dates | 24 | +$2,338 | 3.78% | 1.507 | 455 |

All five comparisons ended below their respective highs. These waiting times remain open. Calmar is annualized growth divided by the absolute maximum settlement drawdown. Collateral P&L, interest, margin, liquidation, contract rounding and intramonth marks are omitted. Intramonth drawdowns could be larger.

**Why the two-year result looks different.** The 66 earlier expiries lost $8,046. January, April and August 2025 earned $2,622 together. The other 21 recent months lost $386. This concentration is a sensitivity check, and the reported totals include all months. The separate DVOL model likewise lost $4,240 in its first 44 months and earned $2,338 in its final 24. Changing the start date matters even when pricing conventions stay fixed.

## Where the prices came from

| Expiries | Source | Rolls | Net P&L | Check on all four legs | Months passing |
|---|---|---:|---:|---|---:|
| Jun 2019 – Jul 2022 | Deribit bid and ask via Tardis | 38 | −$5,080 | Sufficient displayed size | 27 |
| Aug 2022 – Nov 2024 | Deribit last trades | 28 | −$2,966 | Sufficient total volume over the hour | 20 |
| Dec 2024 – Nov 2026 | Deribit reconstructed marks | 24 | +$2,236 | A trade in each selected call | 21 |

- **Bid and ask.** Use the midnight signal on the first day of the month. Buy at the ask and sell at the bid for that month's last Friday. Use snapshots 30 seconds after midnight for the original 37 entries. The available July 2022 data cover only the first 16.7 seconds of option updates, so the additional July entry uses 15 seconds and lost $271.43. It settled on 29 July before the next entry that morning. The exchange timestamp and receipt time both had to precede the cutoff. [Derived quote results](data/wings_quotes.csv)
- **Last trades.** At 09:00 UTC on the last Friday, use the signal from 08:00 and options expiring the following month's last Friday. Retain the [original ATM calls](data/monthly_candles.csv). Target the closest upper strike to 110% of the 08:00 delivery index, strictly above the center and index. Check up to five candidates through 120% of spot on the $100 ETH or $1,000 BTC grid. Use the last positive-volume minute close from 08:00 to 08:59. All 56 upper calls traded. Their strikes ranged from 6.87% to 12.27% above the index. Across all four legs, individual trades could be up to 59 minutes old. [Upper calls](data/wings_calls.csv)
- **Reconstructed marks.** Keep the same last-Friday schedule. Select strikes near the forward and 110% of the forward. Use the previous hour's observed strike volatilities to reconstruct prices at 09:00. The [original methodology](MONTHLY.md#pricing-quality-and-execution-limits) and [trade details](results/monthly_spreads.csv) apply unchanged.
- **DVOL check.** Use the same 08:00 last-Friday signal throughout. Model both calls at exact hypothetical strikes of 100% and 110% of the delivery index, using each asset's 30-day Deribit volatility index at 08:00. This omits skew, term structure, forward basis, listed strike rounding and the hour until 09:00. It is a model sensitivity and overlaps the other samples.

None of the coverage checks guarantees a simultaneous fill. The first 38 trades cross a historical bid/ask spread. The remaining trades rely on asynchronous prints or estimated marks, which can understate trading costs. All periods then apply 3 bp of adverse slippage per leg plus the [same trading and delivery fees](MONTHLY.md#accounting-and-risk). In the ledger, costs include the difference between exchange marks and crossed quotes for the first 38 trades. The model assumes immediate conversion of inverse cash flows into USD.

## Reproduce

Run from the repository root with Python 3.11 or newer. The chart uses pandas and matplotlib.

```bash
python wings.py
python wings_chart.py
python -m unittest -q
```

The supplied files support an offline replay. To refresh the additional [Deribit](https://docs.deribit.com/) calls or the derived results from [Tardis](https://docs.tardis.dev/) first-day samples, use the optional commands below. Provider availability and transfer limits apply. Keep the two caches outside the repository. The public files contain only derived results from the quote sample.

```bash
python wings_data.py calls --cache /path/to/deribit-cache
python wings_data.py quotes --cache /path/to/tardis-cache
python wings.py
python wings_chart.py
```
