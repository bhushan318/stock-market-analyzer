# US slice in the monthly SIP: results (2026-11-30)

`python -m auditor usmix` (code `auditor/us_mix.py`, data `auditor/us_data.py` -> data/us_prices.csv).
Rules and pass mark fixed beforehand in PREREGISTRATION.md. ₹1 lakh a month, 2006-04 -> 2026-11, everything sold
at the end, after Indian tax, 0.5% currency spread each way, US dividend tax drag. US held directly (LRS app).

## Verdict: both primary mixes PASS

| Mix | Beats 100% Nifty 500 in 10-yr SIPs | Median gain | Worst fall 2006-26 | Pass |
|---|---|---|---|---|
| 80/20 Nifty 500 / S&P 500 | 98% of 128 | +0.9 pts/yr | -59% (vs -64%) | return test |
| 70/30 Nifty 500 / S&P 500 | 98% of 128 | +1.3 pts/yr | -56% (vs -64%) | return and risk tests |

## After-tax SIP return (XIRR)

| Mix | 2006-12 | 2013-19 | 2020-26 | Full | Worst fall |
|---|---|---|---|---|---|
| 100% Nifty 500 | 7.8% | 10.1% | 12.1% | 11.7% | -64% |
| 80/20 N500 / S&P 500 | 8.7% | 11.1% | 13.2% | 12.8% | -59% |
| 70/30 N500 / S&P 500 | 8.9% | 11.5% | 13.6% | 13.2% | -56% |
| 70/30 N500 / Nasdaq 100 * | 10.3% | 13.0% | 14.3% | 14.8% | -56% |
| 50/50 N500 / Momentum 50 * | 9.9% | 12.2% | 13.4% | 14.5% | -67% |
| 40/40/20 N500 / Mom 50 / S&P * | 10.3% | 12.8% | 14.3% | 14.9% | -62% |

\* descriptive only (chosen as comparisons, cannot pass by themselves). In rupees, full period (₹2.48 crore put in):
100% Nifty 500 ₹9.7 crore after tax; 70/30 with S&P 500 ₹11.7 crore; 40/40/20 ₹14.5 crore.
5-year SIPs: the S&P mixes beat 100% Nifty 500 in only ~71% of windows (worst -1.3 to -2.0 pts/yr).
US momentum (MTUM, 2013 on): 13.3% vs 13.6% for the plain S&P 500 mix. No gain over the plain index.

## Where the advantage comes from (read this before acting)

- **The rupee did a lot of the work.** S&P 500 in dollars: 10.8%/yr, below Nifty 500's 11.9%. The rupee fell
  3.6%/yr (44 -> 93 per dollar), lifting S&P 500 in rupees to 14.8%/yr. If the rupee stops weakening, the return
  edge mostly disappears. The rupee has weakened in most decades (India's inflation runs higher than the US's),
  but that isn't guaranteed.
- **The diversification part is sturdier.** Monthly correlation with Nifty 500 is only 0.32. In 2008-09, Nifty 500
  fell 63% but S&P 500 in rupees only 37% (the rupee fell as markets crashed, cushioning it). In 2020: -36% vs -27%.
  That is why the worst fall improves by 5-8 points.
- **US large caps had an exceptional 2010s-2020s.** Nasdaq 100's 19%/yr in rupees is not a forecast.
- **The windows overlap:** 128 ten-year windows from 20 years amount to about two independent decades.

## Not modelled
Long-term capital gains use the 24-month rule throughout and slab 30% for shorter holdings; US estate tax (assets
above $60k, up to 40%) is not modelled, so keeping the US slice small matters. TCS ignored (refundable).
Yahoo USD/INR gap 2008-08-01 -> 08-25 filled by straight-line interpolation; one bad print (Jan 2012) removed.
