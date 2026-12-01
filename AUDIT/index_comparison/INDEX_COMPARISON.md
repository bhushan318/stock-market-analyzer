# Index comparison: Nifty 500 vs 29 size, factor and sector indices

Run 2026-11-29 · niftyindices.com total-return indices (TRI) · 2006-04 → 2026-11-27 · P1 2006-04→2012, P2 2013→2019, P3 2020→2026-11.
**All numbers are gross:** an index fund's expense ratio  and capital-gains tax come off every row.
- **SIP XIRR:** ₹1 lakh on the first trading day of every month, valued on 27 Nov 2026.
- **Gate:** the same edge-probability test as the trading audit. Monthly excess over Nifty 500 TRI → the lower of (a) the deflated Sharpe ratio over all **29 indices compared** and (b) a skeptical Bayesian update (prior N(0, 2 points), block-bootstrap SE). 80% would mean "reliably better".

## Result

- **No index reaches the 80% gate against Nifty 500.** The highest are Nifty 500 Momentum 50 (62%), Nifty Private Bank (55%), Nifty Financial Services (49%) and Midcap 150 (48%). The median is 10%.
- **The indices that did best did so by taking a bigger, narrower bet.** Momentum 50 made +5.5 points a year gross, but fell 70% at worst (Nifty 500: 64%) and moves 11% a year away from Nifty 500.
  - Sector indices swing 10–25% a year away from Nifty 500. Their leadership changes across periods:
    - Banks led P1 and lagged in P3.
    - Metal, PSU Bank and PSE lagged in P2, then led P3.
  - Their worst 10-year CAGRs go as low as −12% (PSU Bank) and −9% (Metal).
- **The "lower risk" factor indices did what they say:**
  - Low Volatility 30: worst fall −49%; its worst 5-year CAGR stayed positive.
  - Quality 30: worst fall −56%.
  - Both beat Nifty 500 in about 70–75% of 5-year windows, but with gates of only 10% and 18%: a modest, uncertain edge.
- **Nifty 50 and Nifty 100** are practically the same as Nifty 500 (correlation 0.98–0.99, gates ≈ 1%). Choosing between them changes very little.

**Baseline**

| Index | CAGR P1 / P2 / P3 | CAGR full | SIP XIRR | Max fall | Worst rolling 5y / 10y CAGR | 5y windows ahead of Nifty 500 | Corr. | Gate |
|---|---|---|---|---|---|---|---|---|
| Nifty 500 | 8.5 / 12.2 / 14.8 | **11.9** | 12.8 | -63.7 | -1.2 / 6.2 | — | 1.00 | — |

**Size**

| Index | CAGR P1 / P2 / P3 | CAGR full | SIP XIRR | Max fall | Worst rolling 5y / 10y CAGR | 5y windows ahead of Nifty 500 | Corr. | Gate |
|---|---|---|---|---|---|---|---|---|
| Nifty 50 | 9.5 / 12.2 / 12.7 | **11.5** | 11.9 | -59.5 | 0.2 / 6.4 | 43% | 0.98 | 1% |
| Nifty Next 50 | 11.1 / 13.9 / 15.6 | **13.6** | 14.5 | -72.1 | 0.9 / 8.3 | 74% | 0.95 | 27% |
| Nifty 100 | 9.9 / 12.5 / 13.0 | **11.9** | 12.3 | -61.1 | 0.5 / 6.7 | 49% | 0.99 | 1% |
| Nifty Midcap 150 | 7.9 / 14.3 / 21.1 | **14.4** | 16.7 | -72.9 | -1.8 / 8.0 | 89% | 0.96 | 48% |
| Nifty Smallcap 250 | 7.5 / 9.9 / 21.5 | **13.0** | 14.5 | -75.6 | -6.0 / 3.2 | 55% | 0.92 | 16% |

**Factor (strategy) indices**

| Index | CAGR P1 / P2 / P3 | CAGR full | SIP XIRR | Max fall | Worst rolling 5y / 10y CAGR | 5y windows ahead of Nifty 500 | Corr. | Gate |
|---|---|---|---|---|---|---|---|---|
| Nifty 500 Momentum 50 | 13.4 / 19.4 / 20.4 | **17.8** | 18.5 | -70.2 | -3.4 / 11.7 | 97% | 0.88 | 63% |
| Nifty 200 Momentum 30 | 11.6 / 19.5 / 16.1 | **15.8** | 16.7 | -67.7 | -1.1 / 11.8 | 96% | 0.89 | 38% |
| Nifty 100 Low Volatility 30 | 13.6 / 13.5 / 14.6 | **13.9** | 14.4 | -48.7 | 4.7 / 10.6 | 75% | 0.93 | 10% |
| Nifty 200 Quality 30 | 16.6 / 14.6 / 12.8 | **14.6** | 14.5 | -55.6 | 3.7 / 11.3 | 72% | 0.92 | 18% |
| Nifty 500 Value 50 | 13.2 / 7.3 / 25.7 | **15.3** | 16.2 | -66.1 | -6.7 / 0.7 | 56% | 0.89 | 37% |
| Nifty Alpha 50 | 7.3 / 16.3 / 23.3 | **15.7** | 18.4 | -78.9 | -6.6 / 8.3 | 85% | 0.90 | 47% |
| Nifty 50 Equal Weight | 10.5 / 8.6 / 17.1 | **12.1** | 12.8 | -58.2 | -2.5 / 3.6 | 47% | 0.98 | 5% |

