# Post-results drift (PEAD), alone and combined with `final` (2026-12-01, trials 71-73, DECISIONS.md 0k)

`python -m auditor pead`. 20,158 quarterly results events (Jul 2007 - Nov 2026) for the point-in-time liquid top 500,
standalone net profit vs the same quarter a year earlier, scaled by market cap; entry at the open after the filing date.
"Qualifying" = top 10% surprise vs the previous year's events (1,968 events). After charges and tax.

## Verdict: all three FAIL -> dropped. Trial count now 73.

**Event study (information): return vs Nifty 500 after the filing, by surprise decile**

| Decile of surprise | Next 21 sessions | Next 63 sessions | 63 sessions, t (by quarter) |
|---|---|---|---|
| 1 (worst results) | −0.35% | −0.70% | −0.8 |
| 4 | −0.72% | −1.69% | −3.7 |
| 7 | −0.28% | +0.74% | +1.0 |
| 10 (best results) | −0.27% | **+1.58%** | **+0.6** |
| Best decile, 2008-2016 / 2017-2026 | −0.60% / −0.12% | +0.15% / +2.24% | −0.3 / +1.3 |

The best results drift up a little over 3 months (deciles 7-10 positive, 1-6 negative), stronger since 2017, but the
effect is small and not statistically reliable (t well below 2). Nothing in the first month.

**Portfolios (CAGR after tax, worst fall)**

| | P1 2006-12 | P2 2013-19 | P3 2020-26 | Full |
|---|---|---|---|---|
| final (₹1 lakh) | 16.0% (−42%) | 20.9% (−35%) | 23.1% (−35%) | 20.6% |
| **71 PEAD book alone** (10 slots, hold 63 sessions) | 5.5% (−58%) | 3.2% (−40%) | 17.2% (−37%) | 8.7% |
| Random stocks, same days (median of 200) | 0.6% | 4.9% | 12.0% | |
| Nifty 500 | 8.3% | 12.0% | 14.4% | |
| **72 final + PEAD priority** | 15.1% (−43%) | 16.7% (−32%) | 23.0% (−32%) | 17.4% |
| final (₹10 lakh) | 16.4% | 20.3% | 24.0% | 20.6% |
| **73 blend ₹5L final + ₹5L PEAD** | 12.0% (−43%) | 13.9% (−33%) | 20.9% (−34%) | 17.4% |

- 71: beats random in P1 and P3 (92nd / 90th percentile) but not P2, and below Nifty 500 in P1 and P2. Gate ≈ 0%.
- 72: lower than `final` in every period (−0.8 / −4.2 / −0.1 pts). Pushing recent good-results stocks to the front of
  the buy list displaced stronger momentum picks; slightly smaller falls in P2/P3.
- 73: the blend is simply the average of a strong and a weak book (−4.4 / −6.4 / −3.1 pts vs `final`).
- Edge gate (N = 73): 0% for all three as pre-registered; 0.1% / 9% / 9% with the jump trials left out of the spread.
