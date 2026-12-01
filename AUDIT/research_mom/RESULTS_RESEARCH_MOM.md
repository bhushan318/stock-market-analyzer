# The NSE research's plain momentum spec vs `final` (2026-12-01, trials 69-70, DECISIONS.md 0j)

`python -m auditor researchmom`. ₹10 lakh each, same engine, costs and tax, point-in-time liquid top 500.
Plain spec = rank by 12-1 month return, hold the top 30 equal weight, full monthly rebalance, no filters/switch/vetoes.

| CAGR after tax (worst fall) | P1 2006-12 | P2 2013-19 | P3 2020-26 | Full 2006-26 | Trades (full) |
|---|---|---|---|---|---|
| **final** (10 stocks, vol-adjusted 12-1 + 6-1, trend + near-high filters, 200-day switch, hold to rank 40) | **16.4% (−42%)** | **20.3% (−35%)** | 24.0% (−35%) | **20.6% (−42%)** | 467 |
| 69 plain 12-1, top 30 | 0.6% (−79%) | 13.1% (−35%) | **29.5% (−42%)** | 14.3% (−79%) | 2,173 |
| 70 plain, positive 12-1 only | −2.7% (−79%) | 13.1% (−35%) | 29.5% (−42%) | 13.2% (−79%) | 2,151 |
| Nifty200 Momentum 30 TRI − 0.5% | 10.1% (−68%) | 17.5% (−23%) | 14.2% (−34%) | 14.5% (−68%) | |
| Nifty500 Momentum 50 TRI − 0.5% | 11.8% (−70%) | 17.4% (−23%) | 18.2% (−37%) | 16.5% (−70%) | |
| Nifty 500 TRI − 0.2% | 7.6% (−64%) | 11.0% (−20%) | 13.5% (−38%) | 11.1% (−64%) | |

- **Neither plain version beats `final`** (−15.8 / −7.2 / +5.5 points; −19.1 / −7.2 / +5.5): not candidates.
- **The 200-day market switch is what separates them in a crash:** without it the plain spec fell 79% in 2008
  (worst year −74%). `final` sat in cash 31% of the time in P1.
- **The plain spec did better in 2020-26 (+5.5 points)** - a strong, crash-free stretch where staying fully invested
  in 30 names paid. It also trades about 4.6 times as often (all 30 names re-ranked monthly vs `final`'s rank-40 buffer).
- The absolute-strength gate made no difference after 2012 (the top 30 always had positive 12-1 returns) and hurt in P1.
- Note: index figures at ₹10 lakh differ slightly from ₹1 lakh tables because the ₹1.25 lakh LTCG exemption matters less.