**Sector indices**

| Index | CAGR P1 / P2 / P3 | CAGR full | SIP XIRR | Max fall | Worst rolling 5y / 10y CAGR | 5y windows ahead of Nifty 500 | Corr. | Gate |
|---|---|---|---|---|---|---|---|---|
| Nifty Bank | 17.1 / 15.1 / 11.0 | **14.4** | 13.9 | -68.3 | 1.2 / 6.5 | 62% | 0.89 | 33% |
| Nifty Private Bank | 23.5 / 17.7 / 9.0 | **16.6** | 14.9 | -74.4 | 1.2 / 9.3 | 60% | 0.89 | 55% |
| Nifty PSU Bank | 14.5 / -4.6 / 22.1 | **10.1** | 11.2 | -77.5 | -20.0 / -11.9 | 32% | 0.75 | 10% |
| Nifty Financial Services | 18.1 / 17.0 / 11.0 | **15.4** | 14.7 | -69.6 | 4.7 / 8.8 | 74% | 0.92 | 49% |
| Nifty IT | 5.6 / 16.8 / 13.4 | **12.0** | 13.4 | -65.2 | -2.6 / 7.4 | 65% | 0.54 | 5% |
| Nifty FMCG | 16.8 / 11.7 / 9.1 | **12.5** | 12.8 | -34.3 | 3.7 / 9.0 | 55% | 0.63 | 3% |
| Nifty Pharma | 13.0 / 4.7 / 21.3 | **12.8** | 13.8 | -52.0 | -10.4 / 5.8 | 47% | 0.58 | 5% |
| Nifty Auto | 14.0 / 8.9 / 20.8 | **14.5** | 16.2 | -61.1 | -10.3 / 5.3 | 66% | 0.84 | 21% |
| Nifty Metal | 9.6 / 1.8 / 25.0 | **11.8** | 13.1 | -78.1 | -16.8 / -8.6 | 43% | 0.82 | 11% |
| Nifty Energy | 7.2 / 12.5 / 15.0 | **11.6** | 12.4 | -60.1 | -5.6 / 3.9 | 53% | 0.85 | 4% |
| Nifty Oil & Gas | 9.8 / 14.3 / 13.8 | **12.7** | 12.7 | -61.3 | -3.5 / 6.0 | 56% | 0.88 | 9% |
| Nifty Infrastructure | 0.7 / 4.7 / 18.2 | **7.7** | 10.0 | -68.0 | -14.8 / -3.9 | 22% | 0.93 | 0% |
| Nifty Consumer Durables | 13.6 / 19.2 / 14.1 | **15.7** | 17.4 | -80.0 | 2.9 / 13.6 | 87% | 0.85 | 34% |
| Nifty Commodities | 8.3 / 6.7 / 17.3 | **10.7** | 11.5 | -67.2 | -5.5 / -0.7 | 35% | 0.93 | 2% |
| Nifty MNC | 9.1 / 14.6 / 13.9 | **12.6** | 13.9 | -52.4 | 3.8 / 10.3 | 68% | 0.88 | 3% |
| Nifty PSE | 2.6 / 4.9 / 20.2 | **9.1** | 11.4 | -60.5 | -7.5 / -2.9 | 21% | 0.85 | 1% |
| Nifty Services Sector | 9.7 / 15.0 / 11.0 | **12.0** | 12.2 | -59.0 | 0.3 / 7.7 | 61% | 0.96 | 4% |

## Caveats

1. **Hindsight in index design.** Most factor indices (momentum, quality, low volatility, value, alpha) were launched well after 2006. Their earlier values are back-calculated by the index provider using rules chosen later, so part of their history is a backtest. Sector lists are today's sectors.
2. **Picking the best past index is a selection.** That is why the gate deflates over all 29. A top past return with a gate below 80% says "could easily be luck or one era's theme".
3. **Costs and taxes are not modelled.** Fund costs for the Nifty 500 funds are sourced in FUND_SELECTION.md; costs of sector and factor index funds were not researched here. The edge shrinks by that difference.
4. **Excluded (short or no TRI history):** Realty, Media, India Consumption, CPSE, Healthcare.

This is a comparison, not advice: the choice is yours. Files: `index_comparison.csv`. Reproduce with `python -m auditor indices`.
