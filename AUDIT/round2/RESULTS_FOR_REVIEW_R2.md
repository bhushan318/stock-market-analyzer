# Results for review, round 2: variants of portfolio A

Run 2026-11-29 · data to 2026-11-26 · ₹1 lakh fresh start in each period · after charges, after tax (FIFO by
financial year, set-off and carry-forward as in round 1) · **P1** 2006-04→2012-12, **P2** 2013→2019, **P3** 2020→2026-11
(P3 overlaps round 1's out-of-sample period, which has been seen) · "better" = beats its baseline after tax in all
of P1, P2 and P3. Universe = top 500 by turnover (a proxy, not the real Nifty 500), today's sector labels.
**Q9 (fundamentals) completed 2026-11-29: not testable.** No filter reached the pre-registered 80% coverage in every year of
any period, so the final configuration below is unchanged.

## 1. Verdict

Base A's concentration is **not unusual for a 5-stock portfolio under these rules**. Remove the 5 most
profitable positions and A falls to about 0% a year in every period. Random 5-stock portfolios fall further, to −2% to −4%,
and their profits are even more concentrated. The pre-registered rules pick **10 positions**: it has the highest
worst-period CAGR (13.9%), against 9.3% for 5 positions. Only one other variant beat its baseline in all three
periods: **dropping the −15% stop** (rank exit only). The weight cap, a smaller universe, the sector filter, the ATR and
trend exits, and changes to the switch buffer all failed in at least one period. The combined configuration, chosen
*after* seeing the data, is 10 positions with no stop. It makes 16.0% / 20.9% / 23.1% after tax against 12.9% / 18.1% / 18.9% for the
Momentum 50 fund, with drawdowns of −42% / −35% / −35%, and it still makes 8–12% a year without its 5 best positions.
That is the first result in this audit that looks like a broad effect rather than a few lucky trades. But it was
selected from about 25 variants on the same data, about half of the stop-removal gain also shows up in random
portfolios, and almost all profit comes from stocks outside the top 200 by turnover. **Treat it as a hypothesis for
paper trading, not as a validated system.**

## 2. Tables per question (CAGR after tax / max drawdown)

| Q | Variant | P1 | P2 | P3 | Full |
|---|---|---|---|---|---|
| 1 | Base A (5): CAGR → without top-5 positions | 9.3% → 0.1% | 14.2% → −1.3% | 25.5% → −0.7% | 17.8% → 8.4% |
| 1 | Random median, 1,000 runs: same | 6.3% → −1.7% | 6.5% → −4.2% | 6.8% → −2.5% | 6.8% → 2.4% |
| 1 | Top-10 share of net profit: A / random median | 192% / 244% | 187% / 246% | 145% / 225% | 120% / 164% |
| 2 | 5 positions | 9.3 / −43 | 14.2 / −34 | 25.5 / −45 | 17.8 / −43 |
| 2 | 8 | 13.1 / −43 | 14.8 / −31 | 12.9 / −48 | 14.6 / −49 |
| 2 | **10 (best: highest minimum)** | 13.9 / −39 | 19.1 / −31 | 17.2 / −41 | 17.4 / −41 |
| 2 | 15 | 10.0 / −38 | 18.6 / −31 | 15.6 / −31 | 15.3 / −39 |
| 2 | 20 ⚑ fixed charges 0.32% per round trip | 10.8 / −36 | 14.8 / −30 | 14.2 / −28 | 14.6 / −39 |
| 3 | 5, trim > 30% (vs no cap above) | 9.6 / −43 | 16.5 / −33 | 16.5 / −46 | 15.2 / −44 |
| 3 | 10, trim > 30% | 13.9 / −39 | 19.1 / −31 | 12.6 / −41 | 16.3 / −41 |
| 4 | Top 300 (base A = top 500, above) | 11.7 / −43 | 15.9 / −34 | 23.1 / −35 | 18.1 / −43 |
| 4 | Top 200 | 11.3 / −42 | 14.6 / −36 | 12.3 / −46 | 11.8 / −50 |
| 5 | (10 positions) i base: rank + −15% stop | 13.9 / −39 | 19.1 / −31 | 17.2 / −41 | 17.4 / −41 |
| 5 | **ii rank exit only** | 16.0 / −42 | 20.9 / −35 | 23.1 / −35 | 20.6 / −42 |
| 5 | iii rank + 2.5×ATR(20) stop | 15.9 / −36 | 20.0 / −29 | 16.2 / −40 | 18.5 / −39 |
| 5 | iv rank + weekly close < 100-day avg | 16.2 / −34 | 13.3 / −34 | 19.7 / −35 | 17.5 / −36 |
| 5 | Random median, i / ii / iii / iv | 6.5/8.4/6.9/9.2 | 6.2/7.0/6.0/5.5 | 7.3/9.4/6.8/9.6 | 7.3/8.8/6.8/8.7 |
| 6 | Sector index > 50-day avg (vs base A) | 9.3 / −40 | 15.4 / −39 | 21.5 / −54 | 17.2 / −54 |
| 7 | (10 positions) switch 2% (base) · switch-offs | 13.9 / −39 · 7 | 19.1 / −31 · 9 | 17.2 / −41 · 8 | 17.4 / −41 · 24 |
| 7 | No switch | 6.9 / −56 | 16.2 / −41 | 24.3 / −33 | 15.7 / −56 |
| 7 | Buffer 0% · switch-offs | 12.6 / −38 · 19 | 18.2 / −31 · 28 | 21.0 / −32 · 19 | 17.6 / −38 · 66 |
| 7 | Buffer 4% · switch-offs | 13.8 / −39 · 4 | 19.3 / −31 · 4 | 14.2 / −42 · 6 | 15.8 / −41 · 14 |
| 8 | a 100% Momentum 50 fund | 12.9 / −70 | 18.1 / −23 | 18.9 / −37 | 16.5 / −70 |
| 8 | b 100% DIY (10 positions) | 13.9 / −39 | 19.1 / −31 | 17.2 / −41 | 17.4 / −41 |
| 8 | c 50% Momentum fund + 50% DIY | 12.5 / −57 | 18.5 / −26 | 17.4 / −28 | 16.9 / −57 |
| 8 | d 75% Nifty 500 fund + 25% DIY | 8.6 / −57 | 13.1 / −20 | 14.1 / −31 | 13.1 / −57 |
| 9 | Fundamental filters (a–d) | not run: coverage < 80% | not run | not run | not run |

Notes:
- **Q1.** A loses 9–26 points a year without its top 5 positions; the random median loses 8–11. A's larger
  loss in P3 is CUPID. Profit share above 100% means the losers net against the winners. The Momentum 50 index comparison was
  **not possible**: its historical constituents and weights are not freely published.
- **Q2.** The best−worst spread over 12 start months is 2–10 points a year (5 positions: up to 9.7 in P1; 10 positions: 4.5–6.4).
  Charges for the full period are ₹84k–₹1.3 lakh. Worst calendar years: 2008 (−28% to −37%), 2022 (5–10 positions).
- **Q3.** Trades and tax: 5 positions made 11 trims in the full period, 10 positions made 1. Extra tax was +₹106 / +₹12.8k / −₹19.9k in P1–P3 for 5 positions.
  Trims sold winners early, CUPID most of all: the single P3 trim at 10 positions cost 4.6 points a year.
- **Q4.** Stocks **outside the top 200** at their buy date supplied 17% / 86% / 109% / 103% of base A's profit
  (P1 / P2 / P3 / full). That is 142 of 275 positions in the full period.
- **Q5.** Dropping the stop helped A by +2.1 / +1.8 / +5.9 points, but it also raised the random median by +1.9 / +0.8 / +2.1.
  A's lead over random rose by only 0.3 / 1.0 / 3.8 points. So much of the gain is an exit effect, not better selection.
- **Q6.** Point-in-time sector labels are unavailable, so the filter ran only with today's labels. Stocks with no label (79% of
  symbols ever seen, mostly delisted or small) are not filtered.
