# 00 — Inventory (written before any audit run, 2026-11-28)

Scope: the strategy specified in the audit brief (momentum shortlist → evidence score → veto →
top 5 monthly) is **new**. None of the existing modules implements it. The existing code is a set
of research studies (weekly momentum "combo" rotation, popular swing rules, ETF dips) plus the
NSE collectors and a paper-trading job. The audit therefore builds a new engine
(`trader/audit/`), reusing only the data loaders and the charge formulas, and tests those.

## 1. Modules (trader/, 6,186 lines)

| Module | What it does | Used by the audit? |
|---|---|---|
| `nse.py` | HTTP client for NSE (cookie warm-up, retries, ~1 req/s), bhavcopy/deals/RSS parsers | yes (fetchers) |
| `collect.py`, `store.py`, `extra.py`, `hourly.py` | Pi collectors → `data/market.db` (bhavcopy 2020→, deals, FII/DII, announcements RSS, F&O summary, filings, levers, news, hourly bars) | data only |
| `history.py` | old-format bhavcopy 2005-2019 → `data/history.db` | data only |
| `pit.py` | point-in-time panel: symbol renames, split/bonus adjustment **inferred from opening gaps**, liquid top-500 by turnover | yes, audited (tests 2, 3) |
| `costs.py` | Zerodha delivery charges (STT, stamp, exchange, SEBI, GST, DP) | yes, audited (test 5) |
| `momentum_pit.py`, `momentum_study.py` | weekly "combo" momentum rotation + simulator (the strategy now on paper) | no (different strategy) |
| `strategies.py`, `capital_study.py` | daily engine for Minervini, Supertrend, … and multi-strategy pools | no |
| `paper.py` | paper-trading job on the Pi (weekly combo momentum, 75/25 with index fund) | parity check only (test 7) |
| `fno.py` | F&O bhavcopy (old + UDiFF) → per-underlying OI/volume totals, `data/fno.db` | yes (signal c) |
| `news.py`, `news_baseline.py` | NSE announcement history for a 50-stock shortlist (2019-26) | no (superseded by full announcement fetch) |
| other `*_study.py`, `backtest.py`, `model.py`, `features.py` | earlier studies (ETF, ML model, exits, overnight, …) | no |

## 2. Data on disk

| Store | Content | Range |
|---|---|---|
| `data/history.db` eq_daily | NSE CM bhavcopy, all EQ/BE symbols, OHLC, volume, turnover; **no delivery %** | 2005-01-03 → 2019-12-31, 3,700 sessions |
| `data/market.db` eq_daily | NSE full bhavcopy incl. delivery % | 2020-01-01 → 2026-11-26 |
| `data/market.db` deals, announcements, fii_dii | collected live only | Nov 2026 |
| `data/fno.db` | F&O per-underlying totals | **only Jan–Feb 2008** (history fetch was stopped) |
| `data/news.db` | announcements for 50 symbols | 2019-2026 |
| Yahoo cache | Nifty 500 price index (^CRSLDX) etc. | price index only, no TRI |

## 3. Universe — point-in-time?

**Not the real Nifty 500.** `pit.liquid_universe` = top 500 by 126-day median turnover each day,
price ≥ ₹10. It *is* point-in-time and includes stocks later delisted (they are in the bhavcopy),
but historical Nifty 500 constituent lists are not freely available (NSE publishes only the
current list and change press releases as PDFs). **Gap: substitute = liquidity proxy, stated in
every result.** The brief's extra filters (60-day median value ≥ ₹5 cr, price ≥ ₹50) are applied on top.

## 4. Price adjustment

- Splits/bonuses: detected from the open vs previous close gap (`pit.split_events`), not from a
  corporate-action file. Risk: misses or false detections. **Audit adds**: NSE corporate-actions
  history (available via API back to 2008+) to verify (test 3) and to add dividends.
- Dividends: **not adjusted** today → price-return only, while the benchmarks are TRI. The audit
  adds dividend cash from the corporate-actions history (paid on the ex-date to holders).

## 5. Fills, charges, taxes (existing code)

- Fills at next open ± 0.05% slippage (brief: 0.15%, config). Whole shares, cash kept.
- Charges: STT 0.1% both sides, stamp 0.015% buy, exchange 0.00297%, SEBI, GST 18%, DP ₹15.93 per
  sell. Brokerage 0 (Zerodha delivery). Matches the brief.
- **No circuit-limit handling, no tax simulation, no idle-cash yield** in existing engines.
  The audit engine adds all three. Circuit data: NSE price bands are published only for the current
  day (`sec_list.csv`), so a historical circuit is **inferred**: day's high = low (no two-way
  trade) and |move| ≥ 1.9% (the smallest band, 2%). Stated as an approximation.

