# Opening-range breakout, long only, Nifty 50 (2026-12-01, trials 64-67, pre-registered in DECISIONS.md 0i)

`python -m auditor orb`. Yahoo 5-minute bars, today's Nifty 50, 59 days (2 Sep - 30 Nov 2026). ₹1 lakh per trade,
Zerodha intraday charges, before tax (intraday profit is taxed at the slab rate).

| Trial | Rule | Trades | Win rate | Avg win / loss | **Avg per trade** | Halves | MC year median (₹5 lakh, 5 trades/day) | Verdict |
|---|---|---|---|---|---|---|---|---|
| 64 | A: green first 5-min bar, all 50 | 1,409 | 31% | +₹1,388 / −₹597 | +₹14 | −125 / +137 | −₹6,000 | FAIL |
| 65 | B: 15-min range breakout, all 50 | 1,857 | 44% | +₹1,025 / −₹708 | +₹63 | −90 / +194 | −₹66,000 | FAIL |
| 66 | A, "in play" (top 10 relative volume) | 4 | - | - | −₹95 | - | - | FAIL (almost no trades) |
| **67** | **B, "in play"** | **290** | **55%** | **+₹1,306 / −₹790** | **+₹366** | **+39 / +558** | **+₹3.1 lakh** | **PASS** |

## Trial 67 passed its pre-registered rule; the checks say treat it as fragile

- **It mostly bets on the market rising that day.** Daily profit vs the market's 09:30→close move: correlation 0.83.
  Market up days: +₹614 per trade; down days: −₹358. These 59 days had 36 up days and 23 down days.
- **September (the weaker month) lost: −₹136 per trade.** October +₹322, November +₹661.
- **About half the edge is "busy stocks rose":** buying the same in-play stocks at 09:30 without a breakout made +₹154
  per trade. The breakout adds about +₹210, mainly by trading less on down days (74 trades vs 216 on up days).
- **Concentrated:** the best 5 of 49 days gave 58% of the profit (without them: +₹44,000 instead of +₹106,000).
- Robust to worse stop fills (0.10% stop slippage: +₹351). No look-ahead found: relative volume uses the first 15
  minutes and the previous 10 days only; entries start at 09:30.
- **It is 1 pass in 68 trials, from one 2-3 month rising stretch.** Yahoo keeps only 60 days of 5-minute bars, so no
  longer history exists to re-test it. As pre-registered: paper trading only, never real money from this test.
