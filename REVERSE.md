# Long BTC straddle / short ETH straddle

**The reversal improved the mean but still lost money after costs.** The bare reverse position made $11.32 per week at reconstructed marks. Slippage cost $12.00, trading fees $12.00 and delivery fees $2.96 per week. The result was **−$15.65 per week** after rounding, or −$1,627 over 104 weeks. Only the pre-cost P&L changes sign when all positions reverse.

## Weekly comparison

The two directions use the same 104 Friday expiries, 13 December 2024 entry through 11 December 2026 settlement. Buy the ATM BTC call and put. Sell the ATM ETH call and put. Each side has $10,000 of entry index exposure, reset weekly. Hold to expiry without delta hedging. Use the same reconstructed marks and settlements as [the original trade](README.md), applying 3 bp per leg against the new trade direction and then charging standard fees.

| Long BTC / short ETH | Gross per week | Costs per week | Net per week | Win rate | Worst week |
|---|---:|---:|---:|---:|---:|
| Bare straddles | +$11.32 | $26.96 | −$15.65 | 58.7% | −$2,079 |
| Buy ETH wings at ±10% | +$15.42 | $39.20 | −$23.78 | 46.2% | −$725 |
| Also sell half-size BTC wings at ±5% | +$15.73 | $45.37 | −$29.63 | 51.0% | −$673 |
| Also sell full-size BTC wings at ±5% | +$16.05 | $51.53 | −$35.48 | 50.0% | −$624 |

Values are rounded independently. Gross P&L includes the premium at marks and expiry intrinsic. Costs comprise adverse execution, trading fees and delivery fees. These are historical estimates. There is no record of simultaneous execution across the legs.

![Gross and net P&L for buying BTC and selling ETH](results/reverse.png)

### The short ETH tail

The bare trade won **61 weeks** averaging +$244 and lost **43 weeks** averaging −$385. In the week ending 9 May 2025, ETH rose 28.4% from its entry index while BTC rose 7.4%. The $2,079 loss that week exceeded the total loss for the entire sample. A short ETH call has unlimited theoretical loss if ETH rallies while BTC stays near its strike.

The first 52 weeks averaged −$81.38 on the bare pair and the last 52 averaged +$50.08. The fully winged version averaged −$69.18 and −$1.79 respectively. These subperiods illustrate the uncertainty of forecasting returns from this window.

### What the wings change

Buy a lower ETH put and higher ETH call in the same quantity as the ETH straddle. This caps ETH intrinsic loss at the larger dollar strike distance times ETH quantity. Selling the BTC wings brought in **$140.63** against **$141.65** spent on ETH protection per week on average, before fees. But those BTC wings would have paid $146.00. The sale reduced net P&L by another $11.70 per week after fees.

With full wings, expiry P&L equals capped BTC intrinsic minus capped ETH intrinsic plus net opening credit minus delivery fees. The reverse structure places the tighter cap on the asset we own. In zero of 104 weeks did the smaller BTC wing payout plus opening credit after entry fees cover the larger possible ETH intrinsic loss. The original paper ticket's requirement for a gain in both extreme joint-move scenarios therefore rejects this shape at equal notionals. The weekly comparison above tests every week independently of that requirement.

### Additional checks

- **Swap the widths too.** Buying ETH wings near ±5% and selling BTC wings near ±10% lost $60.97 per traded week. Three weeks had a nonpositive estimated sale bid, leaving 101 observations. This changes the contracts, unlike reversing the original eight legs.
- **Lower execution costs.** At marks, standard fees still produced −$3.65 for bare straddles and −$11.45 for the fully winged spread per week. Eligible combo discounts plus zero slippage produced +$0.36 per week with both wings. Keeping those discounts but charging 3 bp per leg produced −$23.64.
- **Keep the original forecast rule.** Apply the previous 26 paired returns to current strikes and require $25 of estimated net profit per $10,000 ETH notional. The price test alone passed 14 of 78 eligible weeks and lost $569.28 in total. The risk and liquidity checks are separate. Reversing the direction after observing the original losses uses the same sample and supplies no independent confirmation.

## Reproduce

Run `python research.py` to compute both directions, `python ticket.py --reverse` to review the saved example, and `python -m unittest -v` for the checks. The [example ticket](results/reverse_example.txt) uses the same eight quoted instruments as the original example. The reverse credit after fees was $52.19 versus a minimum credit of $71.12 under the forecast rule. The read-only ticket shows rejected scenarios for inspection and never submits orders.

[Weekly ledger](results/reverse_weekly.csv) · [Summary](results/reverse_summary.csv) · [Cost assumptions](results/reverse_costs.csv) · [Data and calculations](METHOD.md)