## 6. Tests existing

46 pytest tests (collectors/parsers 13, old engine 8, momentum 14, paper 4, strategies 2,
capital 5). None covers look-ahead across dates, survivorship counts, corporate-action
continuity against a reference, determinism, or paper/backtest parity → all built in the audit.

## 7. Data the brief needs vs what exists or can be fetched (probed 2026-11-28)

| Need | Status | Source / substitute |
|---|---|---|
| PIT Nifty 500 constituents | **UNAVAILABLE** | liquid-top-500 proxy (above) |
| OHLC 2006→ | have | bhavcopy |
| Delivery % 2006-2019 | fetchable | NSE `MTO_DDMMYYYY.DAT` archives (probed OK for 2006, 2015) |
| F&O OI 2006→ | fetchable | NSE F&O bhavcopy (old + UDiFF); resume `fno.py` |
| F&O ban list | fetchable | `fo_secban_DDMMYYYY.csv` (probed OK 2012, 2018) |
| Quarterly revenue/profit with filing date | **list fetchable, numbers not practically** | NSE results API gives filing dates back to 2012, but numbers sit in per-filing HTML/XBRL pages (~70k pages, old formats vary). **Signal (a) excluded from the backtest**; can be paper-tested going forward. |
| Promoter buying | partial | announcements history (all companies, 2010→, by date range) — SEBI SAST/insider disclosure *titles* do not say buy vs sell; NSE insider (PIT) API returns empty for history. Substitute: bulk/block **buy** deals only, plus SAST "acquisition" wording where present. |
| Bulk/block deals | fetchable | `api/historicalOR/bulk-block-short-deals` (probed OK 2015) |
| Sector index | partial | official sector indices exist but do not map cleanly to every industry and have different start dates. Substitute: equal-weight industry index from our own panel, industry = **today's** NSE industry label (point-in-time sector history unavailable); stocks without a label (delisted, not in today's lists) have no sector → signal (e) = 0, no sector cap. |
| Vetoes: SEBI order, auditor resignation, fraud, pledge increase | partial | keyword rules on announcement history 2010→ (pre-2010 none). Pledge: "creation/invocation of pledge" wording. Precision unknown — reported. |
| ASM/GSM lists | **current only** | applies from 2026-11-27; no effect on the backtest |
| 5% price band | **current only** | same |
| Nifty 500 TRI, Nifty500 Momentum 50 TRI | fetchable | niftyindices.com `BackPage/getTotalReturnIndexString` (1-year windows) |
| Nifty200 Momentum 30 constituents | current only | niftyindices constituent CSV (latest semi-annual rebalance) |
| Paper decision history | **1 decision date** (27-Nov-2026), different strategy | parity test can only check that one date for the existing weekly momentum code |

## 7b. What the downloads actually delivered (2026-11-28, after Step 0)

| Data | Result |
|---|---|
| Delivery % 2005-2019 (MTO files) | 3,700 sessions, 5.0 M rows; ~100% of universe stocks covered every year |
| F&O per-underlying OI | 5,302 sessions 2005-06 → 2026-11, 564 stock underlyings ever |
| F&O ban lists | 4,661 sessions with a file (from 2008; none published earlier) |
| Bulk + block deals | 209,818 deals 2005 → 2026, fetched one day per request because the API silently caps every response at 70 rows; ~950 days (mostly bulk deals 2023-26) still hit the cap → partly truncated |
| Announcements | 1,611,824 (2008 → 2026); 2,414 veto events and 1,865 promoter-buy announcements matched for universe stocks |
| Corporate actions | 42,350; used for dividends (80 implausible ones rejected) and to verify split detection (92% of NSE splits/bonuses detected) |
| Nifty 500 TRI, Nifty500 Momentum 50 TRI | daily 2005 → 2026 (Momentum 50 launched 2021 — earlier values are NSE's back-calculation) |

## 8. Gaps against the brief (summary)

1. Universe is a liquidity proxy, not PIT Nifty 500 (biggest structural gap; includes delisted names).
2. Signal (a) results growth: excluded historically.
3. Signal (d) promoter buying: only bulk/block buy deals + SAST wording.
4. Signal (e) sector: synthetic industry index with today's industry labels.
5. Vetoes: keyword-based, from 2010; ASM/GSM and price-band filters only from 2026-11-27.
6. Circuits: inferred (high = low), not from band files.
7. Paper/live parity (test 7): fewer than 4 paper decision dates exist; and the paper job runs a
   different (weekly) strategy, so the brief's strategy has no paper history at all.
8. In-sample starts 2006-04 but 12-1 momentum and 200-day averages need ~1 year of history; the
   panel starts 2005-01 → first decision with complete inputs is 2006-03-31 (OK).
