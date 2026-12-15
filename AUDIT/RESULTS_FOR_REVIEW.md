# Results for review — monthly momentum + evidence + veto strategy

Audit run 2026-11-28/29 · data 2005-01-03 → 2026-11-26 · in-sample 2006-04 → 2018-12 · out-of-sample (OOS)
2019-01 → 2026-11 (7.9 years, run once with frozen parameters) · ₹1 lakh start · all figures after charges.

## 1. Verdict

**The strategy does not pass.** Five of the eight criteria fail. The full funnel (B) beats the momentum-fund
benchmark out of sample by only about 1 point a year after tax, with a −49% drawdown, and it does
**worse than plain momentum (A) by 6.2 points a year out of sample**. So stage 2 (the evidence score) added
nothing out of sample, even though it looked useful in-sample (+4.9 points). The headline returns of both A
and B rest on a handful of trades. Remove the five most profitable trades (counting the open CUPID position)
and out-of-sample CAGR turns negative for both. One stock, CUPID, is 70–76% of A and B at the end, and 2026
alone (to 26 November) supplies about half of all profit. The integrity tests found no look-ahead, no
survivorship hole and no engine errors. The results are honest, but they are concentrated and fragile, not
evidence of a stable edge. Per the brief: **drop stage 2.** Momentum alone (A) is worth continued *paper*
tracking only with the doubts in section 8 kept in view.

## 2. Pass / fail

| # | Criterion | Result | Number |
|---|---|---|---|
| 1 | All integrity tests pass | **FAIL** | 6/7 pass; #7 paper/live parity cannot pass — this strategy has never been paper-traded |
| 2 | B OOS after-tax CAGR > momentum fund after tax | **PASS (barely)** | 18.5% vs 17.4% |
| 3 | B above the 90th percentile of 1,000 random portfolios, OOS after tax | **PASS** | 94.9th percentile (random median 5.6%, 90th pct 13.9%) |
| 4 | B beats A OOS by ≥ 2%/yr after tax | **FAIL** | B 18.5% vs A 24.7% (−6.2) → recommend dropping stage 2 |
| 5 | OOS max drawdown not worse than 40% | **FAIL** | B −49.4% (A −43.8%) |
| 6 | Holds across neighbours, costs ×2, +1 day delay (beats Nifty 500 TRI 13.8% after tax, OOS) | **FAIL** | costs ×2 17.8%, slippage ×2 18.1%, delay 18.3%, all other single-parameter neighbours 15.6–23.4%; **weekly rebalance 10.2%** (fails) |
| 7 | No calendar year > 40% of total profit | **FAIL** | B: 2026 = 49% (A 55%, C 54%) |
| 8 | C vs B on mark-to-market | reported, not chosen | full period B 18.1% vs C 8.0% after tax; OOS C 31.0% vs B 18.5% (see §3 note) |

## 3. Metrics (CAGR before / after tax; max DD; Sharpe, risk-free 6.5%)

| | In-sample 2006-04 → 2018-12 | | | Out-of-sample 2019-01 → 2026-11 | | |
|---|---|---|---|---|---|---|
| | CAGR pre / post tax | Max DD | Sharpe | CAGR pre / post tax | Max DD | Sharpe |
| A momentum + vetoes | 15.7% / 14.1% | −43% | 0.47 | 27.5% / 24.7% | −44% | 0.83 |
| B full funnel | 22.1% / 19.0% | −39% | 0.72 | 20.2% / 18.5% | −49% | 0.62 |
| C = B, never sell below cost | 5.6% / 3.4% | −61% | 0.07 | 28.0% / 31.0%* | −35% | 0.97 |
| Nifty 500 TRI | 10.6% / 10.2% | −64% | 0.29 | 14.1% / 13.8% | −38% | 0.51 |
| Nifty500 Momentum 50 TRI − 0.5% | 16.6% / 15.8% | −70% | 0.52 | 18.2% / 17.4% | −37% | 0.61 |

Trades/yr ≈ 12–15 (A, B), 2–5 (C). Win rate A 42%, B 42% (avg win +39–41%, avg loss −15–16%). Median hold ~62 days.
Time in cash ~24%. Charges full period: A ₹84k, B ₹1.28 lakh; taxes A ₹4.7 lakh, B ₹5.2 lakh.
\*C OOS after tax > before tax is not a bug. Paying the FY2020-21 tax forced the sale of one losing position
(IOLCP, Apr 2021) that rule C would otherwise have held. The freed slot went into later winners, so one forced
sale moved C's outcome by about 25%. C full period: on average **4.2 of 5 positions were at a loss at month-ends**;
longest time in a losing position **6,981 days** (TELEDATAIN, bought 2007, never recovered); worst open
mark-to-market **−97%**.

## 4. Stress windows (return / max DD within the window)

