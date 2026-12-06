# Round 3 details: full tables behind RESULTS_FOR_REVIEW_R3.md (sections 1–5, 8–10 written before Q9/Q10)

Run 2026-11-29 · data to 2026-11-26 · ₹1 lakh fresh start in each period · after charges and tax (rounds 1–2 rules) ·
**P1** 2006-04→2012-12, **P2** 2013→2019, **P3** 2020→2026-11. Configuration under test (chosen *after* seeing the data in
round 2): 10 positions, shortlist 25, sell when momentum rank > 40, **no price stop**, vetoes, switch 2%, monthly.
"Fund" = Momentum 50 TRI − 0.5%, taxed once at redemption: **12.9% / 18.1% / 18.9% / 16.5%** (P1/P2/P3/full).

## 1. Verdict (provisional, before Q9/Q10)

The configuration is **not fragile to costs, slippage, a day's delay or the start month**. Every one of those checks stays above
random portfolios, and every one except the worst start month in P3 stays above the fund. Against 1,000 random portfolios with the same
rank-only exit it sits at the **99th–100th percentile** in every period.

It **is sensitive to the choices that produced it**:
- The hold-rank neighbours (30 and 50) fall below the fund in P2. Positions 12 and the worst start month tie it in P3 (−0.03 points).
- **Re-running the round-2 selection on P1+P2 only picks the same rule, but by 0.006 points a year** over the ATR stop. The ATR stop
  makes 16.2% in P3, below the fund. So the P3 result of "whatever the rules pick" is anywhere from 16.2% to 23.1% depending on a coin flip.

Without a stop, single positions can lose most of their value: 10 of 478 positions fell more than 40% from their buy price,
and 2 fell more than 60%. The pre-registered −30% safety net lost in all three periods, so it is not adopted.

**Keep it a paper-trading hypothesis.** Its edge over the fund (2–5 points a year in the backtest) is about the same size as the
effect of the arbitrary choices around it.

## 2. Robustness (CAGR after tax % / max drawdown %; ⚑ = below the fund in that period)

| Check | P1 | P2 | P3 | Full |
|---|---|---|---|---|
| **Final configuration** | 16.0 / −42 | 20.9 / −35 | 23.1 / −35 | 20.6 / −42 |
| Costs × 2 | 15.5 / −43 | 19.9 / −35 | 22.3 / −35 | 20.0 / −43 |
| Slippage × 2 (0.30% per side) | 15.6 / −42 | 20.1 / −35 | 22.4 / −35 | 19.9 / −42 |
| Execution 1 day later | 15.5 / −43 | 20.0 / −35 | 24.2 / −36 | 19.8 / −43 |
| 12 start months: worst … best CAGR | 16.0 … 21.3 | 20.9 … 28.3 | ⚑18.88 … 25.2 | 20.6 … 22.4 |
| 12 start months: worst max DD | −43 | −35 | −35 | −43 |
| Positions 8 / 12 | 17.1 / 16.2 | 18.2 / 23.3 | 22.6 / ⚑18.88 | 19.5 / 20.6 |
| Shortlist 20 / 30 | same as final | same | same | same |
| Hold rank 30 | 18.8 / −41 | ⚑17.4 / −31 | 25.0 / −44 | 20.7 / −44 |
| Hold rank 50 | 16.3 / −41 | ⚑17.2 / −31 | 26.4 / −30 | 19.7 / −41 |
| Random median, same exit (1,000 runs) · final's percentile | 8.4 · 99.4% | 7.0 · 100% | 9.4 · 98.6% | 8.8 · 100% |

Notes:
- **Shortlist 20/30 are identical to 25.** With 10 positions the buys never needed a stock ranked below 20. A shortlist of 11–12 does change results, so the parameter does reach the code.
- **The random medians reproduce round 2's Q5 (ii) exactly**, as they should: same seeds.
- **Few random portfolios beat the fund:** 6% / 0% / 5% in P1 / P2 / P3.
- **Max drawdowns:** positions 8 / 12 are −40/−31/−39 and −36/−31/−37.

## 3. No-stop risk (positions of each period's own run; loss = worst close vs the buy price while held)

