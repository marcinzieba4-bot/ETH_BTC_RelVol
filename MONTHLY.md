# Trading the slow ETH/BTC signal with monthly options

**Neither uncapped trade earned a positive return over the latest 24 monthly expiries.** The long/short calls tracked the relative direction more closely. Both structures sold the same uncovered call, and two sharp ETH rallies erased the gains from the other 22 months. I would keep both in research.

**[Follow-up covering all 90 monthly expiries with 10% wings](WINGS.md)** · [Equity and monthly calendar](results/wings.png)

[Monthly comparison](results/monthly_comparison.csv) · [Full trades](results/monthly_trades.csv) · [Strategy statistics](results/monthly_summary.csv) · [Earlier quote test](results/monthly_quotes_summary.csv)

| ETH/BTC signal at the roll | Sell both options | Long/short calls |
|---|---|---|
| Above zero, up | Sell ETH put and BTC call | Buy ETH call and sell BTC call |
| Below zero, down | Sell ETH call and BTC put | Buy BTC call and sell ETH call |

Use the **signal line** of MACD(72, 156, 54) on Binance ETH/BTC four-hour closes. Evaluate it at 08:00 UTC on the last Friday of each month. At 09:00 UTC take the direction once and hold to 08:00 UTC on the following month's last Friday. A zero reading would stay flat. Use the strike closest to each asset's estimated forward among strikes observed that morning. Reset each side to $10,000 of entry index notional every month. There is no intramonth switching, early recovery exit or martingale.

## Recent monthly rolls

The first position opened on 29 November 2024. The last expired on 27 November 2026. Returns below use reconstructed Deribit marks, 3 bp of adverse execution per option and exchange fees. Sizing stays fixed against an illustrative $20,000 starting account.

| At the money | Sell both | Long/short calls |
|---|---:|---:|
| Net P&L | −$4,316 | −$4,146 |
| Mean per month | −$180 | −$173 |
| Median per month | +$8 | +$49 |
| Profitable months | 12 / 24 | 14 / 24 |
| Worst month, July 2025 | −$3,531 | −$3,664 |
| Total return | −21.58% | −20.73% |
| Maximum drawdown | −34.88% | −34.43% |
| Calmar | −0.329 | −0.320 |
| Time below the 25 April 2025 high | 581 days, still open | 581 days, still open |

![Cumulative net P&L with entry directions and the worst monthly expiries](results/monthly.png)

### What drove the losses

| Signal | Correct direction at expiry | Sell both, net | Long/short calls, net |
|---|---:|---:|---:|
| Up | 3 / 10 | +$891 | +$36 |
| Down | 10 / 14 | −$5,207 | −$4,182 |

**The down signal was often right and still lost money.** For the two trades ending on 30 May and 25 July 2025, the strategy sold ETH calls. ETH rose 47.9% and 47.8% while BTC rose 12.2% and 7.6%. The combined losses were $6,873 selling both options and $6,956 trading calls. The other 22 months earned $2,556 and $2,810 respectively. Both losses belong in the results.

**A correct ETH/BTC view can still lose on a short put.** In February 2025, ETH fell 35.1% and BTC fell 24.0%. The down signal was correct. The BTC put seller owed $2,489 at expiry, leaving the short pair down $1,318 after premiums and costs. Both calls expired worthless and the call pair retained $64. Across the 13 correct forecasts, selling both lost six times. The call pair won all 13, a sample result with no guarantee of repeating.

**The two portfolios differ by one straddle.** Both sell a call on the asset expected to underperform. On the other asset, replacing a short put with a long call adds the exposure of buying a call and a put at the same strike before fees. This change helped by $1,026 across down signals but cost $855 across up signals, a net improvement of just $170 after rounding the underlying trades. Neither structure isolates ETH/BTC. The common short call can lose without limit in USD if that asset rallies alone.

### Strikes, protection and costs