- **Q7.** Without the switch, 2008 does the damage (P1 6.9%, −56%). A 0% buffer gives the lowest P3 drawdown but loses
  in P1/P2. The switch was off 26–37% of days.
- **Q8.** DIY beat the fund in P1 and P2 and lost in P3. 50/50 roughly halves the P3 drawdown. Option d is
  lowest because 75% of it is the Nifty 500 fund, whose TRI fell 64% from the Jan 2008 peak to the Mar 2009 trough
  (this note said "57%" before; 57% is the drawdown of mix d, not of the fund).
- **Q9.** Coverage of a stock's inputs within the universe each year (`q9_coverage.csv`):
  - Trailing-12-month profit, filters a and c: 0% in 2006–07, 46–74% in 2008–11, 82–89% in 2012–17, 61–77% in 2018–20, 76–93% from 2021.
  - Equity, filters b and d: 0% before 2022.
  - Gaps that cannot be filled: NSE no longer serves 1,483 old results pages (3.6%). For about 1 quarter in 6 in 2018–19 it lists a
    filing but gives no XBRL file. The 2018–21 XBRL results carry no balance sheet (it was filed as a PDF).
  - So **none of a–d can be tested on free NSE data under the pre-registered rule**, and nothing was run after seeing the coverage.
  - The baseline in `q9_fundamentals.csv` reproduces Q2 exactly (10 positions 13.9 / 19.1 / 17.2 / 17.4).

