# Edge probability: does the final configuration truly beat the Momentum 50 fund after tax?

**GATE NUMBER: 31%.** The lower of the deflated probability of a positive edge (step 3: 31%) and the skeptical Bayesian probability (step 4: 61%).

Run 2026-11-29 · data to 2026-11-26 · final configuration: 10 positions, shortlist 25, rank > 40 exit, no stop, vetoes, switch 2%, monthly.

**Method:**
- Month-end values of after-tax equity curves, with a fresh ₹1 lakh start in each period, as in the reports.
- **Strategy:** the engine's after-tax curve, with tax paid at each financial-year end. The tax still due when everything is sold at the end is spread as a constant monthly drag.
- **Fund:** Momentum 50 TRI − 0.5%/yr. Its tax at redemption (12.5% above ₹1.25 lakh) is spread the same way, a constant monthly drag that is equivalent to a yearly accrual.
- Both curves end exactly at the reported after-tax values: strategy 15.95 / 20.85 / 23.08 / 20.58%, fund 12.86 / 18.14 / 18.91 / 16.48%.
- Excess = monthly strategy return − fund return. Means are arithmetic, ×12.

| Step | Measure | P1 | P2 | P3 | Full 2006-04→ |
|---|---|---|---|---|---|
| 1 | Mean annual excess | +1.1 pts | +3.6 | +4.4 | **+3.6** |
| 1 | Tracking error (annual) | 24.4% | 19.0% | 19.2% | **21.5%** |
| 1 | Information ratio | 0.04 | 0.19 | 0.23 | **0.17** |
| 2 | Block bootstrap (mean block 6 months, 10,000 resamples): P(excess > 0) | 53% | 64% | 67% | **76%** |
| 2 | Bootstrap 5th / 50th / 95th percentile of annual excess | −12.5 / +0.6 / +15.8 | −9.9 / +3.1 / +18.9 | −9.6 / +4.0 / +20.1 | **−4.4 / +3.4 / +11.9** |
| 3 | Deflated Sharpe ratio, N = 36 trials: P(true IR > 0) | | | | **31%** (undeflated: 78%) |
| 4 | Prior N(0, 2 pts) updated with +3.6 ± 5.0 (bootstrap SE): posterior mean | | | | +0.5 ± 1.9 pts |
| 4 | Posterior P(excess > 0) / P(excess > 1 pt) | | | | **61% / 39%** |
| 5 | P(strategy ahead of the fund) after 1 / 3 / 5 / 10 years | | | | **51% / 52% / 52% / 53%** |

**Step 3 details:**
- Monthly IR 0.048 vs the expected best of 36 no-skill trials, 0.080.
- The trials' variance comes from their approximate IRs: full-period excess divided by the final's tracking error, because the trials' monthly series were not stored.
- The excess returns have skew +0.63 and kurtosis 5.1.
- Counting pre-audit research too would lower it further: 26% with N = 72, 21% with N = 144.

**Step 5:** the cumulative excess is approximately Normal(m·h, s²h² + TE²·h), using step 4's m and s. A 21.5% tracking error swamps a posterior edge of about 0.5 points, so even after 10 years it is close to a coin flip.

**Plain reading:** the backtest beats the fund by about 4 points a year, but monthly results swing around the fund by about 21% a year. That much noise, plus 36 configurations tried, leaves about a **1-in-3 chance that the edge is real once selection is accounted for**. Even if it is real, the chance of actually being ahead of the fund after 5 years is only about 52%.

## Trials counted (36; `trials.csv`)

- **R1 (3):** A, B, C.
- **R2 Q2 (4):** 8, 10, 15 and 20 positions.
- **R2 Q3 (2):** trim > 30% at 5 and at 10 positions.
- **R2 Q4 (2):** top 300, top 200.
- **R2 Q5 (3):** ii rank exit only (= final), iii ATR stop, iv 100-day exit.
- **R2 Q6 (1):** sector filter.
- **R2 Q7 (3):** no switch, buffer 0%, buffer 4%.
- **R2 Q8 (2):** 50/50 with the Momentum fund, 75/25 with Nifty 500.
- **R3.1 (4):** positions 8 and 12, hold rank 30 and 50.
- **R3.2 (1):** −30% safety net.
- **R3 Q10 (5):** random forest, LightGBM, ridge, average, past-best.
- **R3 Q12 (3):** dip, limit, split.
- **R3 Q15B (3):** trailing 20, 30 and 40%.

**Not counted:**
- Same configuration under stress (costs ×2, slippage ×2, delay, start months, small-stock slippage).
- Shortlist 20/30: identical results to the final.
- Random portfolios and funds.
- Q9: no filter could be run.
- Q11: SIP variants of a fund, not the strategy.
- Q15A: hit-rate rules; no portfolio was built.
- The pre-audit research (Results 7–20), shown as the N = 72 / 144 sensitivity above.