| Variation on the same 24 rolls | Sell both, net | Long/short calls, net |
|---|---:|---:|
| ATM before slippage and fees | −$3,997 | −$3,825 |
| ATM with 3 bp per leg and fees | −$4,316 | −$4,146 |
| ATM with 10 bp per leg and fees | −$4,652 | −$4,482 |
| Move both strikes about 5% OTM, 3 bp | −$4,943 | −$5,605 |
| Move both strikes about 10% OTM, 3 bp | −$4,644 | −$6,992 |
| Keep ATM and add 10% wings, 3 bp | −$285 | +$2,236 |
| Keep ATM and add 10% wings, 10 bp | −$957 | +$1,564 |

Moving the short call farther out leaves the loss uncapped. The **four-leg versions** add an equal-quantity opposite position on the same asset and expiry, one strike target about 10% beyond the forward for each ATM leg. Round to the closest observed strike strictly farther out than both the ATM strike and forward.

For the call pair this buys a call spread on the expected winner and sells a call spread on the expected loser. On an up signal, buy ETH ATM and sell ETH +10%, then sell BTC ATM and buy BTC +10%. Reverse the assets on a down signal. This capped trade had a **1.46 Calmar**, **3.75% maximum settlement drawdown** and **$341 worst monthly loss** in the recent sample. It won only 10 of 24 months and ended 392 days below its peak. It also lost $4,809 in the earlier bid/ask test and $1,902 using the longer volatility proxy. [Four-leg trades](results/monthly_spreads.csv)

### Does the direction rule help?

As a diagnostic, compare the requested call pair with reversing the signal or using a constant direction. Every row below uses 3 bp per leg plus fees. The rows use different data sources and roll conventions, so keep them separate.

| Sample | Sell both as requested | Calls as requested | Calls with signal reversed | Always buy ETH call and sell BTC call |
|---|---:|---:|---:|---:|
| 37 first-of-month quotes, Jun 2019 – Jun 2022 | −$16,405 | −$19,323 | +$15,360 | +$7,602 |
| 28 last-trade rolls, Jul 2022 – Nov 2024 | +$420 | +$991 | −$1,768 | −$7,072 |
| 24 reconstructed rolls, Nov 2024 – Nov 2026 | −$4,316 | −$4,146 | +$3,504 | +$3,843 |
| 68 theoretical DVOL rolls, Mar 2021 – Nov 2026 | −$4,691 | −$16,042 | +$14,169 | +$6,235 |

The direction that worked changed across periods. Reversing the signal lost in the middle sample. Simply buying ETH calls and selling BTC calls every month beat the reversed rule in the recent sample. These checks were selected after looking at the results. They provide no independent evidence for adopting a new rule.

## Pricing quality and execution limits