## 3. Final combined configuration (chosen after seeing the data)

10 positions, shortlist 25, sell when momentum rank > 40, **no price stop**, vetoes, market switch 2%, monthly.
Everything else is base A. Q9 added nothing (not testable).

| | P1 | P2 | P3 | Full |
|---|---|---|---|---|
| Final: CAGR after tax / max DD | **16.0% / −42%** | **20.9% / −35%** | **23.1% / −35%** | **20.6% / −42%** |
| … worst calendar year · CAGR without top-5 positions | −28% · 11.7% | −9.5% · 12.0% | −15% · 8.1% | −28% · 15.7% |
| Base A (5 positions) | 9.3% / −43% | 14.2% / −34% | 25.5% / −45% | 17.8% / −43% |
| Momentum 50 fund (TRI − 0.5%), tax at redemption | 12.9% / −70% | 18.1% / −23% | 18.9% / −37% | 16.5% / −70% |

Stress-window returns, final vs base A:
- 2008: −27% vs −36%
- 2015-16: +2% vs −11%
- 2018: +1% vs −7%
- Feb–Mar 2020: −3% vs +2%
- Sep 2024–Apr 2025: −16% vs −15%

Charges for the full period are ₹1.86 lakh. There were no suspect >20% portfolio days. The top-10 trades are checked for bad ticks: RECLTD's
34% move is the real June-2024 election swing. CUPID is still open: ₹24 lakh of the ₹52 lakh full-period profit, and 53% of the portfolio at its peak.

## 4. New bugs found

- **No engine or strategy bugs.** Base A reproduces round 1 exactly (17.82% full period, 272 trades). New engine
  options (partial trims with pro-rata cost basis, ATR stop, trend exit) have unit tests, and all 72 tests pass.
- **Data: NSE moved quarterly results to the "integrated filing" API from 2025.** The old results API silently ends in
  Dec 2024, which would have shown 0% fundamental coverage for 2025–26. Both APIs are now fetched.
- **My bug: June-quarter start dates in the integrated filings.** I computed 30 Jun − 3 months + 1 day = 31 Mar, while the files
  say 1 Apr, so 1,304 June-quarter filings (2025–26) parsed empty. Fixed (`quarter_start`, tested); those filings were re-downloaded.
  Profit coverage for 2025–26 rose from 63–71% to 96–97%.
- **Data: NSE XBRL files (2018) reference a context ("OneD") that the file never defines.** A strict parser returns
  nothing. Handled with NSE's naming convention (OneD = this quarter, OneI = its end) and tested.

## 5. Three strongest reasons to doubt these results

1. **Chosen after seeing the data.** Of about 25 variants, one exit rule passed the "all three periods" test. P3 had already
   been seen in round 1. The P2 margin is small (+1.8 points), and random portfolios gain about half as much from the same exit change.
   Expect the live edge over the fund to be smaller than the backtest's 2–4 points a year.
2. **The profit sits where the data are weakest.** About all of the profit comes from stocks outside the top 200 by turnover. That is where the liquidity-proxy
   universe differs most from the real Nifty 500, where circuits are only inferred, and where costs rise fastest at larger capital.
   So the Momentum 50 comparison is not like-for-like.
3. **One stock still matters a lot, and there is no paper record.** CUPID is 47% of full-period profit. This configuration has never
   been paper-traded, so paper/live parity, the integrity test that failed in round 1, still cannot be checked.

Assumptions:
- The Nifty 500 index fund's expense is 0.2% a year.
- In the hybrids, the fund part gets no ₹1.25 lakh LTCG exemption. This is conservative, worth at most ₹15.6k.
- Trimmed cash waits as cash at 6.5% until the next buy.
- The worst calendar year uses pre-tax equity, and partial years at period edges count.
- "Without top-5" removes those positions' profit net of 20% tax without re-compounding, as in round 1.

Files: `results/` (q1–q8, final CSVs, random distributions, choices.json), `charts/`, `logs/`.
