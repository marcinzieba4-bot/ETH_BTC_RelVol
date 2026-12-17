# Calculations and limitations

## Reconstructing the entry

The bundled [strike observations](data/weekly.csv) cover 208 asset-weeks. The research uses the same expiry for both assets and a 167-hour horizon from Friday 09:00 to the following Friday 08:00 UTC.

1. [history.py](history.py) queries Deribit's [trade history endpoint](https://docs.deribit.com/api-reference/market-data/public-get_last_trades_by_currency_and_time) on `history.deribit.com`. It requests up to the last 1,000 option trades per asset across expiries in the hour before 09:00 UTC. A busy hour can therefore contribute a shorter interval. It keeps the following Friday's inverse contracts and excludes flagged block trades, delayed trades and missing IVs. The next Friday's [delivery price](https://docs.deribit.com/api-reference/market-data/public-get_delivery_prices) supplies the realized outcome.
2. [surface.py](surface.py) solves for the trade forward from each trade's price and trade IV, then inverts its exchange mark to recover mark IV. Coin premium equals Black's forward option value divided by the forward. The year fraction uses ACT/365. Observations outside the inversion brackets are discarded. The sample reduces 38,139 prints to 38,109 usable ones at 4,670 asset-date-strikes.
3. Use the latest retained weekly trade's index as the spot proxy and multiply by the median forward/index ratio at strikes within 10% of spot. At each observed strike take median mark IV across usable calls and puts. Reprice both sides at the common estimated forward and 167 hours. A missing call side can therefore be inferred from a put at the same strike and vice versa.
4. [research.py](research.py) selects the center nearest the forward, breaking ties toward the lower strike. Select put and call wings nearest the target widths measured from the center, strictly outside both the center and forward. Index exposure per asset equals quantity times entry index. For the historical baseline each quantity is $10,000 divided by that index.

The historical strike set is limited to printed strikes. It can miss a nearer listed strike. The full-wing ETH widths ranged from 5.26% to 12.50% and BTC widths from 3.80% to 6.67%. The last index observation could be 596 seconds old and a selected strike's last print up to 3,492 seconds old. All eight exact option sides traded during the observed interval in 79 of 104 weeks. That subset averaged −$59.59 after costs. **These marks are estimates.** The historical data contain no simultaneous eight-leg order book, displayed size or verified combo fills.

## Cash flows

For a center strike K, lower put L, upper call U, and delivery S, define the capped move as

```text
g(S) = abs(min(U, max(L, S)) − K)
```

With full wings, positive underlying quantities qE and qB, and signed net premium plus entry fees D, the result is

```text
net P&L = qE × gE(SE) − qB × gB(SB) − D − delivery fees
worst P&L before delivery fees = −qB × max(KB − LB, UB − KB) − D
```

Only one BTC wing can pay. Without BTC wings the short call loss has no finite cap. With a fraction h of ETH wings sold, replace gE with (1 − h) × abs(SE − KE) + h × gE. At expiry the USD intrinsic value of an inverse option equals its coin payout multiplied by the delivery price. The model fixes the USD cost of coin premiums at entry. Holding those cash flows in coin creates extra currency exposure.

