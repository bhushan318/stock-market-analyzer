# DECISIONS.md — strategy decision log

Read this file at the start of every session, before changing strategy code.
It records what has been decided, on what evidence, and what is still open.
Do not change the live or paper strategy unless a change is listed under "Decided".
New ideas go under "Open questions" and are tested with the audit rules below.

Last updated: 2026-11-29 (**TRADING PROJECT CLOSED**: edge-probability gate 31% < 80%. Decision: monthly SIP into a Nifty 500 index fund, direct plan. See section 0.)

---

## 0. Final decision (2026-11-29): trading project closed

**Gate result.** The edge-probability gate (AUDIT/edge_probability/RESULTS_EDGE.md) came back at **31%**, against an
80% threshold.
- Inputs: monthly after-tax curves of the final configuration vs the Momentum 50 fund (TRI − 0.5%), 2006-04 → 2026-11.
- Excess +3.6 points a year, tracking error 21.5%, information ratio 0.17.
- Stationary block bootstrap: P(excess > 0) = 76%.
- Deflated Sharpe over the 36 configurations tried in rounds 1–3: **31%**.
- Skeptical Bayesian update (prior N(0, 2 points)): P(excess > 0) = 61%.
- Gate = the lower of the deflated and Bayesian numbers.

**Conclusion.** There is no reliable edge over the Momentum 50 fund after tax. The momentum bot gets **no real money**.
- It stays off: `config.yaml trading.enabled: false`, and the Pi timers are disabled.
- The paper bot may be switched back on for observation only, with the same flag.
- The money decision is a **monthly SIP into a Nifty 500 index fund, direct plan** (FUND_SELECTION.md). The fund choice is the owner's.

**Q12 deviation.** The split entry variant met the Q12 adoption rule (it beat day-1 open in P1, P2 and P3).
It was *not* adopted, because its margin was within the noise band: the 1-day-delay check moved the base by as much (P2 20.0 vs 20.0, P3 24.0 vs 24.2), and its average entry was 0.1% worse.
- This is a deviation from a pre-registered rule, recorded here.
- **Rule for the future:** a variant must beat its baseline by more than the noise band (the larger of the costs × 2, slippage × 2 and 1-day-delay changes) in *every* period. Beating by any margin is not enough.

**Q13 (live execution) cancelled.** The execution module stays in the repo, dry-run only and switched off.
- It is protected by the double live lock plus `trading.enabled: false`.
- No static IP and no Kite Connect app are to be set up.

**Reopening rule.** Only a genuinely new idea reopens the trading project, and it must go through these steps in order:
1. Write it down and pre-register it in this file, with its adoption gate, before any test is run.
2. Judge it with the same edge-probability gate: deflated Sharpe over all trials so far, plus the skeptical Bayesian check; the lower number must be ≥ 80%.
3. Count every variant tried as a trial. The count started at 36 and only goes up (37 after 0c, 40 after 0d, 42 after 0e, 54 after 0f, 56 after the 0f hold look, 57 after 0g, 63 after 0h, 68 after 0i, 70 after 0j, 73 after 0k, 75 after 0m, 77 after 0n).

Neighbours, re-tunings and re-runs of ideas already tested are not new ideas. The audited state is tagged `trading-closed-2026-11`.

## 0n. Pre-registered test: spare lump sum - invest now vs stagger vs wait for a fall (2026-12-12, trials 76-77, before any returns)

Owner (after news of a market fall, Momentum 50 fund −14% from peak): "is it good to buy today?" -> test whether
waiting for a fall beats investing spare money straight away, in the owner's 50/50 mix. The SIP itself is not changed.
- **Money:** ₹1 lakh spare at a start date, into 50/50 Nifty 500 fund (TRI − 0.27%) / Momentum 50 fund (TRI − 0.50%),
  split 50/50 at each purchase, never rebalanced (same fund NAVs as `auditor sipmix`). Money not yet invested sits in a
  liquid fund at 6.0%/yr, taxed at a 30% slab -> 4.2%/yr after tax (assumption; the owner's slab is not known).
- **A, invest now:** all on the start day's NAV.
- **Trial 76, B, stagger:** 3 equal parts on the first trading day of months 1, 2, 3.
- **Trial 77, C, wait for a 10% fall:** each day after the close, if the 50/50 daily-rebalanced fund index is ≥ 10% below
  its highest close of the previous 252 trading days, invest everything at the NEXT trading day's NAV (fund order
  timing). If no such day within 12 months, invest everything at the 12-month date. If the fall already holds at the
  start, it invests on day 2.
- **Measured:** after-tax value at the same end date for A/B/C (sold FIFO; >365 days 12.5% above the ₹1.25 lakh
  exemption, else 20%), plus after-tax liquid interest. Starts: every month's first trading day from 2006-04; horizons
  5 and 10 years. Reported: share of starts where B / C beat A, median and worst ₹ difference per ₹1 lakh, results by
  start period P1 2006-12 / P2 2013-19 / P3 2020+, C's median days waited and share of deadline buys, and (descriptive)
  starts where the mix was already 5-15% below its 1-year high (like today).
- **Pass ("waiting pays"):** B or C beats A in ≥ 60% of 10-year starts AND has a positive median ₹ difference in each of
  the start periods P1, P2 (P3 has no 10-year starts; 5-year starts are used for P3 instead). Otherwise: invest spare
  money straight away is the default.
- `python -m auditor lumpsum` -> AUDIT/lumpsum/. Trial count 75 -> 77.
- **Result (2026-12-12): both FAIL -> invest spare money straight away.** B (stagger) beats A in 38% of 10-year starts,
  median −₹4,134 per ₹1 lakh. C (wait for 10% fall) beats A in 57% (< 60%), median +₹2,435, but P3 (5y) median
  −₹19,431 and worst −₹2.56 lakh. On 2026-12-11 the mix was only 0.75% below its 1-year high. AUDIT/lumpsum/RESULTS_LUMPSUM.md.

## 0m. Pre-registered test: tighter stop-loss on `final` (2026-12-06, trials 74-75, before any returns)

Owner: "cut the losses early - instead of 15% what if we make it 7.5%". Earlier evidence (round 2 Q5, round 3 R3.2,
trailing stops): −15%, −30% and 20-40% trailing stops all lost to the rank-only exit; −7.5% / −10% were never run.
- **Variants:** `final` unchanged (10 positions, shortlist 25, sell at momentum rank > 40, vetoes, 2% market switch,
  monthly) plus a fixed stop from the buy price: **trial 74 = −7.5%**, **trial 75 = −10%** (the curve between 7.5 and the
  tested 15). Engine rule as before: a close ≤ buy price × (1 − stop) sells at the next open (slippage and charges as
  in rounds 1-3). A stopped stock can be bought again at a later month-end if it ranks.
- **Periods / costs / tax:** round-2 periods P1 2006-12, P2 2013-19, P3 2020-now and full; after Zerodha charges, 20%
  STCG; survivorship: liquid top 500 point-in-time panel.
- **Pass:** a variant replaces the rank-only exit only if its after-tax CAGR beats `final` in **each** of P1, P2, P3.
  Also reported, not deciding: max drawdown, worst year, number of stop exits, win rate, average win / loss, and the
  Nifty500 Momentum 50 TRI fund (−0.5%) for reference.
