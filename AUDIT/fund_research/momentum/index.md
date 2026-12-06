# Nifty500 Momentum 50 index: facts and sources

Collected 2026-11-29/30. Primary sources only (NSE Indices / niftyindices.com).

| Fact | Value | Source | As of |
|---|---|---|---|
| Launch date | June 04, 2024 | Index factsheet, https://www.niftyindices.com/Factsheet/FactsheetNifty500Momentum50.pdf | factsheet dated October 30, 2026 |
| Base date | April 01, 2005 | Same factsheet; index page https://www.niftyindices.com/indices/equity/strategy-indices/nifty500-momentum-50 ("base date of April 01, 2005, with a base value of 1000"); methodology document (table row 25) | Oct/Nov 2026 |
| Base value | 1000 | Same three sources | |
| Number of constituents | 50 (fixed) | Factsheet; methodology document table | |
| Weighting | "Tilt Weighted": free-float market cap x Normalized Momentum Score | Factsheet; methodology section 23 | |
| Stock cap | Lower of 5% or 5x the stock's free-float-market-cap-only weight; capping done semi-annually at rebalancing | Methodology document, section 23 "Weights and Capping" | Nov 2026 edition |
| Rebalancing / reconstitution | Semi-annual, June and December. Cut-off dates May 31 and November 30 (six months of average data ending on the cut-off); four weeks' prior notice to the market | Factsheet ("Index Rebalancing: Semi-Annually"; methodology box); methodology section 23 ("Index rebalancing and reconstitution will be done on a semi-annual basis in June and December using data ending last trading day of May and November respectively"); methodology rebalancing table row 25 "Semi Annual, June, December" | Nov 2026 edition |
| Calculation frequency | Real-time | Factsheet; methodology table | |
| Variant tracked by the funds | Nifty500 Momentum 50 Total Returns Index (TRI) | Factsheet "Index Variant" | |

Methodology document: https://www.niftyindices.com/Methodology/Method_NIFTY_Equity_Indices.pdf. Its title page says "November 2026" and its page footers say "Methodology Document, November 2026 20260821". Section 23, "Nifty500 Momentum 50", is on pages 210-213.

## Selection rules (methodology section 23)

- **Universe:** stocks in the Nifty 500 at the time of review.
- **Listing history:** at least 1 year. This rule is in the methodology document. The factsheet's methodology box leaves it out.
- **Circuit rule:** a non-member stock that is not in F&O is excluded if it hit the upper or lower price band on 20% or more of trading days in the past 6 months.
- **Pledge rule:** stocks with more than 20% of promoter shares pledged are excluded.
- **Liquidity rules:** the bottom 10 percentile by 6-month average daily turnover is excluded, and so is the bottom 10 percentile by turnover ratio.
- **Momentum ratios:**
  - MR12 = 12-month price return divided by the annualised standard deviation of daily log returns over 1 year. Prices are taken at the end of month M-1 and month M-13.
  - MR6 = 6-month price return divided by the same standard deviation. Prices are taken at the end of month M-1 and month M-7.
- **Scores:**
  - Each ratio is turned into a z-score across the eligible universe.
  - Weighted average z = 50% of the 12-month z-score plus 50% of the 6-month z-score.
  - Normalized Momentum Score = 1 + z if z >= 0, and (1 - z)^-1 if z < 0.
- **Selection:** the top 50 by score.
- **Buffer:**
  - Existing members ranked within the top 75 stay.
  - The top 25 non-members are compulsorily included.
  - Members ranked beyond 75 are compulsorily excluded.
  - A stock that leaves the Nifty 500 leaves this index at the next review.

## Index figures from the factsheet (dated October 30, 2026; for reference only)

- **Returns:** Total Return 1 year -3.00%, 5 years 10.71% CAGR, since inception 21.12% CAGR. Price Return 1 year -3.48%.
- **Risk:** standard deviation 19.61% (1 year) and 20.81% (5 years). Beta to Nifty 50 is 1.12 (1 year) and 1.16 (5 years).
- **Valuation:** P/E 26.83, P/B 5.66, dividend yield 0.56.
- **Top sectors:** Capital Goods 29.23%, Financial Services 24.17%, Healthcare 15.62%.

The since-inception figure counts from the 2005 base date. The index was launched in 2024, so most of that history is back-calculated. The factsheet does not say this explicitly; it follows from the base date coming before the launch date.

## Other indices that are not this index

- **BSE 500 Momentum 50:** Aditya Birla Sun Life BSE 500 Momentum 50 Index Fund (AMFI codes 153735/153736) tracks this BSE index. It is not Nifty500 Momentum 50, so it is excluded from funds.csv.
- **Other NSE momentum ETFs:** NSE's ETF list (https://nsearchives.nseindia.com/content/equities/eq_etfseclist.csv) has only two ETFs whose "Underlying Key" is "Nifty 500 Momentum 50": MOMENTUM50 (Motilal Oswal) and GROWWMOM50 (Groww). The others track different indices: Nifty500 Multicap Momentum Quality 50, Nifty200 Momentum 30, Nifty Midcap150 Momentum 50 and Nifty Total Market Momentum Quality 50.
- **Index funds:** AMFI NAVAll.txt of 27-Nov-2026 has no Nifty 500 Momentum 50 index fund beyond the six listed in funds.csv.
