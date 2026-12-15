# 02 — Bugs found

Each bug: where, what it did, how it was found, effect on results (before → after the fix).
"Audit code" bugs are in the new engine written for this audit; "existing code" bugs are in the
repository's earlier modules.

## 1. Bogus dividends credited as cash (audit code, data handling) — FIXED

- **Found by:** the "too good to be true" rule. A dry run on partial data gave B with weekly
  rebalancing **+62.4% a year after tax** out-of-sample. The equity curve jumped **16x on one day,
  2020-12-23**, with no trade behind it.
- **Cause:** NSE's corporate-action record for AURUM on 2020-12-23 reads "Interim Dividend - Rs 974
  Per Share" on a Rs 12 stock (a data error). The engine credited it: about Rs 15 lakh of cash
  from nothing. A scan for dividends above 25% of the share price found two more problems:
  - my parser read "Rs.0125" (GENESYS 2019) as Rs 125 instead of Rs 0.125;
  - giant special dividends (e.g. STAR Rs 500 in 2013) gap the price down so far that the
    split detector treats the ex-date as a split and adjusts history. Crediting the dividend
    too counts it twice.
- **Fix:** a leading zero means a decimal. A dividend is credited only if it is below the
  previous close and, when at least 10% of the price, the ex-date open actually fell by at least
  half of it. No cash is credited on a day already adjusted as a split. Rejected dividends are
  listed in `AUDIT/results/dividends_rejected.csv`. Test: `tests/test_audit_rules.py::test_dividend_sanity`.
- **Effect:** weekly-rebalance B, out-of-sample, after tax (partial data): +62.4% before the fix
  → see the final robustness table after the fix. The monthly A/B/C runs did not hold AURUM, but
  every run is re-done after the fix.

## 2. F&O bhavcopy dates with 2-digit years crash the parser (existing code, `trader/fno.py`) — FIXED

- Some 2012 F&O files write dates as "14-May-12". `parse_contracts` used only `%d-%b-%Y` and the
  history download stopped at 2012-05-14. Fixed with a fallback to `%d-%b-%y`; test
  `test_fno_two_digit_year`. Effect: no F&O data after 2012-05 until fixed (signal c would have
  been 0 for most of the in-sample period).

## 3. Price filter on split-adjusted prices (existing code, `trader/pit.py:liquid_universe`) — NOT FIXED (outside the audited strategy)

- `liquid_universe(min_price=10)` compares the split-adjusted close with Rs 10. After a later
  split, a stock's old adjusted prices are lower than what traded, so some stocks are wrongly
  dropped from past universes. Effect on earlier studies (Results 7–18): small (only stocks with
  large later splits that traded near Rs 10–50). The audit engine uses the raw price (close / split
  multiplier) for its Rs 50 filter, so it is not affected. Left unfixed so earlier results stay
  reproducible; flagged in PROGRESS.md.

## 4. `fno.fetch` crashes at the end (existing code, `trader/fno.py`) — FIXED

- A local variable `status` shadowed the module's `status()` function, so every completed
  download ended with `TypeError: 'str' object is not callable` (data was already saved). Renamed.
  Effect on results: none (cosmetic), but it made a finished download look failed.

## 5. NSE deals API returns at most 70 rows per request (data source trap) — WORKED AROUND

- The historical bulk/block deals endpoint silently truncates to 70 rows. Every monthly window
  came back with exactly 70 rows (25,358 deals over 21 years instead of the real number), which
  would have starved signal (d). Re-fetched one trading day per request; days that still return
  exactly 70 rows are counted in AUDIT/01_integrity_tests.md as possibly truncated.

## 6. Profit-concentration checks ignored open positions (audit code, metrics) — FIXED

- **Found by:** 2026 alone gave A +117%, B +93% and C +90% while the Nifty 500 made +2%; about
  half of all profit came from that one year. Tracing it: A bought CUPID on 2025-09-01 at Rs 173
  and still held it at the end of the data. CUPID went ~10.7x (bonus-adjusted; the price data is
  continuous and its 4:1 bonus on 2026-03-09 is correctly adjusted) and became ~76% of
  portfolio A. The profit is real given the data, but the "share of profit from the top 10
  trades" and "CAGR without the top 5 trades" checks counted only *closed* trades, so they missed
  the single biggest winner.
- **Fix:** open positions count at their liquidation value (after sell charges) in both checks;
  new metrics `max_position_weight`, `largest_position_at_end` and `open_positions_pnl_inr`.
- **Effect (before → after):** "without top 5 trades", out-of-sample after tax: A 19.5% and B 12.7%
  before the fix → see `AUDIT/results/robustness.csv` after the fix. The equity curves and CAGRs
  themselves were always correct (open positions were always marked to market).