- `python -m auditor stops` -> AUDIT/stops/. Trial count 73 -> 75.
- **Result (2026-12-06): both FAIL.** After tax, full period: final 20.6%, −7.5% 17.1%, −10% 17.6%. −7.5% beats final in
  no period, −10% only in P2 (21.5% vs 20.9%). AUDIT/stops/RESULTS_STOPS.md.

## 0l. SIP set up (owner's decision, 2026-12-01)

- **Mix:** 50/50 Nifty 500 / Nifty500 Momentum 50 (AUDIT/sip_mix). **Funds (Direct, Growth):** Motilal Oswal Nifty 500
  Index Fund (AMFI 147625) and Nippon India Nifty 500 Momentum 50 Index Fund (152881). Runner-ups for the tracking
  check: Axis Nifty 500 (152731) and Axis Nifty500 Momentum 50 (153244).
- **Instalment:** ₹1 lakh a month (₹50,000 per fund, two SIPs) on the **5th** (salary arrives on the 1st; waiting to the
  25th adds only ~0.04 pts/yr, AUDIT/sip_day). First instalment **5 January 2027** (mandate registration time).
- **Platform:** Zerodha Coin (units held in the CDSL demat). Transactions reach the tracker via the CSV import; the CAS
  parser reads CAMS/KFintech statements only (a CDSL-CAS parser is not built).
- **Rules:** keep 50/50 only by directing new instalments to the underweight fund (never selling); no sell / exit /
  pause messages because of market levels or falls (Q11). March harvest plan and April review are for approval only.
- Tracker: config.yaml `sip.funds`; sipwatch now handles several funds (own index, runner-up and alerts per fund).

## 0k. Pre-registered test: post-results drift (PEAD), alone and combined with `final` (2026-12-01, trials 71-73, before any returns)

Owner: test the NSE research's #2 idea, and also whether combining it with `final` works better.
Data: fundamentals.db quarterly results (standalone, quarterly, non-cumulative, one filing per company-quarter, exact NSE
broadcast timestamps, profit in rupees; checked 2026-12-01 without looking at returns). Universe: audit liquid top 500.
- **Event:** a quarterly filing with net profit for quarter q and for q−4 (period ends 360-370 days apart). Shares =
  paid-up capital / face value from that filing, else the latest earlier filing's (none -> event dropped).
- **Surprise (SUE):** (NP_q − NP_q−4) / market cap, market cap = shares × raw close of the last session BEFORE the filing
  date. The stock must be in the universe at that session.
- **Timing:** decision at the close of the last session on or before the filing date; entry at the open of the first
  session after the filing date (the announcement-day reaction is not traded).
- **Qualifying event:** SUE ≥ the 90th percentile of SUEs of eligible events filed in the previous 365 days (at least 100
  events; computed at the decision, no look-ahead).
- **Trial 71 - PEAD book alone:** ₹1 lakh, 10 slots (equity/10 per buy), qualifying events bought in SUE order, held 63
  sessions then sold at the next open; no stop, no switch, no vetoes; full slots -> event skipped.
  Random control: same buy days and counts, random universe stocks, 200 runs per period, seed 4700.
  **Pass (all):** after-tax CAGR above Nifty 500 TRI − 0.2% and above the random median in each of P1, P2, P3; and the
  section-0 gate vs the Momentum 50 fund ≥ 80% (N = 73).
- **Trial 72 - `final` + PEAD priority:** `final` unchanged except the buy order inside its shortlist: stocks with a
  qualifying event whose entry session falls in the 63 sessions before the decision go first (momentum order among
  them), then the rest in momentum order. ₹1 lakh.
- **Trial 73 - blend:** ₹10 lakh = ₹5 lakh in `final` + ₹5 lakh in the PEAD book (two separate books, each taxed on its
  own, summed), vs `final` with ₹10 lakh.
- **Pass 72 / 73 (each; all):** after-tax CAGR beats `final` (same capital) by more than the noise band (0.49 / 0.90 /
  1.07 pts) in each of P1, P2, P3; and the section-0 gate ≥ 80% (N = 73).
- **Event study (information, no pass role):** market-adjusted return (stock open after filing -> close 21 and 63 sessions
  later, minus Nifty 500 TRI) by rolling SUE decile; top vs bottom decile vs all; halves 2008-2016 / 2017-2026.
- A pass of 71 or 72/73 = a shadow book in the paper bot only; `final` stays frozen (0b). Trial count 73 either way.
- **Result (2026-12-01): all three FAIL, dropped.** Event study: best-surprise decile +1.6% vs Nifty 500 over 63 sessions
  (t 0.6; +2.2% since 2017, t 1.3), nothing over 21. 71 alone 5.5 / 3.2 / 17.2%; 72 final + priority 15.1 / 16.7 / 23.0%
  (below `final` in every period); 73 blend 12.0 / 13.9 / 20.9%. AUDIT/pead/RESULTS_PEAD.md. Trial count now 73.

## 0j. Pre-registered comparison: the NSE research's momentum spec vs `final` (2026-12-01, trials 69-70, before any result)

Owner shared an NSE-specific research review; its #1 recommendation is plain long-only cross-sectional momentum.
Replicated exactly as written there, to see how it differs from `final`:
- Rank the point-in-time liquid top 500 monthly by 12-1 month total return (skip the latest month; adjusted closes).
- Hold the top 30, equal weight; monthly full rebalance (sell anything that leaves the top 30); no stop, no market switch,
  no vetoes, no sector cap, no trend or 52-week-high filter. Trial 69: relative ranking only. Trial 70: the same, but
  only stocks with a positive 12-1 return ("absolute strength", Sehgal et al. 2025).
- ₹10 lakh (30 positions at ₹1 lakh would distort the flat DP charge); `final` re-run at ₹10 lakh for a fair comparison.
  Same engine, costs, tax, periods P1/P2/P3/full.
