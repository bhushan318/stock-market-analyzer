# Spare lump sum: invest now vs stagger vs wait for a 10% fall (DECISIONS 0n, trials 76-77)

Run 2026-12-12, `python -m auditor lumpsum`. Data: Nifty 500 and Nifty500 Momentum 50 TRI to 2026-11-27, fund costs
0.27% / 0.50% a year. ₹1 lakh into the owner's 50/50 mix at each month start from 2006-04; all values after tax
(capital gains on sale, liquid-fund interest at 4.2% after a 30% slab). Index data, so no survivorship issue.

## Verdict: both FAIL -> invest spare money straight away

| Rule | Beats "invest now", 10-year starts | Median ₹ difference per ₹1 lakh (10y: P1 / P2; 5y: P3) | Worst | Pass |
|---|---|---|---|---|
| B: stagger over 3 months | 38% (need 60%) | −₹2,968 / −₹4,933 / −₹7,512 | −₹68,624 | FAIL |
| C: wait for a 10% fall (max 12 months) | 57% (need 60%) | +₹476 / +₹9,167 / **−₹19,431** | **−₹2,56,328** | FAIL |

"Invest now" median after-tax value: ₹2.20 lakh after 5 years, ₹4.23 lakh after 10 years (per ₹1 lakh).

## Detail

| Horizon | Group | Starts | B beats A | B median diff | C beats A | C median diff | C worst |
|---|---|---|---|---|---|---|---|
| 5y | all | 188 | 34% | −₹2,396 | 55% | +₹803 | −₹1,13,108 |
| 5y | P1 2006-12 | 81 | 40% | −₹2,004 | 53% | +₹249 | −₹46,490 |
| 5y | P2 2013-19 | 84 | 32% | −₹2,101 | 64% | +₹3,584 | −₹94,959 |
| 5y | P3 2020+ | 23 | 17% | −₹7,512 | 30% | −₹19,431 | −₹1,13,108 |
| 10y | all | 128 | 38% | −₹4,134 | 57% | +₹2,435 | −₹2,56,328 |
| 10y | P1 | 81 | 40% | −₹2,968 | 54% | +₹476 | −₹1,26,466 |
| 10y | P2 | 47 | 34% | −₹4,933 | 62% | +₹9,167 | −₹2,56,328 |
| 5y | start 5-15% below 1-year high (descriptive) | 55 | 31% | −₹1,776 | 71% | +₹2,764 | −₹1,01,959 |
| 10y | start 5-15% below 1-year high (descriptive) | 35 | 37% | −₹3,111 | 74% | +₹6,397 | −₹63,546 |

Rule C waited a median 37 days; 37% of 10-year starts were already in a 10% fall (bought on day 2); 8.5% of all starts
hit the 12-month deadline.

## Plain reading

- **Staggering costs money** in about 2 of 3 cases: on average ~₹4,000 less per ₹1 lakh after 10 years. It only buys
  comfort.
- **Waiting for a 10% fall** wins slightly more often than not (57%), but the wins are small and the losses are huge: when
  the fall never comes and the market runs up (2020+), waiting cost a median ₹19,000 and up to ₹2.56 lakh per ₹1 lakh.
- Starting when the mix was already 5-15% down looked better for waiting (74%), but that group is small and was not a
  pre-registered decision rule.
- **On 2026-12-11 the mix was only 0.75% below its 1-year high** (Nifty 500 fund 0.7% below its 30 Nov 2026 all-time
  high; the Momentum 50 fund's −14% is from its Oct 2024 peak, only 1.7% below its 1-year high). So "the fall in the
  news" is a ~1-2% dip, not a 10% fall.
