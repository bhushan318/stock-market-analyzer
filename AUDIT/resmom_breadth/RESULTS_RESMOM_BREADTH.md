# Residual momentum (trial 41) and breadth gate (trial 42) vs final (2026-12-01, pre-registered in DECISIONS.md 0e)

`python -m auditor resbreadth`. Each is one fixed change to `final` (10 positions, rank > 40 exit, no stop, vetoes,
monthly). Same engine, costs, tax, ₹1 lakh, point-in-time liquid top 500. `final` reproduces the audit exactly.

## Verdict: both FAIL -> dropped. Trial count now 42.

| CAGR after tax (worst fall) | P1 2006-12 | P2 2013-19 | P3 2020-26 | Full 2006-26 |
|---|---|---|---|---|
| final (paper bot's rule) | 16.0% (−42%) | 20.9% (−35%) | 23.1% (−35%) | 20.6% (−42%) |
| **41 residual momentum** | 11.3% (−40%) | **24.1% (−26%)** | 16.8% (−36%) | 17.8% (−40%) |
| **42 breadth gate** | 12.2% (−46%) | 17.5% (−34%) | **28.4% (−29%)** | 18.8% (−46%) |
| Noise band (needed margin over final) | 0.49 | 0.90 | 1.07 | |

- **(A) beats final by more than the noise in every period:** 41 no (−4.7 / +3.2 / −6.3 pts); 42 no (−3.7 / −3.4 / +5.3 pts).
- **(B) edge gate vs the Momentum 50 fund ≥ 80%:** 41: Bayesian P(excess > 0) 53%; 42: 57%. Deflated Sharpe 0% as
  pre-registered (see method note), 14% / 21% with the alternative trial spread. Fails either way.

## Plain reading

- **Each idea wins in exactly one period and loses in the other two.** Residual momentum had a great 2013-19 (higher
  return and a much smaller fall, −26% vs −35%); the breadth gate had a great 2020-26 (+28.4%, no losing calendar year).
  Over 20 years both are behind `final`. One good period out of three is what noise looks like.
- **Both are still momentum strategies:** they beat 87-100% of random portfolios under the same rules, as `final` does.
  They don't beat `final`, and none of them is proven against the Momentum 50 fund.
- Residual momentum bought quite different stocks: only 33-53% of its stocks were also bought by `final`.
- The breadth gate kept new buys off about 31-36% of the time, about the same as the 200-day switch (26-37%). It
  avoided different stretches, not more of them.

## Method note (for the owner; not a change to any result)

The deflated Sharpe uses the spread of results across all trials. The jump trials (38-40) lost 22-41 points a year
and inflate that spread, so any later test is held to a much higher bar (both trials here: 0%). Excluding 38-40 gives
14% (41) and 21% (42). The verdict is the same either way; whether future gates should use only trials from the same
strategy family is an open question in DECISIONS.md.