| | P1 | P2 | P3 | Full |
|---|---|---|---|---|
| Positions | 139 | 156 | 195 | 478 |
| Worst loss: median / 90th pct / 99th pct | −9 / −31 / −51% | −10 / −29 / −51% | −12 / −29 / −53% | −10 / −28 / −51% |
| Fell > 25% / > 40% / > 60% before exit | 26 / 6 / 0 | 22 / 3 / 1 | 31 / 4 / 1 | 71 / 10 / 2 |
| Fell > 40%: final return vs with a −15% stop | −30 vs −21% | −64 vs −34% | −53 vs −20% | −45 vs −24% |
| Touched −15% · later did better than the stop would have | 50 · 24 | 55 · 28 | 78 · 41 | 177 · 92 |
| Worst calendar month · worst 21 sessions | −15% (2008-03) · −31% | −19% (2018-09) · −24% | −17% (2020-03) · −29% | −19% · −31% |
| **Safety net: rank exit + −30% stop** (CAGR / DD) | 13.6 / −41 | 20.3 / −35 | 20.7 / −33 | 19.6 / −41 |

**Worst positions:**
- GITANJALI 2013: −90%, 25 lower circuits in a row, Jul–Aug 2013.
- PCJEWELLER 2023: −80%. The rank exit came at the January month-end, but the 5% lower circuits blocked the sale until 23 Feb.
- NLCINDIA 2008: −56%.
- BAJAJHIND 2006: −53%.
- SHILPI 2017: −51%.
- BCG 2022: −51%, sold on a veto.

Both crashes are verified in the price data, not bad prints. Over all positions that touched −15%, having no stop gained about ₹4 lakh in total in the full-period run. The few deep falls cost less than the recoveries that a stop would have cut off. **The safety net loses in all three periods, so it is not chosen** (rule: chosen only if it never loses).

## 4. Selection-bias estimate (round-2 rules re-run on P1+P2 only, then P3)

- **Same choice:**
  - Position count: 10 has the best P1/P2 minimum, 13.9%.
  - Exits: both "rank only" and "rank + 2.5×ATR" beat the base exit in P1 and P2.
  - Rank-only wins on the P1/P2 minimum, **15.952% vs 15.946%**.
- **P3 of the pick: 23.1%**, 2nd of the 8 candidates. Its lead over the median candidate is 3.9 points in P1+P2 and 6.4 points in P3, so this data shows no shrinkage.
- **But the near-tie means the procedure could just as well have picked the ATR stop: P3 16.2%, below the fund's 18.9%.**
- Honest reading: these rules cannot tell the two exits apart in-sample, and out-of-sample they differ by 7 points a year.

## 5. Size of the small-stock effect (positions outside the top 200 by 6-month median turnover on their signal day)

| | P1 | P2 | P3 | Full |
|---|---|---|---|---|
| Positions outside top 200 · their share of profit | 38 · 21% | 73 · 82% | 128 · 101% | 233 · 90% |
| Median daily high–low range before buying: outside / inside top 200 | 4.5 / 4.3% | 4.4 / 3.3% | 4.3 / 3.8% | 4.4 / 3.9% |
| Inferred circuit days held: outside / inside (positions affected) | 17 (4) / 5 (1) | 16 (7) / 43 (3) | 85 (19) / 27 (7) | 122 (31) / 74 (10) |
| **Slippage × 3 on outside stocks only** (CAGR / DD) | 15.7 / −42 | 20.1 / −35 | 22.1 / −35 | 19.9 / −42 |

The 0.15% slippage per side is about 3.4% of a typical day's high–low range for these stocks. That range measures volatility, not spread, so it is only an upper-bound sense check. Tripling slippage on them costs 0.3–1.0 points a year and stays above the fund in every period. At ₹10k orders, market impact is negligible; at ₹10 lakh+ it would not be.

## 6. Q9 fundamentals: not testable (see round 2 report, Q9)

No filter reached 80% coverage in every year of any period. Trailing-12-month profit coverage is 0% in 2006–07 and 61–77% in 2018–20, and equity is missing before 2022.

## 7. Q10 ML ranking (yearly walk-forward 2012→, shortlist stocks, target = next-3-month return rank)

