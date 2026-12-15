# Results for review, round 3: checks on the round-2 final configuration

Run 2026-11-29 · data to 2026-11-26 · ₹1 lakh fresh start per period · after charges and tax · **P1** 2006-04→2012-12,
**P2** 2013→2019, **P3** 2020→2026-11 · "better" = better in P1, P2 and P3.

**Configuration under test** (chosen after seeing the data in round 2): 10 positions, shortlist 25, sell at momentum rank > 40, no price stop, vetoes, switch 2%, monthly.
It makes **16.0 / 20.9 / 23.1 / 20.6%** (P1 / P2 / P3 / full), max drawdown −42%.
Fund = Momentum 50 TRI − 0.5%, after tax: **12.9 / 18.1 / 18.9 / 16.5%**. ⚑ = below the fund.
Full tables are in `RESULTS_R3_DETAILS.md`, plus the CSVs in `results/`.

## 1. Verdict

- **Robust to frictions.** Costs ×2, slippage ×2, a 1-day delay and slippage ×3 on small stocks all keep it above the fund.
  It sits at the 99th–100th percentile of 1,000 random portfolios that use the same exit.
- **Fragile to its own choices.** Hold rank 30 or 50 falls below the fund in P2. Positions 12 and the worst start month tie the fund in P3.
  Re-running the round-2 selection on P1+P2 picks the same rule, but by only 0.006 points over the ATR stop, which makes 16.2%⚑ in P3.
  The edge over the fund (2–5 points a year) is about as big as this arbitrariness.
- **No alternative tested this round beats it in all three periods:** stops, SIP switching, entry timing, trailing stops, fundamentals, ML.
  **Nothing changes. Keep it a paper-trading hypothesis**; the paper bot is live on the Pi from the 30 Nov close.

## 2. What each question found

| Q | Test | Result | Adopted? |
|---|---|---|---|
| 1 | Costs ×2 · slippage ×2 · 1-day delay | 15.5/19.9/22.3 · 15.6/20.1/22.4 · 15.5/20.0/24.2 | robust |
| 1 | Neighbours: positions 8/12, hold rank 30/50 | 12 ⚑ P3 (18.88); rank 30 ⚑ P2 (17.4); rank 50 ⚑ P2 (17.2); shortlist 20/30 identical | fragile |
| 2 | No-stop risk (478 positions) | Worst loss: median −10%, 99th pct −51%. 71 / 10 / 2 positions fell > 25 / 40 / 60% (GITANJALI −90%, PCJEWELLER −80%: real lower-circuit runs) | — |
| 2 | Safety net: rank exit + −30% stop | 13.6 / 20.3 / 20.7: worse in all 3 | no |
| 3 | Selection on P1+P2 only | Same pick; runner-up (ATR stop) 0.006 behind, 16.2%⚑ in P3 | warning |
| 4 | Stocks outside the top 200 | 90% of profit. Slippage ×3 on them: 15.7 / 20.1 / 22.1 | robust |
| 9 | Fundamental buy filters | **Not testable.** Coverage < 80% in some year of every period (equity missing before 2022) | no |
| 10 | ML ranking (walk-forward from 2012) | RF, LightGBM and the average find a weak real pattern (rank IC ≈ 0.05, t 2.0–2.7 vs shuffled), but none beats the momentum order. Valid past-best portfolio: 16.6⚑ / 21.5 vs 20.9 / 23.1 | no |
| 11 | SIP ₹1 lakh/month into Nifty 500: switch to liquid (b) / pause (c) | XIRR a 7.8/10.2/12.3; b 10.4/5.2/5.7; c 7.9/9.9/11.7. P1 drawdown a −64, b −33, c −57 | no |
| 12 | Entry timing in a 5-day window | Split (d): 16.8/21.5/23.5 beats (a), but the margin is noise (below) | no |
| 15A | +5% before −5% on the shortlist | p = 52–57%, best rule 53.7% (needed ≥ 75%). About +0.2%/trade after costs | no |
| 15B | Trailing stop 20/30/40%, no rank exit | 13.6/16.9/17.3 · 8.9/10.2/25.5 · 10.3/10.0/33.5 | no |

## 3. Notes on the new results

- **Q10, ML.** There is a weak but real pattern beyond the momentum score (t vs momentum 0.9–1.4, not significant).
  - In portfolios it loses: past-best makes 18.6% from 2012 vs 23.7% for the momentum order, and below the fund in P2.
  - The "NOT A VALID RESULT" hindsight pick (LightGBM, 22.2%) still loses.
  - Fundamentals barely change the IC (0.049 vs 0.052 without them).
  - Feature importance is stable year to year (rank correlation 0.88–0.93).
  - Caution: whether earnings yield is present at all predicts returns (t −2.6), possibly because NSE deleted old pages.
- **Q11, SIP.**
  - (b) halves the 2008 drawdown but costs 5–7 points of XIRR in P2/P3 (whipsaws and tax).
  - (c) stays within 1 point of plain SIP but cuts the P1 drawdown by only 7 points (needed: 15).
- **Q12, entry.** The split (d) passes the Q12 rule, but its gain over day-1 open is no larger than the 1-day-delay noise (P2 20.0 vs 20.0, P3 24.0 vs 24.2).
  Its average entry is 0.1% *worse*, and 12% of its limit fills were marginal touches. Not adopted; it could run as a 4th paper book if you want.
- **Position profile** (478 positions, full period):
  - Median return 0%, mean +12.5%. Win rate 50%; average win +40%, average loss −15%.
  - Average hold 4 months.
  - **The top 5% of positions make 125% of the profit**, so the rest net out to a loss.
  - The implied required return per trade is 9.5%; the actual cost-weighted average is 9.2%.
- **Q15.**
  - The shortlist is a coin flip at the ±5% scale.
  - Trailing stops win on tax (78–100% of gains long-term), but holding losers and stale winners costs more.
  - Trail 40%'s 33.5% in P3 is mostly CUPID plus two open positions; the same rule makes about 10% in P1/P2.

## 4. Bugs found this round

- **Q10 sector features leaked survivorship.** A missing label marked a non-survivor (IC 0.11, t 6.8). Dropped; every feature's missingness is now tested.
- **June-quarter start dates in NSE's integrated filings (my code).** It used 31 Mar instead of 1 Apr, so 1,304 filings parsed empty. Fixed and tested; re-downloaded.
- **Round-2 report:** the "Nifty 500 fell 57% in 2008" note was mix d's drawdown; the fund's TRI fell 64%. Corrected.
- **Pi:** the external USB disk dropped out on 28 Nov, which made the data disk read-only. It was repaired with fsck, and no data was lost. Watch the disk.
- No engine bugs. New options are tested; **92 tests pass**.

## 5. Three strongest reasons to doubt the results

1. **The selection is a coin flip with a large consequence:** 0.006 points in-sample decides between 23.1% and 16.2% in P3.
2. **Profit is concentrated and small-cap.** The top 5% of positions supply more than all the profit; 90% comes from outside the top 200.
   That is where circuits are inferred, 5% price-band stocks are only excluded from 2026-11, and sector labels are today's.
3. **No stop means occasional −80 to −90% positions** that cannot be sold in lower circuits. **There is still no paper record**; it starts 30 Nov.