| | 2008 | 2011 | 2015-16 | 2018 midcap fall | Feb–Mar 2020 | Sep 2024–Apr 2025 |
|---|---|---|---|---|---|---|
| A | −36% / −43% | +5% / −15% | −11% / −25% | −7% / −21% | +2% / −15% | −15% / −25% |
| B | −27% / −39% | −7% / −16% | −9% / −21% | +40% / −20% | −8% / −20% | −9% / −25% |
| C | −48% / −54% | −29% / −30% | +6% / −10% | +16% / −16% | −2% / −11% | −3% / −8% |
| Nifty 500 TRI | −57% / −64% | −27% / −28% | −19% / −20% | −2% / −16% | −27% / −38% | −7% / −19% |
| Momentum 50 TRI | −65% / −70% | −21% / −22% | −15% / −23% | −11% / −21% | −22% / −37% | −21% / −32% |

The market switch (no new buys below the 200-day average −2%) is why A/B fall less than the indices in crashes.

## 5. Signal predictiveness (rank IC with next-3-month return, within the top-25 shortlist)

| Signal (data from) | IC in-sample (t) | IC OOS (t) | Ablation: B OOS after tax without it (base 18.5%) |
|---|---|---|---|
| momentum z (2006) | +0.027 (1.6) | +0.006 (0.3) | — |
| b delivery % (2006) | −0.015 (−1.0) | +0.027 (1.3) | 24.9% (better without) |
| c F&O long build-up (2006, F&O stocks) | +0.023 (1.2) | −0.014 (−0.5) | 18.1% |
| d promoter / bulk-block buy (2008 / 2005) | **−0.040 (−2.0)** | −0.016 (−0.8) | 25.3% (better without) |
| e sector strength (2006, today's labels) | **+0.102 (5.6)** | +0.045 (2.0) | 17.1% (worse without) |
| final score | +0.036 (2.3) | +0.024 (0.9) | — |
| a results growth | **not tested — no usable history** | | |

Only sector strength (e) predicts in both periods. Buy-deal/promoter buying (d) predicts *worse* returns.
1-month ICs and hit rates by year are in `results/signal_ic.csv`.

## 6. Bugs found and their impact (details: 02_bugs_found.md)

1. **False dividends**: NSE's record "₹974 dividend" on a ₹12 stock (AURUM), a parser misreading ₹0.125 as ₹125, and
   double counting of giant special dividends. These produced a fake +62%/yr (weekly variant, partial data). Fixed;
   80 implausible dividends are now rejected.
2. F&O parser crashed on 2-digit-year dates (existing code), so F&O data stopped in 2012. Fixed.
3. Price filter on split-adjusted prices in the existing `liquid_universe` (not used by this audit). Recorded, not fixed.
4. Shadowed `status()` in `fno.py` (cosmetic). Fixed.
5. The deals API silently caps responses at 70 rows: monthly downloads held 25k of 210k deals. Re-fetched daily.
6. Concentration checks ignored open positions and missed CUPID. Fixed: "without top-5 trades" OOS after tax moved
   from A 19.5% / B 12.7% (wrong) to **A −6.2% / B −6.1%** (correct).

## 7. Data gaps and assumptions that could change the conclusion

- **Universe is not the point-in-time Nifty 500** (no free history). It is the top 500 by 6-month median turnover with
  ₹5 cr / ₹50 filters, and it includes later-delisted stocks (238 of 1,304 names). Liquid small caps such as CUPID can
  enter that would never be in the Nifty 500, so the momentum-fund comparison is not like-for-like.
- Signal (a) excluded. (d) is partial: no clean promoter-trade history, keyword rules on announcement text, and
  about 950 deal days still truncated (mostly 2023–26). Sectors use **today's** industry labels; ASM/GSM and the 5% band apply only from 2026-11-27.
- Circuits are inferred (high = low with a move ≥ 1.9%), not from band files. Delisted stocks exit at their last close (optimistic).
- Tax at today's rates for all years (20% / 12.5% above ₹1.25 lakh, no cess); STT not deductible; dividends taxed at 30%.
  Decision time 20:00 IST using the same day's bhavcopy, delivery and F&O files.
- Momentum 50 TRI before its 2021 launch is NSE's back-calculation. 2026 is a partial year.

## 8. Three strongest reasons to doubt these results

1. **A few trades carry everything.** Without the 5 best trades (incl. open CUPID), OOS CAGR is about −6% after tax for
   both A and B. One position is 70–76% of the final portfolio. 2026 is about 50% of all profit.
2. **Stage 2 is unstable.** It helped in-sample (+4.9/yr) and hurt out of sample (−6.2/yr). Moving the evidence
   data one day changes 35% of monthly picks. The ablation reverses between periods. Weekly rebalancing collapses OOS to 10%.
3. **"Beats random" is a low bar here.** The random portfolios share the exit rules (sell below momentum rank 40,
   −15% stop), which force monthly churn on random picks. Their median is 5.6% OOS against 13.8% for the Nifty 500
   TRI, so a high percentile partly reflects how costly the rules are for random picks, not the quality of selection.

Files: `results/` (metrics, daily equity, trades with tax lots and exit reasons, fills/retries, signals for every
shortlisted stock and date, ICs, random distributions, robustness, stress, yearly), `charts/` (log equity +
drawdown, random distributions with A/B marked, neighbourhood heatmaps), `01_integrity_tests.md`, `02_bugs_found.md`.