| Model | Mean rank IC | Shuffled-target IC | t vs shuffled | Verdict | t vs momentum score (IC 0.018) |
|---|---|---|---|---|---|
| a random forest | 0.049 | 0.010 | 2.0 | usable pattern | 1.3 |
| b LightGBM | 0.047 | −0.001 | 2.7 | usable pattern | 1.3 |
| c ridge | 0.039 | 0.005 | 1.8 | no usable pattern | 0.9 |
| d average of a–c | 0.051 | 0.009 | 2.3 | usable pattern | 1.4 |
| e past-best (choice from past years only) | 0.030 | | | | 0.5 |

**Portfolios** (top 10 by model inside the final configuration, after tax; "P1" here = 2012 only):

| | 2012 | P2 | P3 | 2012→ |
|---|---|---|---|---|
| Final configuration (momentum order) | 30.3 | 20.9 | 23.1 | 23.7 |
| a random forest | 13.1 | 15.4⚑ | 23.2 | 19.0 |
| b LightGBM | 9.7 | 21.3 | 25.5 | 22.2 |
| c ridge | 11.7 | 16.9⚑ | 20.3 | 18.3 |
| d average | 9.0 | 17.5⚑ | 17.8⚑ | 18.1 |
| **e past-best (the valid ML result)** | 11.7 | 16.6⚑ | 21.5 | 18.6 |
| NOT A VALID RESULT, chosen with hindsight: LightGBM | | | | 22.2 |

Notes:
- **Feature importance is stable:** rank correlation between consecutive years is 0.88–0.93. RF leads with volatility, LightGBM with earnings yield, ridge with ROE (from 2022) or D/E.
- **Fundamentals add almost nothing.** Without them (development run, `q10_dev_without_fundamentals/`), the ICs were 0.052 / 0.045 / 0.034 / 0.050 and past-best scored 21.2% from 2012.
- **Missingness check:** whether earnings yield is present has a rank IC of −0.043 (t −2.6), so stocks *without* filings did better. Point-in-time filing dates are used, so it is not a look-ahead. But NSE deleted some old pages (section 6), which may tie missingness to later delisting. Sector features had t 6.8 and were dropped; earnings yield is kept and flagged.

## 8. Paper bot (Pi): switched to the final configuration + 2 shadow books

**Books** (₹1 lakh each):
- `final`
- `shadow_5_stop15`: round-1 base A
- `shadow_10_stop15`

**Code:** every run replays the books with the backtest's own code: loader, signals, plan, engine. Decisions are stored the first time they are seen, and any later change is reported as a revision.

**Parity check on the PC:** the live code was run on its recent-window inputs, cut at the session after each month-end from May to Oct 2026, exactly as the Pi would. It made **the same sells, buys and top-40 ranking as the full-history backtest re-run in 18 of 18 decisions**. Only the August month-end bought anything; the switch was off at the others.

**First live decision:** 30 Nov close (switch currently ON). It needs the Pi to pull and run; see PROGRESS.md.

## 9. New bugs found

- **My own Q10 feature set leaked the future.**
  - Sector-strength features exist only for stocks with today's industry label, so a "missing" value marks a non-survivor.
  - "Has a label" alone has a rank IC of +0.11 (t 6.8) within the shortlist. Labelled stocks made 8.3% over the next 3 months against 4.0% for unlabelled ones.
  - It inflated the development run's model IC from about 0.05 to about 0.09.
  - Sector features are dropped, every feature's missingness is now tested for leaks, and the invalid run is kept apart.
  - The strategy itself uses labels only for the max-2-per-sector cap, which restrains survivors rather than favouring them.
- No engine bugs. The new options (per-position slippage, pending orders for the live bot, decision log) have tests. 78 tests pass.

## 10. Three strongest reasons to doubt the results

1. **The selection is a coin flip with a large out-of-sample consequence:** 0.006 points in-sample, 7 points in P3 (section 4).
   The hold-rank neighbours fall below the fund in P2. The edge is about as big as the arbitrariness.
2. **90% of profit comes from stocks outside the top 200.** That is the part of the universe furthest from what a fund can hold, where
   circuits are inferred, 5% price-band stocks are only excluded from 2026-11, and today's sector labels are used.
3. **No stop means occasional −80% to −90% positions** (lower-circuit runs that cannot be sold). At 10% weight each one costs 8–9% of the
   portfolio, and nothing in the backtest can say how often that happens live. **There is still no paper record.**

Files: `results/` (r3_1–r3_4 CSVs, r3_3_selection.json, paper_parity_simulated.csv, choices.json), `logs/`.
