# Inverse-volatility sizing vs final (2026-11-30, trial 37, pre-registered in DECISIONS.md 0c)

`python -m auditor invvol`. Same stocks, same buy/sell days (467 trades each); only the money per buy differs.

| Period | Final (equal) CAGR after tax / worst fall | Inverse-vol | Change | Noise band |
|---|---|---|---|---|
| P1 2006-12 | 16.0% / -42.2% | 15.6% / -41.7% | -0.3 pts / fall 0.5 pts smaller | 0.49 |
| P2 2013-19 | 20.9% / -34.6% | 20.3% / -32.7% | -0.5 pts / 1.9 pts smaller | 0.90 |
| P3 2020-26 | 23.1% / -35.0% | 23.0% / -33.4% | -0.0 pts / 1.6 pts smaller | 1.07 |

- (A) beat by more than the noise in every period: **no** (slightly lower in all three).
- (B) no worse than the noise AND worst fall at least 4 points smaller in every period: returns pass, falls **no** (0.5-1.9 pts).
- **Verdict: FAIL -> dropped.** The reviewer's "4-6% less drawdown" did not appear: the big falls (2008, 2020) hit
  every holding together, so re-weighting inside a 10-stock momentum book barely changes them.
- Without the top 5 positions: 11.4 / 13.2 / 9.4% vs 11.7 / 12.0 / 8.1% (slightly less concentrated in P2/P3; not a pass criterion).
