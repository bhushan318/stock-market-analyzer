# Midday Nifty 50 scalps on 5-minute bars (2026-12-01, trials 43-54, pre-registered in DECISIONS.md 0f)

`python -m auditor midday fetch` then `run`. Yahoo 5-minute bars, today's Nifty 50, 59 trading days
(2 Sep - 30 Nov 2026), 2,942 usable stock-days (50 dropped for missing bars, 8 for no previous close, 0 bad prints).
Buy at 12:15 + 0.02% slippage; sell at the target, at the stop, or at 14:15. ₹1 lakh per trade, Zerodha intraday
charges (₹82 per round trip at ₹1 lakh, ₹400 at ₹10 lakh). Before intraday tax (slab rate).

## Verdict: all 12 FAIL -> dropped. Trial count now 54.

| Target / stop | Entry rule | Trades | Win rate | Avg win | Avg loss | **Avg per trade** |
|---|---|---|---|---|---|---|
| 0.1% / none | every stock | 2,942 | **77%** | +₹18 | −₹641 | **−₹137** |
| 0.1% / none | opened red | 1,444 | 77% | +₹18 | −₹693 | −₹148 |
| 0.1% / none | down 1%+ at 12:15 | 641 | 78% | +₹18 | −₹731 | −₹151 |
| 0.1% / 0.3% stop | every stock | 2,942 | 66% | +₹18 | −₹396 | −₹123 |
| 0.1% / 0.3% stop | opened red | 1,444 | 65% | +₹18 | −₹398 | −₹128 |
| 0.1% / 0.3% stop | down 1%+ at 12:15 | 641 | 65% | +₹18 | −₹399 | −₹128 |
| 0.2% / none | every stock | 2,942 | 61% | +₹117 | −₹574 | −₹151 |
| 0.2% / none | opened red | 1,444 | 62% | +₹117 | −₹614 | −₹158 |
| 0.2% / none | down 1%+ at 12:15 | 641 | 60% | +₹117 | −₹644 | −₹189 |
| 0.2% / 0.3% stop | every stock | 2,942 | 50% | +₹117 | −₹387 | −₹134 |
| 0.2% / 0.3% stop | opened red | 1,444 | 51% | +₹117 | −₹389 | −₹132 |
| 0.2% / 0.3% stop | down 1%+ at 12:15 | 641 | 47% | +₹117 | −₹390 | −₹154 |

Every trial lost in both halves of the period; bootstrap P(average > 0) = 0% for all 12 (needed 99.6%).
At ₹10 lakh per trade the loss is smaller per rupee (−0.08 to −0.15%) but still a loss in every trial.

## Plain reading

- **The high win rate appeared exactly as expected: 77% with a 0.1% target.** It means nothing on its own: a winning
  0.1% trade keeps only ₹18 of ₹100 after ₹82 of charges, and one losing trade (−₹641) wipes out 35 winners.
- **A stop-loss doesn't rescue it.** It turns a few big losses into many −₹400 losses; the average stays about −₹125.
- **Red opens and down days added nothing.** Stocks down 1%+ by noon did not bounce more by 2 pm; they did slightly
  worse (the midday drift in this period was −0.08% on average).
- **The midday window is quiet** (median 12:15→14:15 move 0.35%), so wins are tiny while charges are fixed.

Caveats: 59 days is a short sample from one market phase; Yahoo intraday bars; today's Nifty 50 list. The losses are
large and consistent across all 12 versions and both halves, so a longer sample is very unlikely to flip the sign.
