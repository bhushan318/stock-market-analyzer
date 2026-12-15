# 01 — Integrity tests

Run on 2026-11-28 23:49. Data: 2005-01-03 -> 2026-11-26, 2343 symbols.

| # | test | result |
|---|---|---|
| 1 | Look-ahead | PASS |
| 2 | Survivorship | PASS |
| 3 | Corporate actions | PASS |
| 4 | Scoring sanity vs Nifty200 Momentum 30 | PASS |
| 5 | Synthetic engine / costs / tax | PASS |
| 6 | Determinism | PASS |
| 7 | Paper/live parity | FAIL |

## 1. Look-ahead — PASS

**(a) Truncation.** For 10 random decision dates the inputs were rebuilt from data cut at that date (`derive(end=d)`) and every stage-1/2/3 signal compared with the full-data run.

| decision date | result | latest price row used | latest F&O row | latest veto announcement used (timestamp) |
|---|---|---|---|---|
| 2007-02-28 | PASS | 2007-02-28 | 2007-02-28 | None |
| 2010-08-31 | PASS | 2010-08-31 | 2010-08-31 | 2010-08-05 12:46:00 |
| 2012-04-30 | PASS | 2012-04-30 | 2012-04-30 | 2012-04-16 11:19:00 |
| 2017-10-31 | PASS | 2017-10-31 | 2017-10-31 | 2017-10-31 19:33:00 |
| 2018-08-31 | PASS | 2018-08-31 | 2018-08-31 | 2018-08-30 12:40:00 |
| 2019-11-29 | PASS | 2019-11-29 | 2019-11-29 | 2019-11-29 15:01:00 |
| 2021-11-30 | PASS | 2021-11-30 | 2021-11-30 | 2021-11-30 18:01:55 |
| 2023-02-28 | PASS | 2023-02-28 | 2023-02-28 | 2023-02-27 16:42:26 |
| 2024-03-28 | PASS | 2024-03-28 | 2024-03-28 | 2024-03-27 17:36:55 |
| 2024-12-31 | PASS | 2024-12-31 | 2024-12-31 | 2024-12-31 19:30:44 |

**(b) Shift.** With deals, promoter and veto announcements, F&O ban, delivery % and F&O OI all moved one session later, the top-5 buy list of B changes on 87 of 250 decision dates (35%). Changes are expected (the evidence points use the latest day's delivery % and OI, and events arriving in the final session move out of the window); a large share would mean the strategy leans on same-day data. Price-based momentum is not shifted (prices of day d are known at 20:00 on d).

## 2. Survivorship — PASS

Stocks that were in the backtest universe at some date since 2006-04-01: **1304**. Of these, **238** stopped trading before the end of the data (delisted, merged or suspended), and **815** are not in today's Nifty 500. Examples of delisted names: 3IINFOTECH, ABGSHIP, ABIRLANUVO, ACLGATI, ADHUNIK, ADVANTA, AFTEK, AIFL, ALBK, ALOKTEXT, AMAR, AMTEKAUTO, ANDHRABANK, ANSALAPI, AQUA.

## 3. Corporate actions — PASS

| stock | ex-date | NSE corporate action | expected factor | detected factor | raw close ratio | adjusted return | result |
|---|---|---|---|---|---|---|---|
| RELIANCE | 2024-10-28 | Bonus 1:1 | 0.500 | 0.500 | 0.502 | +0.49% | PASS |
| INFY | 2018-09-04 | Bonus 1:1 | 0.500 | 0.500 | 0.514 | +2.79% | PASS |
| TCS | 2018-05-31 | Bonus 1:1 /Dividend- Rs 29 Per Share | 0.500 | 0.500 | 0.495 | -0.91% | PASS |
| HDFCBANK | 2019-09-19 | Face Value Split (Sub-Division) - From Rs 2 Per Share To Rs  | 0.500 | 0.500 | 0.503 | +0.66% | PASS |
| ITC | 2016-07-01 | Bonus 1:2 | 0.667 | 0.667 | 0.685 | +2.75% | PASS |

Coverage: of 1183 NSE split/bonus actions for symbols in the panel, 1092 (92%) were detected by the opening-gap method on the ex-date (misses are mostly stocks that did not trade that day, small bonuses below the 22% detection threshold, or actions on stocks outside the liquid set).

## 4. Scoring sanity vs Nifty200 Momentum 30 — PASS

Official Nifty200 Momentum 30 list = latest semi-annual rebalance (fetched 2026-11-28; NSE's data cut-off for the June rebalance is the end of May). Our score on today's Nifty 200 members:

| data cut-off | session used | overlap, our 12-1 & 6-1 (brief) | overlap, 12 & 6 months without skip (NSE style) |
|---|---|---|---|
| 2026-05-29 | 2026-05-29 | 21/30 | 25/30 |
| 2026-04-30 | 2026-04-30 | 16/30 | 21/30 |
| 2026-06-30 | 2026-06-30 | 24/30 | 21/30 |

0 Nifty 200 members are not in our panel (recent listings). Differences expected: NSE uses today's free-float caps for eligibility, 6/12-month returns without skipping the last month, caps weights, and requires a stock to be in the Nifty 200 on the cut-off date (we use today's members).

## 5. Synthetic engine / costs / tax — PASS

```
....................                                                     [100%]
20 passed in 1.12s

```

## 6. Determinism — PASS

B out-of-sample run twice: identical equity (1958 days) and trades (114). Random portfolio with the same seed twice: identical. -> PASS

## 7. Paper/live parity — FAIL

The paper-trading job on the Pi (`trader/paper.py`) runs a different, weekly momentum strategy (Gate 1 'combo' rank, top 5, sell below rank 50) and has made one decision (2026-11-27). The strategy in the brief has never been paper-traded, so there are no paper decisions to reproduce and no shared code path to check. **FAIL (cannot be satisfied with what exists).** To fix: the paper job must call `trader.audit.signals.compute` + `make_plan` on the Pi's data, and this test then re-runs the backtest for the last 4 paper decision dates.

## Data completeness (not a pass/fail test)

- deals_bulk_daily: 5715 days fetched, 1062 days returned exactly 70 rows (possibly truncated), 0 errors
- deals_block_daily: 5715 days fetched, 19 days returned exactly 70 rows (possibly truncated), 0 errors
- deliv: missing 212, ok 3700
- ban: missing 794, ok 4661
- ann: ok 2303
- ca: ok 87
- delivery % available for universe stocks, by year: 2005: 100%, 2006: 100%, 2007: 100%, 2008: 100%, 2009: 100%, 2010: 100%, 2011: 100%, 2012: 100%, 2013: 100%, 2014: 100%, 2015: 100%, 2016: 100%, 2017: 100%, 2018: 100%, 2019: 100%, 2020: 100%, 2021: 98%, 2022: 99%, 2023: 100%, 2024: 99%, 2025: 100%, 2026: 99%
- average number of universe stocks with F&O, by year: 2005: 48, 2006: 89, 2007: 138, 2008: 141, 2009: 136, 2010: 172, 2011: 164, 2012: 148, 2013: 123, 2014: 128, 2015: 144, 2016: 160, 2017: 190, 2018: 191, 2019: 162, 2020: 129, 2021: 159, 2022: 192, 2023: 184, 2024: 182, 2025: 213, 2026: 205
- announcements loaded: 1,611,824; veto events matched for universe symbols: 2,414; promoter-buy announcements: 1,865; buy-deal stock-days: 42,886
- dividends rejected as implausible: 80 (AUDIT/results/dividends_rejected.csv)
- inferred circuit days in the panel: upper 46,802, lower 37,812