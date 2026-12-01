# Buy after a one-day jump of 5%+ (2026-12-01, trials 38-40, pre-registered in DECISIONS.md 0d)

`python -m auditor jump`. Liquid top 500 on the signal day (≥ ₹5 cr median daily value, price ≥ ₹50). Buy the
biggest jumpers at the next open, at most 5 positions, sell after H sessions. ₹1 lakh, all charges, 0.15% slippage,
tax. Random control = same rule with random stocks from the same universe (200 runs per period).

## Verdict: FAIL (all three criteria, every period) -> dropped. Trial count now 40.

| H = 20 sessions (judged) | P1 2006-12 | P2 2013-19 | P3 2020-26 |
|---|---|---|---|
| Jump rule, CAGR after tax (worst fall) | −10.2% (−80%) | −15.6% (−79%) | +4.4% (−54%) |
| Random stocks, same rule: median / 90th pct | −5.5% / +2.6% | −1.5% / +5.3% | +8.4% / +16.9% |
| Jump rule's percentile among the randoms | 23rd | 0.5th | 26th |
| Nifty 500 buy-and-hold (fund − 0.2%) | +8.3% | +12.0% | +14.4% |
| Momentum 50 fund (TRI − 0.5%) | +12.9% | +18.1% | +18.9% |

- (A) beats the random median: **no** in all three. (B) beats Nifty 500: **no** in all three.
- (C) edge gate vs the Momentum 50 fund, 40 trials: **≈ 0%** (excess −32 pts/yr, Bayesian P > 0 = 7%).

## Per trade (what actually happens)

| Hold | Trades/yr | Win rate | Avg win / loss | Avg price move per trade (after slippage) | Charges per trade | CAGR after tax P1 / P2 / P3 |
|---|---|---|---|---|---|---|
| 5 sessions (info) | ~230 | 38-41% | +7% / −7% | −0.3 to −0.6% | 0.7-1.2% | −39% / −56% / −46% |
| **20 sessions** | ~61 | 43-48% | +12% / −10% | +0.2% / −0.8% / +1.6% | 0.3-0.4% | −10% / −16% / +4% |
| 60 sessions (info) | ~20 | 45-51% | +23% / −19% | +1.9% / +0.1% / +5.1% | 0.3% | +0.4% / −9.9% / +5.8% |

## Plain reading

- **The jump itself carries no follow-through.** Over 5 days the stocks that just jumped drift *down* on average
  (part of the jump is given back), and they lose to random stocks in every period.
- **Short holds are destroyed by costs.** 230 trades a year × ~1% charges and slippage is far more than any move.
- **Longer holds only look like "momentum lite".** At 60 days the stocks behave about like the market, still below
  random picks and far below Nifty 500 and the Momentum 50 fund.
- **Full 2006-26 runs (in the CSV) are even worse than each period** because the account shrinks until whole shares and
  the flat ₹15.93 DP charge eat each tiny slot. The period figures above are the fair comparison.
- Caveat: point-in-time universe from NSE files, so delisted stocks are included; the 5- and 60-day results are
  information only and cannot be adopted.