- **Fills** use mark plus 0.0003 coin for buys or mark less 0.0003 coin for sales. Three basis points are charged on each leg's index notional. In sensitivity tests a sale with a nonpositive estimated bid removes that week from the comparison. No baseline sale hit this floor.
- **Standard fees** per unit use the smaller of 0.03% of the index and 12.5% of the option premium. At Friday delivery the fee is the smaller of 0.015% of delivery price and 12.5% of intrinsic. The model applies this schedule throughout. It makes no historical VIP adjustments.
- **Combo sensitivity** assumes eligible mixed buy/sell combos, separately by asset. Only the larger of summed buy fees and sell fees is charged for each. The baseline uses undiscounted leg execution. See [Deribit fees](https://support.deribit.com/hc/en-us/articles/25944746248989-Fees) and [inverse contract specifications](https://support.deribit.com/hc/en-us/articles/31424939096093-Inverse-Options).
- **Execution risk** persists between assets. Prefer limit combos if available. If individual legs are used, buy BTC wings before selling the BTC center and own the ETH center before selling ETH wings. Avoid any uncovered short. Reprice after partial fills. The model omits failed fills, exchange outages, collateral financing, conversions, taxes, liquidations and hedging. Deribit uses a 07:30–08:00 UTC index average for delivery.
- **Risk** in the [ticket](ticket.py) uses a user-supplied USD stress budget. Search downward in 0.1 BTC increments, round ETH to whole units and reject a dollar mismatch over 5% of BTC notional. Require all displayed sizes, then add a reserve for two in-the-money legs per asset at 150% of the entry index to the worst expiry loss. Reject if this exceeds the budget or the smaller ETH wing payout. This reserve is a scenario assumption. USD delivery fees can rise further with the index.
- **Vega sensitivity** equates absolute net USD vegas per point of parallel IV movement across each asset's four legs. It keeps ETH at $10,000, scales BTC by ETH package vega divided by BTC package vega at equal notionals, and does not cap that ratio. A near-zero BTC package vega can create large sizing. This comparison does not hold risk constant.

## Reading the results

[weekly.csv](results/weekly.csv) reports premium with slippage included, fees separately, signed intrinsic, and net USD P&L. `actual_sides` counts printed call/put sides for legs present in that variant. The lower and upper columns give the candidate strikes even in benchmark rows without wings. The fully winged rows add risk and forecast fields. `vega_ratio` is a diagnostic BTC/ETH size ratio, unused by the equal-dollar baseline.

The price signal applies each of the prior 26 paired delivery/entry index ratios to today’s spot prices. It averages the resulting portfolio payouts after delivery fees. The forecast minus opening debit is the estimated edge. Require at least 25 basis points of ETH notional. The current expiry outcome enters the history only after evaluating its signal. A skipped week still supplies observations for future forecasts. Comparisons with the trailing median ATM IV ratio also exclude the current week.

The historical signal is a price-only screen. Rounded contracts, live size, time and stress checks are additional conditions in the ticket. A screen pass is not a fill. Summary statistics for filtered rows are per selected trade. Maximum drawdown is peak-to-trough cumulative USD P&L including a zero starting point, measured at weekly settlements. `worst_5pct_mean` averages the lowest ceiling of 5% of observations. `se_iid` is a descriptive standard error under independence, which can understate uncertainty in clustered samples. No annualized returns or margin returns are inferred.

## Reproduction

The bundled observations support offline reproduction with `python research.py`. To request a new historical sample, use the first entry date and last settled expiry date. The exchange may change archive availability or revise records. The following commands overwrite the cached strike file and generated results.

```bash
python history.py --start 2024-12-13 --last-expiry 2026-12-11
python surface.py
python research.py
python -m pip install -r requirements-charts.txt
python charts.py
```

[market.py](market.py) selects from the full live chain through public book summaries, checks eight tickers and refuses stale or crossed quotes. It limits timestamp dispersion to 10 seconds and quote age to 15 seconds. The [example snapshot](data/example.json) is a dated observation. The paired backtest, sensitivities and the example all use [strategy.py](strategy.py) for premium signs, delivery and fees.

## Reversing the positions

The [reverse study](REVERSE.md) keeps strikes and dollar exposures fixed for the exact reversal. Buy the BTC center, sell the ETH center, buy the ETH wings and sell the BTC wings. Reversing a position changes its signed quantity before determining the trading side. Buys still pay the ask and sales receive the bid. Delivery fees are positive for either side. For the unhedged and fully winged pairs the two directions have equal and opposite gross P&L each week.

In [reverse_weekly.csv](results/reverse_weekly.csv), negative premium means opening credit before fees. `gross_pnl` is intrinsic less signed mark premium. `costs` is slippage plus entry and delivery fees. `eth_cap` uses the wider ETH side and `smaller_btc_cap` the narrower BTC side. `worst_before_delivery` is signed. Weekly rows with `zero_sale=True` remain in the ledger for audit and are excluded from reverse summaries. The swapped-width variant is the only baseline comparison with such rows. The quoted ticket uses the same expiry, widths, stress reserve and sizing rules in both directions, with the appropriate side of each book.
