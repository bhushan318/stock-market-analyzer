# Pick 10 "growing" Nifty 50 stocks at 12:15 (2026-12-01, trials 58-63, pre-registered in DECISIONS.md 0h)

`python -m auditor select10`. Same 59 days of Yahoo 5-minute bars as 0f (2 Sep - 30 Nov 2026), today's Nifty 50.
Target +0.2%. Before tax. Positive news could not be tested (no announcement history for these 60 days yet).

## Verdict: all 6 FAIL -> dropped. Trial count now 63.

**X: every selected stock, ₹1 lakh, sell at +0.2% or at 2:15 pm** (Monte Carlo = 10,000 years, 5 trades a day)

| Rule (10 stocks a day) | Win rate | Avg per trade | MC year: worst / **median** / best |
|---|---|---|---|
| S1 strong today (up most since yesterday's close) | 66% | −₹115 | −₹2.18 L / **−₹1.43 L** / −₹0.70 L |
| S2 rising trend (best 20-day return, above 20-day avg) | 60% | −₹151 | −₹2.74 L / **−₹1.91 L** / −₹1.17 L |
| S3 strong sector (best sectors this morning) | 66% | −₹108 | −₹2.19 L / **−₹1.35 L** / −₹0.63 L |
| *all 50 stocks (0f, for comparison)* | 61% | −₹151 | median −₹1.88 L |

Selection helped a little (−₹108 to −₹115 vs −₹151 per trade) but every trade still loses about ₹110 on average.

**Y: owner's ₹5 lakh, 5 slots, buy at 12:15, sell +0.2% same day or +0.4% later, never at a loss** (a run from every start day to 30 Nov)

| Rule | Profit over start days: worst / **median** / best | Buy-and-hold the 50, median | Starts beating buy-and-hold | All slots stuck |
|---|---|---|---|---|
| S1 strong today | −₹2,351 / **+₹6,777** / +₹14,304 | +₹38,159 | 0% | up to 14% of days |
| S2 rising trend | −₹11,376 / **−₹1,357** / +₹6,282 | +₹38,159 | 0% | up to 9% |
| S3 strong sector | −₹15,367 / **−₹2,315** / +₹4,971 | +₹38,159 | 0% | up to 33% (12 days in a row) |

## Plain reading

- **S1 in the ₹5 lakh portfolio is the first version with a positive median: about +₹6,800** (+1.4% over a median
  ~6 weeks; 83% of starts ended in profit). Buying strong stocks in a rising market means stuck positions recover fast.
- **But simply holding the same 50 stocks made about +₹38,000 over the same starts, 5-6 times more,** with no
  trading, no charges and no slots to manage. The capped +0.2-0.4% wins give away almost all of a rising market.
- In a falling month the same rule would get stuck like 0g did; these 60 days were a rising market.
- The trade-level version (X) loses with every rule: selection cannot overcome ₹82 of charges on a ₹200 target.