- **Recent monthly marks.** [The strike file](data/monthly.csv) contains 1,354 asset-date-strike observations from 10,533 usable Deribit trade records. Use the hour from 08:00 up to 09:00 UTC, exclude blocks and delayed blocks, and keep only the next monthly expiry. Infer the forward for each trade from its price and trade IV within 6% of the index. Invert its exchange mark to IV at that forward. Use the latest index and median near-money forward/index ratio, then reprice both sides with the median mark IV at the strike and the exact remaining term. The selected ATM strikes were within 2.02% of forward. The latest underlying observation could be 260 seconds old, and the last usable trade at a selected strike could be 49 minutes old. Both requested option types actually traded at the selected strikes in 18 of 24 short pairs and 21 of 24 call pairs. On those subsets the means were still −$194 and −$186. These are estimated fills.
- **Earlier bid/ask quotes.** [Tardis public Deribit data](https://docs.tardis.dev/historical-data-details/deribit) supplied the first usable paired sample from June 2019 through June 2022. Use the signal as of 00:00 UTC on the first day of each month and the latest quotes received by 00:00:30. Buy at the ask and sell at the bid, then apply slippage and fees. Hold to that month's last Friday, 23 to 30 calendar days later. The shorter holding period and different signal date matter. Displayed size covered both legs in 31 of 37 short pairs and 28 of 37 call pairs. Restricting to these months still lost $10,880 and $11,119. Quoted size can disappear and there is no guarantee of simultaneous fills. [Monthly results](results/monthly_quotes.csv)
- **Earlier last trades.** At 09:00 UTC on the last Friday, use the last positive-volume one-minute close from 08:00–08:59 for each required option. Use the 08:00 delivery index to approximate entry spot. Search the three nearest $100 ETH or $1,000 BTC grid strikes within 8.5% of spot, preferring the closest with trades on both sides. BTC on 30 September 2022 and ETH on 30 August 2024 required different put and call strikes. Excluding these rolls leaves −$871 selling both and +$1,092 for calls. The median upper bound on trade age was 19 minutes. The whole hour's volume covered both legs in just 21 and 22 months respectively. Removing each strategy's best month changes its 28-month total to −$1,102 and −$1,015. [Observed prices](data/monthly_candles.csv) · [Trade results](results/monthly_candles.csv)
- **Longer DVOL check.** Use the last hourly Deribit DVOL close at 08:00 UTC and the delivery index at the roll. Price hypothetical exact strikes with one 30-day IV per asset and no skew or forward basis. This overlaps the other samples and serves only as a model sensitivity. [Inputs](data/monthly_dvol.csv) · [Trade results](results/monthly_proxy.csv)

### Accounting and risk

For each asset, the absolute quantity is $10,000 divided by the entry index. Fractional quantities allow the same USD notional in both assets. Equal notionals do not guarantee equal deltas or volatility exposure. Convert inverse premiums into USD immediately at the entry index, then convert exercise cash flows at the official Deribit delivery index. A buyer pays the premium and receives positive intrinsic value. A seller receives the premium and owes that intrinsic value.

The model moves each entry premium against the trade by 0.0003 units of underlying per contract ($3 per $10,000 leg), plus a trading fee of the smaller of 3 bp of index notional and 12.5% of premium. The delivery fee is the smaller of 1.5 bp of delivery notional and 12.5% of intrinsic. This applies the same standard fee assumptions across years. Actual fee tiers and historical terms can differ. The quoted sample also crosses the spread.

Drawdown is measured against the running high of initial equity plus cumulative net P&L at expiries. Calmar divides annualized account growth by the absolute maximum drawdown. Time underwater runs from the last high to recovery or the final settlement for open episodes. The account value is a comparison assumption. The simulation omits intramonth marks, margin calls, liquidation, contract rounding, collateral P&L, interest and currency conversion costs. **Actual losses and recovery times can be materially worse.** Even a spread can require substantial margin when accounts or assets are margined separately.

## Reproduce

Python 3.11+ runs the simulations and tests from the repository root. The chart also uses pandas and matplotlib.

```bash
python monthly.py
python monthly_chart.py
python -m unittest -q
```

The [paired ledger](results/monthly_comparison.csv) has one line per recent monthly roll. In the [summary](results/monthly_summary.csv), `mapping=signal`, `sample=monthly`, `otm_pct=0` and `slip_bp=3` select the main two strategies. The `_spreads` samples add wings. The `reverse`, `up` and `down` mappings are direction controls.

Optional rebuilds use [Deribit public data](https://docs.deribit.com/) and [Tardis historical samples](https://docs.tardis.dev/). Historical retention, download limits and provider availability may affect fresh downloads. The Tardis quote snapshots stay local. The repository includes their derived strategy results and [monthly deliveries](data/monthly_delivery.csv).

```bash
python monthly_data.py
python monthly_dvol.py
python monthly_candles.py --cache /path/to/deribit-cache
python monthly.py
python monthly_bbo.py --cache /path/to/tardis-cache --out monthly_bbo.csv
python monthly_quotes.py --source monthly_bbo.csv
```