- Benchmarks (reported): Nifty200 Momentum 30 TRI − 0.5% (the research's benchmark), Nifty500 Momentum 50 TRI − 0.5%,
  Nifty 500 TRI − 0.2%.
- These are comparisons, not candidates; adoption would still need: beat `final` by more than the noise band in every
  period, then the section-0 gate. Trial count becomes 70 either way.
- **Result (2026-12-01):** neither beats `final` (69: −15.8 / −7.2 / +5.5 pts; 70: −19.1 / −7.2 / +5.5). Without the market
  switch the plain spec fell 79% in 2008; it did better in 2020-26. AUDIT/research_mom/RESULTS_RESEARCH_MOM.md. Trial count 70.
- **Data check for PEAD (coverage only, no returns looked at):** quarterly net profit with exact filing timestamps exists
  for 62-94% of the liquid universe per quarter (2008-2026; universe 127-485 stocks), year-ago quarter included.

## 0i. Pre-registered tests from the owner's strategy review (2026-12-01, trials 64-68, before any result)

**Trials 64-67: opening-range breakout (ORB), long only, Nifty 50, 0f data** (Yahoo 5-minute bars, 2 Sep - 30 Nov 2026).
- A "first candle" (as the US ORB paper, long side only): if the 09:15 bar closes above its open, buy at the 09:20 bar's
  open + 0.02%; stop = the 09:15 bar's low; otherwise exit at the day's last bar close − 0.02%. A red first bar = no trade.
- B "15-minute range": range = high/low of the 09:15-09:25 bars. From the 09:30 bar to the 14:30 bar, the first bar whose
  high exceeds the range high buys at max(range high, bar open) + 0.02%; stop = range low (if the entry bar's low also
  reaches it, the trade is stopped in that bar); otherwise exit at the last bar close − 0.02%. One trade per stock-day.
- Stop exits at the stop price − 0.02% (a gap below the stop fills at that bar's open − 0.02%).
- Universe: (i) all 50 -> trials 64 (A), 65 (B); (ii) "in play": the 10 stocks with the highest relative volume of the
  opening bars (A: 09:15 bar; B: 09:15-09:25) vs their average over the previous 10 sessions, relative volume > 1 ->
  trials 66 (A), 67 (B). The first 10 days cannot be used for (ii).
- ₹1 lakh per trade, Zerodha intraday charges (0f), before tax. Information only: stop slippage 0.10%.
- Pass (each; all): average per trade > 0 in both halves of the days; day-bootstrap P(mean > 0) ≥ 98.75% (95% / 4);
  Monte Carlo median year > 0 (10,000 years of 250 days, up to 5 random trades a day). A pass = paper trading only.

**Trial 68: RSI(2) pullback on the Nifty 50, 2006-2026.**
- Series: Nifty 50 TRI (indices.db) − 0.10%/yr (NIFTYBEES-like cost). RSI(2) = Wilder RSI over 2 closes.
- At the close of day t: if out of the market, RSI(2) < 10 and close > its 200-day average -> buy at the close of t+1.
  If in: close > its 5-day average, or 10 sessions held -> sell at the close of t+1. All capital in or out; ₹1 lakh.
- Out of the market: liquid fund at 6.5%/yr, taxed yearly at 30%.
- ETF charges: STT 0.001% on sells (equity-fund units), stamp 0.015% on buys, NSE 0.00297% + SEBI + GST, ₹15.93 DP per
  sell, slippage 0.03% per side. Information only: STT 0.1% each side (share rate).
- Tax: FIFO by financial year; held ≤ 1 year = 20%, losses carried forward 8 years; end value after liquidation tax.
- Benchmark: buy-and-hold of the same series, LTCG 12.5% above ₹1.25 lakh at the end. Periods P1 2006-04 → 2012,
  P2 2013 → 2019, P3 2020 → latest.
- Pass: after-tax CAGR ≥ buy-and-hold after tax in each of P1, P2 and P3. Also reported: time in market, worst fall,
  trades, win rate. Check (information): 2020-2026 on real NIFTYBEES prices (market.db) with fills at the next open.
- Trial count becomes 68 either way.
- **Results (2026-12-01):** RSI(2) (68) **FAIL**: 3.3-4.0% vs 9.4-12.5% buy-and-hold after tax. ORB 64, 65, 66 **FAIL**.
  **ORB 67 (15-minute breakout, in-play stocks) PASSES its rule**: 290 trades, +₹366 per ₹1 lakh trade, both halves
  positive, bootstrap 100%. Checks: daily P&L correlates 0.83 with the market's intraday move (−₹358 per trade on down
  days); September lost (−₹136); half the edge is "in-play stocks rose"; best 5 days = 58% of profit; one pass in 68
  trials from one rising stretch. Per the rule: paper trading only (forward 5-minute collection needed; no longer
  history exists). AUDIT/orb/RESULTS_ORB.md, AUDIT/rsi2/RESULTS_RSI2.md. Trial count now 68.

## 0h. Pre-registered test: pick 10 "growing" Nifty 50 stocks at 12:15 (2026-12-01, trials 58-63, before any result)

Owner: the 0g run used the wrong time (owner meant about 12:00, not 09:15), and only 10-15 chosen stocks should be traded,
e.g. growing ones, strong sectors or positive news. Positive news cannot be tested on these 60 days (local NSE
announcements cover November only, 52 Nifty 50 items); a news rule needs an announcement-history fetch first (later).
Same data as 0f (Yahoo 5-minute bars, today's Nifty 50, 2 Sep - 30 Nov 2026; daily bars for previous closes and trends).
- **Selection at 12:15, 10 stocks a day, using only data available then:**
  S1 strong today: top 10 by (12:15 bar open / previous close − 1).
  S2 rising trend: among stocks whose previous close is above their 20-session average close, top 10 by 20-session return
     to the previous close (fewer than 10 qualify -> only those).
  S3 strong sector: sectors (the Nifty 50 list's Industry) ranked by the average S1 return of their stocks; take stocks
     from the best sector down, each sector's stocks in S1 order, until 10.
- **Exit X (trade level, as 0f):** every selected stock, ₹1 lakh, buy at the 12:15 open + 0.02%, sell at +0.2% if reached by
  the 14:10 bar, else at 14:15 − 0.02%; intraday charges. Trials 58 (S1), 59 (S2), 60 (S3).
- **Exit Y (owner's ₹5 lakh portfolio, as 0g but at 12:15):** 5 slots; free slots buy at the 12:15 open the selected
  stocks in rule order (not already held); same day sell at +0.2% if any bar from 12:15 to the close reaches it
  (intraday charges); otherwise held as delivery and sold only at +0.4% on a later day (delivery charges); never at a
  loss; a run from every start day to 30 Nov. Trials 61 (S1), 62 (S2), 63 (S3).
- **Monte Carlo (reported, owner wants the median):** X: 10,000 years of 250 days drawn from the 59, 5 random selected
  trades a day; min / median / max. Y: min / median / max of profit over all start days.
- **Pass X (all):** average per trade > 0 in both halves of the days, day-bootstrap P(mean > 0) ≥ 99.2% (95% / 6 trials),
  and Monte Carlo median > 0. **Pass Y (all):** median start-day profit > 0, and above equal-weight buy-and-hold of the 50
  stocks for ≥ 80% of start days. A pass earns paper trading only. Trial count 63 either way.
- **Result (2026-12-01): all 6 FAIL, dropped.** X: −₹108 to −₹151 per trade, Monte Carlo median year −₹1.35 to −₹1.91 lakh.
  Y: S1 has a positive median (+₹6,777 over start days, 83% of starts in profit) but buy-and-hold of the 50 made a median
  +₹38,159 and beat it from every start; S2/S3 medians negative. AUDIT/select10/RESULTS_SELECT10.md. Trial count now 63.

## 0g. Pre-registered test: ₹5 lakh, 5 daily scalps, never sell at a loss (2026-12-01, trial 57, before any result)

Owner's rule: start with ₹5 lakh as 5 slots; each morning fill free slots; sell only at a profit, holding as delivery
for as long as it takes. Question: how often is all the money stuck, and what is the profit, especially in the worst case.
- **Data:** audit daily panel 2005-2026 (adjusted OHLC, delisted stocks included). Universe each day: point-in-time top
  50 by 126-day median traded value (a Nifty 50 stand-in without survivorship bias). Daily bars are exact here: with a
  buy at the open and no stop, a limit sell fills on any day whose high reaches it.
- **Each session, in order:** (1) positions bought on an earlier day sell if the day's high ≥ entry × 1.004 (+0.4%, about
  +₹140 per ₹1 lakh after delivery charges), at that price − 0.02%; (2) slots free at the open (freed on an earlier day)
  buy at the open + 0.02%: stocks of the universe that opened below the previous close, biggest gap down first, not
  already held; budget = cash / free slots (profits compound); (3) a position bought today sells the same day if the
  high ≥ entry × 1.002 (+0.2%, about +₹117 after intraday charges); otherwise it is held as delivery.
- **Never sold below target, no time limit.** A stock that stops trading while held stays at its last close.
  Positions open at the end are valued at the last close minus delivery sell charges.
- **Charges:** same-day round trip = Zerodha intraday (0f); held positions = Zerodha delivery (STT 0.1% each side, stamp
  0.015%, transaction, SEBI, GST, ₹15.93 DP per sell). Before tax (same-day profit = slab-rate income; held = STCG 20%).
- **Windows:** every 3-year and 1-year window starting at a month start from 2006-04; the full period; and fixed
  worst-case starts run to the end of data: 2008-01-01, 2010-11-01, 2015-03-02, 2020-01-20, 2024-09-27.
- **Reported:** share of days with all 5 slots full ("no money to trade"), longest such stretch, trades, profit and CAGR,
  worst fall of the marked value, longest-held position, losses still open at the end; vs ₹5 lakh in Nifty 500 TRI − 0.2%.
- **Pass (all):** beats Nifty 500 buy-and-hold (both before tax) in ≥ 80% of 3-year windows, AND its worst 3-year window is
  no worse than Nifty 500's worst. If it passes: paper trading only. Trial count 57 either way.
- **AMENDED 2026-12-01 at the owner's request, before any run** (owner: 2006-2026 charges and markets are too different):
  the data, windows and pass rule above are REPLACED by:
  - Data: the 0f set (Yahoo 5-minute bars, today's Nifty 50, complete days 2 Sep - 30 Nov 2026), turned into daily
    open (first bar), high (max), close (last bar); previous close from Yahoo daily bars. Buy at the 09:15 open (owner:
    "at the start of day"). Steps (1)-(3), targets, charges and never-sell-at-a-loss unchanged.
  - Windows: a run starting on every trading day, each to 30 Nov; "worst case" = the worst of these starts.
  - Benchmark: ₹5 lakh split equally across the same 50 stocks at the start day's open, held to 30 Nov.
  - Pass (all): ends above the benchmark (both before tax) for ≥ 80% of start days, AND its worst start is no worse
    than the benchmark's worst start. 60 days is a screen only: a pass earns paper trading, never real money.
- **Result (2026-12-01): FAIL, dropped.** 0 of 58 start days beat buy-and-hold; 57 of 58 lost money (start 2 Sep −₹19,980,
  worst start 18 Sep −₹25,561, while holding the 50 stocks made +₹27,552 / +₹36,869). All 5 slots stuck on up to 69% of
  days (25 days in a row). AUDIT/neverloss/RESULTS_NEVERLOSS.md. Trial count now 57.

## 0f. Pre-registered screen: midday intraday scalps on Nifty 50, 5-minute bars (2026-12-01, trials 43-54, before any data download)

Owner's idea: trade only around 12-2 pm (away from the open, the close and most news), small targets of 0.1-0.2%,
optionally only stocks having a bad day, with or without a stop-loss.
- **Data:** Yahoo Finance 5-minute bars, last 60 days (the most Yahoo serves), today's Nifty 50 (survivorship: today's
  list; minor over 60 days). Times in IST, bars labelled by start time. A stock-day is used only if it has the 12:15
  bar, every bar to 14:10, and a previous session close. Bars with high < low, zero prices or a jump > 10% vs the
  previous bar are treated as bad prints and drop that stock-day.
- **Trade:** buy at the open of the 12:15 bar + 0.02% slippage. Exit, checked bar by bar from 12:15 to 14:10:
  target hit when a bar's high ≥ entry × (1 + target) -> sold at exactly that price (limit order);
  stop hit when a bar's low ≤ entry × (1 − stop) -> sold at that price − 0.02%; if both in the same bar, the STOP counts
  (conservative); otherwise sold at the 14:10 bar close (= 14:15) − 0.02%. One trade per stock per day, ₹1 lakh each.
- **Charges (Zerodha intraday equity):** brokerage min(₹20, 0.03%) per order; STT 0.025% on the sell; NSE transaction
  0.00297% per side; SEBI ₹10/crore; GST 18% on brokerage + transaction + SEBI; stamp 0.003% on the buy.
  ₹10 lakh per trade is also reported (information only). Intraday profit is taxed at the slab rate: not deducted here.
- **Grid = 12 trials (43-54):** target 0.1% or 0.2% × stop none or 0.3% × entry rule:
  (a) every Nifty 50 stock; (b) only stocks that opened red (first bar's open < previous session's close);
  (c) only stocks down 1% or more at entry vs the previous close. (News filter not possible: no announcement history
  for these 50 stocks in the last 60 days on the PC.)
- **Pass (each trial; all must hold):** mean net profit per trade (₹1 lakh, after charges) > 0 in BOTH halves of the
  days (first 30 / last 30); and a day-block bootstrap (10,000 resamples of days, seed 4300) gives P(mean net > 0)
  ≥ 99.6% (95% adjusted for 12 trials). Win rate is reported but has no pass role.
- **Deviation, recorded:** the section-0 edge gate (monthly returns vs the Momentum 50 fund) cannot be applied to 60
  days of intraday trades. This is a screen: a pass only earns paper trading plus a longer re-test (Yahoo 1-hour bars,
  2 years) - never real money. A fail drops the idea. The trial count becomes 54 either way.
- **Result (2026-12-01): all 12 FAIL, dropped.** 59 days, 2,942 stock-days. Win rates 47-78%, but every trial loses
  ₹123-189 per ₹1 lakh trade after charges, in both halves (bootstrap P > 0 = 0%). The 0.1% target wins 77% of the time
  and keeps ₹18 per win; one loss (about −₹640) wipes out 35 wins. AUDIT/midday/RESULTS_MIDDAY.md. Trial count now 54.

## 0e. Pre-registered tests: residual momentum (trial 41) and a breadth market gate (trial 42) (2026-12-01, before any result)

Owner approved both on 2026-12-01. Each is ONE fixed variant of `final`, tested separately (never combined in this test).
`final` = 10 positions, shortlist 25, sell at momentum rank > 40, no stop, vetoes, market switch (Nifty 500 vs its
200-day average, 2% buffer), monthly, momentum order (mode A). Same engine, costs, tax, ₹1 lakh, periods P1 2006-04 → 2012,
P2 2013 → 2019, P3 2020 → latest, point-in-time liquid top 500.

**Trial 41: residual momentum** (ranks stocks on the part of their return the market does not explain).
- Monthly blocks of 21 sessions ending at the decision close: R_k = C[i−21k] / C[i−21(k+1)] − 1 for k = 0…35 (adjusted
  closes), and the same blocks M_k for the Nifty 500 TRI. Market only, no sectors (sector labels leaked in Q10).
- Beta and alpha by least squares of R_k on M_k over all valid k ≤ 35, at least 12 valid blocks (else no score).
- Residuals e_k = R_k − alpha − beta × M_k. Score = mean(e_1…e_11) / std(e_1…e_11) (k = 0, the last month, skipped as now).
- The score replaces the momentum score everywhere in `final`: z-scored across the universe, used for rank, shortlist and
  the hold/sell rank. Eligibility filters (close > 200-day average, within 25% of the 52-week high), vetoes, switch,
  sizing and exits unchanged.

**Trial 42: breadth gate** (replaces the 200-day market switch).
- Breadth B_i = share of the day-i universe whose close is above its own 50-day average (at least 40 closes in the window).
- Smoothed: S_i = mean of B over the last 5 sessions. Gate turns OFF (no new buys; holdings keep the normal rank exits,
  exactly as the switch works now) when S_i < 40%; back ON when S_i > 50%. Starts ON.
- Everything else as `final`. India VIX is not used (no history in our database).

**Pass rule (each trial separately, all must hold):**
- (A) after-tax CAGR beats `final` by more than the noise band in each of P1, P2 and P3 (0.49 / 0.90 / 1.07 points,
  section 0 rule);
- (B) the section-0 edge gate vs the Momentum 50 fund (lower of deflated Sharpe over all trials, now 42, and the
  skeptical Bayesian P(excess > 0)) is ≥ 80%.
- Also reported (no pass role): worst fall, worst year, percentile vs 200 random portfolios under the same rules
  (seed 4100), time in cash (trial 42), overlap of holdings with `final` (trial 41).
- **If one passes:** a comparison book in the paper bot only; `final` stays frozen (0b); real money still needs section 0.
- **If it fails:** recorded and dropped. The trial count becomes 42 either way.
- Owner gave the go-ahead on 2026-12-01 after reading these rules.
- **Result (2026-12-01): both FAIL, dropped.** vs `final` (16.0 / 20.9 / 23.1%): residual momentum 11.3 / 24.1 / 16.8%,
  breadth gate 12.2 / 17.5 / 28.4% after tax (P1/P2/P3); each wins one period only. Bayesian P(excess > 0) 53% / 57%.
  AUDIT/resmom_breadth/RESULTS_RESMOM_BREADTH.md. Trial count now 42.
- **Open method question (owner):** the deflated Sharpe's trial spread now includes the jump trials 38-40 (−22 to −41
  pts/yr), which pushed both DSRs to 0% (14% / 21% without them). Verdicts unchanged; decide before the next gate
  whether only same-family trials enter the spread (N stays the full count either way).

## 0d. Pre-registered test: buy after a one-day jump of 5% or more (2026-12-01, trials 38-40, before any result)

The owner saw about 50 NSE stocks rise 5%+ on 2026-12-01 and asked whether buying such stocks *after* the jump works.
(Owner called it "trial 40"; the count stood at 37, so the primary rule is trial 38 and the two extra holding periods
are trials 39 and 40.) A new kind of rule, not a variant of `final`.
- **Universe (point-in-time):** the audit's liquid universe on the signal day: top 500 by 126-day median traded value,
  60-day median traded value ≥ ₹5 cr, price ≥ ₹50. Thin, SME, penny and surveillance-only stocks are therefore out.
- **Signal (day i close):** adjusted close-to-close return C[i] / C[i-1] − 1 ≥ +5%, with both closes present.
- **Buy:** every session is a decision day. Candidates ranked by the day-i return, largest first; buy at the day i+1
  open (engine retry if locked at the upper circuit). At most 5 positions; budget per buy = previous equity / 5.
- **Sell:** time exit only. A position is sold at the open after it has been held H sessions. No price stop (earlier
  tests: stops lose), no market switch, no vetoes, no target: a pure test of the idea.
- **H = 20 sessions (about one month) is the primary rule (trial 38) and the only one judged.** H = 5 (trial 39) and
  H = 60 (trial 40) are reported as information; neither can be adopted from this test, even if it looks better.
- **Same engine as the audit:** ₹1 lakh, 0.15% slippage per side, Zerodha delivery charges, FIFO tax by financial year
  (STCG 20%, LTCG 12.5% above ₹1.25 lakh), idle cash 6.5%, periods P1 2006-04 → 2012, P2 2013 → 2019, P3 2020 → latest.
- **Controls:** (1) random: the same rule, but each day's candidate list is replaced by the whole day's universe in
  random order (same slots, same H); 200 runs per period, seed 3800. (2) Nifty 500 TRI − 0.2% buy-and-hold.
  (3) Nifty500 Momentum 50 TRI − 0.5% (the gate's benchmark).
- **Passes only if all three hold for H = 20:**
  (A) after-tax CAGR above the median random run in each of P1, P2 and P3;
  (B) after-tax CAGR above Nifty 500 buy-and-hold in each of P1, P2 and P3;
  (C) the section-0 edge gate vs the Momentum 50 fund (lower of deflated Sharpe over all trials, now 40, and the
  skeptical Bayesian P(excess > 0)) is ≥ 80%.
- **If it passes:** a comparison book in the paper bot only; `final` stays frozen (0b); real money still needs section 0.
- **If it fails:** recorded and dropped. The trial count becomes 40 either way.
- **Result (2026-12-01): FAIL, dropped.** H = 20: −10.2 / −15.6 / +4.4% after tax (P1/P2/P3) vs random median −5.5 / −1.5
  / +8.4% and Nifty 500 +8.3 / +12.0 / +14.4%; edge gate ≈ 0%. H = 5 and 60 also lose to random and the index.
  AUDIT/jump/RESULTS_JUMP.md. Trial count now 40.
- **Also reported (descriptive, no pass role):** trades per year, win rate, average win / loss, average return per
  trade before and after charges, charges as % of capital per year, share of signal days with more than 5 signals.

## 0c. Pre-registered test: inverse-volatility sizing (2026-11-30, trial 37, before any result)

Idea from an outside review the owner chose to test (the other suggestions were declined or already tested).
- **Rule:** at each monthly decision, the target set = holdings that stay + new buys. Each stock's σ = its 252-day
  annualised daily volatility at the decision close (the same σ as the momentum score).
  Multiplier m = (1/σ) / mean of (1/σ) over the target set, capped at 2.0 (= 20% of the portfolio). A missing σ gets m = 1.
  A new buy gets equity/10 × m; the day's cash is shared among that day's buys in proportion to m.
  Existing holdings are never resized: no rebalancing, consistent with the "no trimming" decision.
- **Everything else as `final`:** 10 positions, shortlist 25, rank > 40 exit, no stop, vetoes, 2% switch, monthly.
  Same costs and tax engine, P1 2006-04 to 2012, P2 2013-19, P3 2020-26.
- **Noise band:** the larger of the costs ×2, slippage ×2 and +1-day changes from round 3 = 0.49 / 0.90 / 1.07 points/yr (P1/P2/P3).
- **Passes if either:**
  (A) its after-tax CAGR beats `final` by more than the noise band in all of P1, P2 and P3; or
  (B) its after-tax CAGR is no lower than `final` minus the noise band in any period, AND its worst fall is smaller
  by at least 4 points in every period (the lower end of the reviewer's claim).
- **If it passes:** it is added as a comparison book in the paper bot. `final` stays frozen (section 0b). Adopting it
  for real money would still need the section 0 gate.
- **If it fails:** recorded and dropped. The trial count becomes 37 either way.
- **Result (2026-11-30): FAIL, dropped.** CAGR -0.3/-0.5/-0.0 pts, worst fall only 0.5/1.9/1.6 pts smaller (needed 4).
  AUDIT/invvol/RESULTS_INVVOL.md. Trial count now 37.

## 0b. Paper trading for observation (pre-registered 2026-11-29, before any live result)

The owner still believes the strategy has an edge, so the paper bot runs again **for observation only**.
- `config.yaml trading.paper_observation: true` runs the paper bot only. `trading.enabled` stays false, so
  execution (exec run/listen/kite-check) is still blocked. No real money; the SIP decision in section 0 is unchanged.
- Strategy frozen as audited: book `final` (10 positions, shortlist 25, sell at rank > 40, no stop, vetoes, 2% switch,
  monthly), ₹1 lakh. The shadow books keep running for comparison. **No rule changes during the test** (a change
  restarts the clock and counts as a new trial).
- Start: decision at the 2026-11-30 close, fills at the 2026-12-01 open. **Review: after the 2027-11-30 decision**
  (12 months). A 6-month look (June 2027) is information only; it triggers nothing.
- **Benchmark:** ₹1 lakh put in at the 2026-12-01 open, split 50/50 between Nifty 500 TRI − 0.27% and Nifty500 Momentum 50
  TRI − 0.5%. Both the benchmark and the book are valued as if sold at the review date, after tax.

**Success = all four, after tax, at the 12-month review:**
1. Book `final` ends above the benchmark.
2. It still ends above the benchmark with the profit of its single best position removed (net of 20% tax).
3. Its worst fall from a peak during the year is ≤ 25%.
4. `paper parity` shows the live decisions match the backtest engine, with no operational errors left unfixed.

**What follows:**
- **All four pass:** the strategy has earned another 12 months of paper trading. After that, the section 0 gate is
  re-run with the live months counted separately. Real money still needs that gate (≥ 80%) and the section 6 gates.
  One good year is not enough, because the strategy trails or beats a fund by ±20 points in a normal year.
- **Any one fails:** paper bot off, and the project stays closed under section 0.

---

## 1. Current baseline (paper only)

Configuration chosen after audit round 2 (portfolio A, 10 positions, no price stop):
- Universe: top 500 NSE stocks by 6-month median turnover, ≥ ₹5 cr/day traded, price ≥ ₹50,
  not in ASM/GSM, no 5% price band.
- Score: average z-score of (12-1 month return ÷ volatility) and (6-1 month return ÷ volatility).
  Must be above the 200-day average and within 25% of the 52-week high. Shortlist top 25.
- Vetoes: SEBI order, auditor resignation, fraud allegation, pledge increase (90 days), F&O ban.
- Portfolio: top 10, equal weight at entry (~₹10k each at ₹1 lakh), max 2 per sector. No weight cap.
- Rebalance: monthly (last trading day), executed at next open. Hold while in momentum top 40.
- Exits: momentum rank > 40 at the monthly rebalance, or any veto event. No price stop (provisional).
- Market switch: no new buys when Nifty 500 is > 2% below its 200-day average; resume > 2% above.
- Capital when live: ₹1,00,000. Delivery (CNC) only. No F&O positions, margin or leverage.

Status: NOT approved for real money. Chosen after seeing the data (~25 variants), so treat as a hypothesis.
Round 3: robust to costs ×2, slippage ×2, 1-day delay; 99th–100th percentile vs random; but hold-rank
neighbours 30/50 fall below the Momentum 50 fund in P2, and the round-2 exit choice was a 0.006-point coin flip
(the runner-up ATR stop makes 16.2% in P3, below the fund). Q9 fundamentals not testable (coverage); Q10 ML ranking
loses to the momentum order. No round-3 alternative adopted.
Paper: `trader/paper_live.py` runs this configuration plus two shadow books (5 positions + −15% stop = round-1
base A; 10 positions + −15% stop) with the backtest's own code; first decision 2026-11-30 close (needs `git pull`
done on the Pi 2026-11-29). Parity simulated on the PC: 18/18 decisions identical to the backtest re-run.

---

## 2. Decided (with evidence)

| Decision | Evidence | Date |
|---|---|---|
| Monthly rebalance, not weekly | Weekly: OOS after-tax CAGR 10.2% vs ~18% monthly (round 1, criterion 6) | 2026-11-29 |
| Keep the market switch | Smaller crash losses in every stress window, e.g. 2008 A −43% vs Momentum 50 index −70%; Mar 2020 −15% vs −37% | 2026-11-29 |
| Drop "never sell below buy price" (rule C) | Full period 3.4%/yr after tax; avg 4.2 of 5 positions at a loss; one position held 6,981 days; worst open −97%. Its OOS gain came from one forced tax sale | 2026-11-29 |
| Drop stage 2 evidence score (delivery %, F&O build-up, promoter/bulk deals, results) | +4.9/yr in-sample, −6.2/yr out-of-sample vs A; 35% of picks change if data shifts one day; promoter/deal signal predicted worse returns | 2026-11-29 |
| No profit-target exits (e.g. "sell at +5%") | Profits come from big winners: avg win +39–41% vs avg loss −15–16% at a 42% win rate. A cap removes the source of returns | 2026-11-29 |
| Retire the old Streamlit ML app (`StockPrediction.py`, `nifty_50_analyzer.py`) for decisions | See section 3 | 2026-11-29 |
| Benchmark to beat: Nifty500 Momentum 50 TRI − 0.5% expense, after tax (fund held > 12 months) | At ₹1 lakh, fund gains are mostly within the ₹1.25 lakh LTCG exemption; DIY swing gains pay 20% STCG | 2026-11-29 |
| 10 positions, not 5 | Highest worst-period after-tax CAGR: 13.9% vs 9.3% for 5; smaller start-date spread (4.5–6.4 vs up to 9.7 points) (round 2, Q2) | 2026-11-29 |
| Exit on momentum rank only; no −15% stop (provisional) | Beat the stop in P1/P2/P3: 16.0/20.9/23.1% vs 13.9/19.1/17.2%. But random portfolios gain ~half as much from the same change, so much of it is an exit effect (Q5) | 2026-11-29 |
| Keep market switch at 2% buffer | No switch: P1 6.9%, −56% DD. 0% and 4% buffers each lost in at least one period (Q7) | 2026-11-29 |
| No weight cap / trimming | Trims sold winners early; one P3 trim cost 4.6 points/yr at 10 positions (Q3) | 2026-11-29 |
| Keep top-500 universe; no top-200/300 restriction | Top 200 and 300 lost in at least one period (Q4) | 2026-11-29 |
| No sector-index filter | Worse in P1 and P3; P3 drawdown −54% (Q6) | 2026-11-29 |
| No ATR or 100-day-average exits | Each lost to rank-only exit in at least one period (Q5) | 2026-11-29 |
| No −30% catastrophic stop | Lost to rank-only exit in all of P1/P2/P3: 13.6/20.3/20.7% vs 16.0/20.9/23.1% (round 3, R3.2) | 2026-11-29 |
| Shortlist size 20–30 is irrelevant at 10 positions | Identical results; buys never reach rank 20 (R3.1) | 2026-11-29 |
| No sector-strength features or filters without point-in-time labels | Having a today-label alone predicts 3-month returns (IC +0.11, t 6.8): survivorship leak (R3, Q10 dev run) | 2026-11-29 |

---

## 3. Retired: old ML per-stock models and ML stock selection

Covers `StockModelComparison` (per-stock next-day direction models) and `Nifty50Analyzer`
(ranking Nifty 50 stocks by each stock's model test results to pick "top buys" and "expected 5-day returns").
Not part of the current working method or the paper bot (confirmed by Bhushan, 2026-11-29).
Kept here so it is not reintroduced. Not to be used for any buy/sell decision. Reasons:

1. Best model chosen using test-period return (composite score = 40% test return), then tuned. The test is not out-of-sample.
2. Reported strategy history includes training-period predictions (models predict on data they were trained on).
3. Scaler fitted on all data before the train/test split (leak).
4. No transaction costs or tax, with signals that can switch daily.
5. Default 1-month test period annualised (×252/21) and shown as "expected" return. One lucky month becomes ~40%/yr.
6. ~500 rows per stock, 50+ features, next-day direction target: noise-level signal, heavy overfitting.
7. Stock selection ranks 50 stocks by these test results, so it picks the luckiest model-stock pairs, not the best stocks.
8. Today's Nifty 50 list used for history (survivorship bias); `LARSEN.NS` should be `LT.NS`.

Replacement: audit question 10 (one cross-sectional model ranking the momentum shortlist,
walk-forward yearly retraining, fixed hyperparameters, costs and tax, shuffled-target check).
Reusable parts: data download and indicator code only, after review.

---

## 4. Open questions (audit round 2)

| # | Question | Status |
|---|---|---|
| Q1 | Is A's dependence on a few trades normal for momentum? | done: normal for 5 stocks (random portfolios even more concentrated); Momentum 50 comparison not possible |
| Q2 | Number of stocks | done: 10 |
| Q3 | Weight cap | done: no cap |
| Q4 | Universe size | done: keep top 500. Open concern: 86–109% of P2/P3 profit from stocks outside top 200 |
| Q5 | Exits | done: rank only (provisional) |
| Q6 | Sector filter | done: rejected |
| Q7 | Market switch buffer | done: 2% |
| Q8 | Hybrid with funds | done: DIY beat Momentum fund in P1/P2, lost in P3 (with stop); 50/50 lowest P3 drawdown |
| Q9 | Fundamental filters (point-in-time only): profitability, quality, P/E extremes | done: not testable on free NSE data (coverage < 80%; equity missing before 2022) |
| R3.1 | Robustness: costs ×2, slippage ×2, delay, start months, neighbours, random percentile | done: survives costs/slippage/delay; flags: hold rank 30/50 below fund in P2, positions 12 and worst start month tie fund in P3 |
| R3.2 | No-stop risk | done: 10/478 positions fell > 40%, 2 > 60% (GITANJALI −90%, PCJEWELLER −80%, lower-circuit runs); −30% safety net rejected |
| R3.3 | Selection bias (round-2 rules on P1+P2 only) | done: same pick, but by 0.006 pts over the ATR stop, which makes 16.2% in P3 |
| R3.4 | Small-stock effect | done: 90% of profit from outside top 200; slippage ×3 on them costs 0.3–1.0 pts/yr, still above fund |
| Q10 | ML ranking vs plain momentum score (RF, LightGBM, ridge, average, past-best; shuffled check) | done: weak real pattern (IC ≈ 0.05, t 2.0–2.7 vs shuffled) but past-best portfolio 18.6% vs 23.7% momentum order (2012→), below fund in P2; not adopted |
| — | News/event layer (Gemini labels) | paper only; no historical test possible |

---

## 5. Rules for changing the strategy

1. An idea becomes part of the strategy only after it passes the audit tests. Until then it is a paper experiment.
2. The 2019–2026 out-of-sample period has been seen. A change counts as better only if it beats
   current baseline A, after tax, in all three periods: P1 2006-04→2012-12, P2 2013-01→2019-12, P3 2020-01→latest.
3. Variants are fixed before running. No adding variants after seeing results without labelling them
   "chosen after seeing the data".
4. Every result must also pass: costs ×2, slippage ×2, one-day execution delay, parameter neighbours.
5. Treat out-of-sample CAGR > 35% or Sharpe > 1.5 as a likely bug until proven otherwise.
6. Point-in-time data only. Fundamentals from filing date. No current/restated aggregator data in backtests.
7. Paper and live use the same signal code.
8. If nothing beats the momentum fund benchmark after tax, the answer is the fund. That is a valid outcome.

---

## 6. Gates before real money

1. Integrity tests all pass (round 1: 6/7; paper/live parity pending until paper trading runs).
2. Chosen configuration passes section 5 in all three periods.
3. Paper trading for at least 3 months with signal parity confirmed (paper picks = backtest picks on the same dates).
4. Static IP registered with the broker; order size limits, kill switch, daily heartbeat alerts in place.
5. Explicit go-ahead from Bhushan before any live order. Start ₹1,00,000 maximum.

---

## 7. Known data gaps (could change conclusions)

- Universe is top 500 by turnover, not point-in-time Nifty 500; includes small caps funds can't hold.
- Results-growth signal has no usable history; promoter-trade history incomplete; ~950 deal days possibly truncated.
- Sector labels are today's. ASM/GSM and 5% bands only from 2026-11-27. Circuits inferred, not from band files.
- Delisted stocks exit at last close (optimistic). Tax at today's rates for all years.

---

## 8. Log

Add one entry per decision or test round. Newest first.

- 2026-12-01 — **SIP decided (section 0l):** 50/50 Motilal Oswal Nifty 500 + Nippon India Nifty 500 Momentum 50, ₹1 lakh
  a month on the 5th via Coin, from 5 Jan 2027. sipwatch upgraded to track several funds; a transactions-table key bug
  (same date/units/NAV in two funds collided) fixed with a migration.

- 2026-12-01 — Post-results drift (0k, trials 71-73): **all fail**, dropped. Small, unreliable 3-month drift after the
  best results; alone it lags Nifty 500 in 2 of 3 periods; as a priority inside `final` or as a 50/50 blend it lowers
  returns in every period. Trial count 73.

- 2026-12-01 — NSE research review: its #1 (plain 12-1 momentum, top 30) replicated as trials 69-70; neither beats `final`
  (the market switch is the difference in crashes; plain did better 2020-26). PEAD (its #2) is feasible with our filings
  data (62-94% coverage, exact timestamps) - candidate for the next pre-registered test, owner to decide. Trial count 70.

- 2026-12-01 — **Owner parks all intraday / scalping ideas** (0f-0i, incl. the ORB trial-67 lead): they need large
  capital, live data and fast execution. No 5-minute collection or intraday paper tracking on the Pi. Focus returns to
  the Pi paper model (momentum swing, section 0b) and the SIP.

- 2026-12-01 — Owner's strategy review (0i): RSI(2) pullback on the Nifty 50 fails (about 4% vs 11% a year). Opening-range
  breakout: 3 of 4 fail; **trial 67 (15-minute breakout, in-play Nifty 50 stocks) passes its pre-registered screen**
  but is market-direction dependent and from one 59-day rising stretch -> paper trading only. Trial count 68.

- 2026-12-01 — 10 "growing" Nifty 50 stocks at 12:15 (0h, trials 58-63): **all fail**, dropped. Selection lifts the
  average trade only from −₹151 to about −₹110. The ₹5 lakh never-sell portfolio with "strong today" made a median
  +₹6,777 vs +₹38,159 for holding the same stocks. News rule pending an announcement-history fetch.

- 2026-12-01 — ₹5 lakh, 5 daily scalps, never sell at a loss (0g, trial 57, run on the 60-day 5-minute set at the owner's
  request): **fail**, dropped. Lost from 57 of 58 start days in a rising market; stuck gap-down stocks outweigh capped wins.

- 2026-12-01 — Owner's follow-up to 0f: hold the midday misses until they reach the target (descriptive look on the
  same 59 days, NOT pre-registered; counted as trials 55-56). 96% of misses recovered (62% next day), but a held trade
  pays delivery charges (~₹238 per ₹1 lakh), so a recovery to +0.1% / +0.2% still nets −₹178 / −₹78, and the 4% still
  stuck (median −5%) cost more than all wins: −₹84 / −₹62 per trade, with ₹0.6-1.1 crore locked on an average day.
  Dropped. Trial count 56.

- 2026-12-01 — Midday Nifty 50 scalps, 5-minute bars (0f, trials 43-54): **all fail**, dropped. 77% win rate at a 0.1%
  target, still −₹137 per ₹1 lakh trade; stops, red-open and down-day filters did not help. Trial count 54.

- 2026-12-01 — Residual momentum (trial 41) and breadth gate (trial 42), section 0e: **both fail**, dropped. Each beats
  `final` in one period only (41 in P2, 42 in P3). Owner's "skip recent jumpers" idea not pre-registered: the momentum
  score already skips the last month, and Q12 (entry timing) covered the close cousin. Trial count 42.

- 2026-12-01 — Buy after a one-day jump of 5%+ (0d, trials 38-40): **fail**, dropped. Jumpers give back part of the
  jump within days and lose to random stocks from the same universe in every period; short holds are eaten by charges.
  Trial count 40. Residual momentum and the breadth gate were proposed but are NOT pre-registered (owner has not approved).

- 2026-11-30 — Inverse-volatility sizing (0c, trial 37): **fail**, dropped. Near-identical returns, falls 0.5-1.9 pts
  smaller vs the 4 required. Other outside-review ideas declined by the owner (F&O-ban exit, faster crash exit, 200-day
  buffer) or already tested (15-20 stocks, liquidity floor, entry timing, survivorship, tax). Trial count 37.

- 2026-11-29 — **Paper bot back on, observation only** (section 0b). New flag `trading.paper_observation: true`; execution
  stays locked (`trading.enabled: false`). Success rule pre-registered: 12-month review after the 2027-11-30 decision vs a
  50/50 Nifty 500 / Momentum 50 benchmark, after tax. No new trial; the count stays at 36.

- 2026-11-29 — SIP tooling and research.
  - `sipwatch/` is live on the Pi: daily heartbeat, Saturday summary, disk check every 15 minutes.
    It never sends a market-driven sell, exit or pause message; a guard and tests enforce this.
  - FUND_SELECTION.md: 7 index funds + 2 ETFs, numbers sourced from AMFI and the AMCs.
    - Two candidates for the owner: Motilal Oswal (3-year record, best tracking difference, ₹3,126 cr) and Axis (lowest TER, 0.17%).
    - Kotak and UTI show TER anomalies in AMFI's data.
  - AUDIT/index_comparison: Nifty 500 vs 29 size, factor and sector indices, gross.
    - No index reaches the 80% gate against Nifty 500. Best: Momentum 50 at 62%; median 10%.
    - Recorded so that a "switch to the best past index" idea starts at 29 trials.

- 2026-11-29 — **Trading project closed** (section 0). Gate 31% < 80%. Decision: monthly SIP into a Nifty 500 index
  fund. `trading.enabled: false`; Pi paper/exec timers and the listener disabled. Tag `trading-closed-2026-11`.
  Q12 split not adopted (margin within the noise band), recorded as a deviation; future rules require beating by more
  than the noise band. Q13 cancelled. A pre-registered reopening rule is in section 0.

- 2026-11-29 — Edge probability (AUDIT/edge_probability/RESULTS_EDGE.md). **Gate number 31%**. Final configuration
  vs Momentum 50 fund after tax, monthly: excess +3.6 pts/yr, tracking error 21.5%, IR 0.17. Block bootstrap
  P(excess > 0) 76%. Deflated Sharpe with 36 trials 31% (26% / 21% with N = 72 / 144). Skeptical prior N(0, 2 pts):
  posterior +0.5 ± 1.9 pts, P > 0 61%, P > 1 pt 39%. P(ahead of the fund) after 1 / 3 / 5 / 10 years: 51 / 52 / 52 / 53%.

- 2026-11-29 — Round 3 Q9 + Q10 (round 3 complete). Q9: no fundamental filter testable. TTM-profit coverage is 0% in
  2006–07 and 61–77% in 2018–20, and equity is missing before 2022 (NSE removed 1,483 old pages; 2018–19 quarters
  without XBRL; 2018–21 XBRL has no balance sheet). Fixed my June-quarter date bug (1,304 filings re-downloaded).
  Q10 with fundamentals: RF/LightGBM/average IC ≈ 0.05 (t 2.0–2.7 vs shuffled), not significantly above the momentum
  score. Past-best portfolio 11.7 (2012) / 16.6 / 21.5 vs 30.3 / 20.9 / 23.1 → not adopted; earnings-yield missingness
  flagged (t −2.6). Report rewritten to 2 pages (details in RESULTS_R3_DETAILS.md). Pi: USB disk dropped out
  28 Nov (data image went read-only), fsck by owner, no data lost; paper bot + dry-run exec installed and running.

- 2026-11-29 — Round 3 Q15. (A) "+5% before −5%" on the momentum shortlist: p = 50–57% in every period, group and
  filter (best rule min 53.7%; rule needs 75%) -> no +5/−5 portfolio. Expected return per trade after 0.5% costs
  ≈ 0–1%. (B) Trailing stops instead of the rank exit (20/30/40%): none beats the final configuration in all of
  P1–P3 (40% trail: 10.3/10.0/33.5%; its P3 is CUPID + two long holds) -> not adopted. Per-position returns of the
  final config: median ~0%, top 5% of positions = 125% of full-period profit.

- 2026-11-29 — Execution module built (trader/execution.py), DRY-RUN only: Kite Personal API, limit CNC orders
  (close ±0.5%), ≤ 12 orders/day, ≤ ₹15,000/order, buys ≤ cash, idempotent tags, retries, daily reconciliation
  (mismatch halts), Telegram approval and /stop, heartbeat. Live mode locked (config + .env phrase). Static IP not
  set up; options in docs/EXECUTION.md. Runs in dry-run each month-end next to the paper book.
- 2026-11-29 — Round 3 Q11 (SIP + 200-day switch): keep the plain SIP. Full switch costs 5–6.5 pts/yr in P2/P3;
  pause-only cuts the P1 drawdown by only 7 pts (rule needs 15). Q12 (entry timing): none adopted; the half-limit
  split passes the Q12 rule but fails the 1-day-delay check and does not improve the average entry price.

- 2026-11-29 — Audit round 3 (part 1). Final config robust to costs ×2 (15.5/19.9/22.3%), slippage ×2, 1-day delay;
  99th–100th percentile vs 1,000 random portfolios with the same exit. Hold rank 30/50 below the fund in P2. Round-2
  selection re-run on P1+P2 picks the same rule by 0.006 pts (runner-up: 16.2% in P3). No-stop risk: 2 positions
  lost > 60%; −30% safety net lost in every period (rejected). Q10 dev run found a survivorship leak in sector
  features (dropped). Paper bot switched to final config + 2 shadows (shared audit code; simulated parity 18/18).
  Q9 and Q10 pending the filing download.

- 2026-11-29 — Audit round 2 (Q1–Q8). Final config: 10 positions, rank-only exit, switch 2%. After tax
  16.0/20.9/23.1% (P1/P2/P3) vs Momentum 50 fund 12.9/18.1/18.9%; max DD −42/−35/−35%; 8–12%/yr without top-5
  positions. Chosen after seeing data from ~25 variants: hypothesis for paper trading only. Q9 pending; Q10 not in the
  round 2 prompt (moved to round 3); robustness on final config not yet run. No engine bugs; NSE results API change (2025) and XBRL
  "OneD" context handled.
- 2026-11-29 — Audit round 1 complete. Verdict: strategy B fails 5 of 8 criteria. Stage 2 and rule C dropped.
  Six bugs fixed (false dividends, F&O 2-digit years, deals API 70-row cap, concentration check ignoring open
  positions, two minor). Base A kept for paper and round 2. Old ML app retired. Round 2 prompt issued (Q1–Q10).
