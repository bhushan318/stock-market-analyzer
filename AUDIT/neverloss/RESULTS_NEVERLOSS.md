# ₹5 lakh, 5 daily scalps, never sell at a loss (2026-12-01, trial 57, DECISIONS.md 0g as amended)

`python -m auditor neverloss` (uses the 0f data: Yahoo 5-minute bars, today's Nifty 50, 2 Sep - 30 Nov 2026, 59 days).
Each morning, free slots buy the Nifty 50 stocks with the biggest gap down at the 09:15 open (₹1 lakh each, compounding).
Sell the same day at +0.2% (intraday charges), otherwise hold as delivery and sell only at +0.4% (delivery charges).
Never sell at a loss. One run started on every day; before tax.

## Verdict: FAIL -> dropped. Trial count now 57.

| | Strategy | Buy and hold the 50 stocks (₹5 lakh split equally) |
|---|---|---|
| Start 2 Sep (all 59 days) | **−₹19,980** (−4.0%) | +₹27,552 (+5.5%) |
| **Worst start (18 Sep)** | **−₹25,561 (−5.1%)** | +₹36,869 |
| Best start (25 Nov, 4 days) | +₹353 | +₹6,550 |
| Starts ending above buy-and-hold | **0 of 58** | |
| Starts ending in profit | 1 of 58 | 58 of 58 |

**"No money to trade" (all 5 slots stuck at the open), by start day:**
- Starts in early-mid September: **26-69% of days**, up to **25 trading days in a row** (start 8, 9 or 15 Sep).
- Starts from 29 Sep on: 0% - the market rose through October and November and freed the slots.

**Where the money went (start 2 Sep):** 47 same-day wins and 12 held wins made about +₹7,000. Four positions were still
stuck at the end, down up to 15.4% and held up to 47-50 trading days; selling them would cost about −₹27,000.

## Plain reading

- **The rule caps every win at +0.2-0.4% and leaves every loss open.** A few stuck stocks outweigh dozens of wins.
- **Buying the biggest gap-downs picks the stocks with bad news**, which often keep falling - exactly the ones that get stuck.
- **This was a rising market** (the 50 stocks gained 5-13% depending on the start) and the strategy still lost from every
  start. In a falling month most slots would be stuck for much longer.
- Data note: before 12 Oct Yahoo's 5-minute bars stop at 15:15, so those days' closes are from about 15:20, not 15:30.
  Only end-of-day marking uses closes; it does not change any conclusion.
