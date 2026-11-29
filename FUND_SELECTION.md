# Fund selection: Nifty 500 index funds and ETFs in India (direct plans)

Researched 2026-11-29. Public sources only: AMFI, AMC factsheets / SIDs / KIMs, NSE. Every number carries its source and date in `AUDIT/fund_research/funds.csv` (one row per number).
"Missing" means no primary source gave the number; nothing was estimated. **This is a comparison, not advice. The choice is yours.**

**Universe:** AMFI's NAV file of 27-Nov-2026 against AMFI's scheme master. That is 7 index funds and 2 ETFs tracking the Nifty 500 (TRI).
Factor, sector and multicap variants, and "Nifty Total Market" funds, are excluded because they track other indices.

## Comparison (Direct plan, Growth)

| Scheme (AMFI code) | Total expense ratio (TER), AMFI, Nov 2026 | Tracking difference 1y / 3y / since launch, AMFI, Oct 2026 | Tracking error, AMFI, 26 Nov | AUM, month-end Oct 2026 | Launched | Exit load | Min SIP / lump sum |
|---|---|---|---|---|---|---|---|
| **Motilal Oswal Nifty 500 Index Fund** (147625) | 0.23% | −0.09 / −0.27 / −0.46 | 0.04 | ₹3,126 cr | 2019-09-06 | 1% within 15 days | ₹500 monthly / ₹500 |
| **Axis Nifty 500 Index Fund** (152731) | **0.17%** | −0.30 / missing / −0.26 | 0.19 | ₹319 cr | 2024-07-12 | 0.25% within 15 days | ₹100 / ₹100 |
| **SBI Nifty 500 Index Fund** (152908) | 0.34% | −0.36 / missing / −0.37 | **0.03** | ₹740 cr (30 Oct) | 2024-09-30 | 0.25% within 15 days | ₹1,000 × 6 or ₹500 × 12 / ₹5,000 |
| ICICI Prudential Nifty 500 Index Fund (153161) | 0.44% | −0.58 / missing / −0.54 | 0.15 | ₹104 cr | 2024-12-20 | Nil | ₹100 / ₹100 |
| DSP Nifty 500 Index Fund (154088) | 0.32% | missing (< 1 y) / missing / −0.30 | 0.13 | ₹17 cr | 2026-01-05 | Nil | ₹100 / ₹100 |
| UTI Nifty 500 Index Fund (154604) | 1.03% ⚠ | missing / missing / −0.38 | 0.08 | ₹104 cr | 2026-08-27 | Nil | ₹500 / ₹1,000 |
| Kotak Nifty 500 Index Fund (154798) | 7.92% ⚠ | missing / missing / −3.96 | 0.18 | about ₹7 cr (AMC page, rounded) | 2026-10-26 | Nil | ₹500 (min 2 instalments) / ₹1,000 |
| *ETF* Motilal Oswal Nifty 500 ETF (NSE: MONIFTY500) | 0.37% | −0.17 / −0.23 / −0.25 | 0.04 | ₹297 cr | 2023-09-29 | Nil | bought on the exchange |
| *ETF* UTI Nifty 500 ETF (NSE: NIF500BETA) | 0.83% ⚠ | missing / missing / +0.31 | 0.03 | ₹6.8 cr | 2026-08-25 | Nil | bought on the exchange |

**ETF liquidity** (computed from NSE daily bhavcopy files, to 27-Nov-2026):
- MONIFTY500: ₹1.63 cr/day mean, ₹1.46 cr median (21 sessions).
- NIF500BETA: ₹0.11 cr mean, ₹0.03 cr median.
- **Bid-ask spread: missing for both.** It is not published in factsheets or SIDs, and NSE's live quote API needs a browser session.

**Our own cross-check:** tracking difference from AMFI's daily NAVs vs the Nifty 500 TRI over the 12 months to 27-Nov-2026:
- Motilal Oswal −0.09%, Axis −0.33%, SBI −0.40%, ICICI −0.61%. These agree with AMFI within 0.04 points.
- Motilal Oswal over 3 years: −0.26%/yr (AMFI −0.27).

### Flags and conflicts (sources in the CSV)

- **⚠ Kotak TER:**
  - The AMC page shows 0.11%.
  - AMFI shows 7.92% from 1-Nov-2026, almost all of it "statutory levies" (7.09%) in a ₹7 cr fund a month old.
  - Its since-launch tracking difference is −3.96%. Either a disclosure problem or real early costs; unresolved.
- **⚠ UTI TERs:**
  - Index fund: AMFI 1.85% in October and 1.03% in November; its factsheet's year-to-date table shows 0.29%; September's factsheet printed 44.60%.
  - ETF: similar swings (1.30% → 0.83%).
  - Both are new and small; the levies seem spread over tiny assets.
- **Base vs total TER:** factsheets mix the base expense ratio and the total TER. Above, AMFI's total TER is used throughout. For example, ICICI's factsheet shows only the base 0.25%; its total is 0.44%.
- **Axis:** the factsheet's 1-year tracking difference of −1.15% is the Regular plan; AMFI's Direct figure is −0.30%.
- **Motilal Oswal:**
  - Its website shows TER 0.16% (undated) and tracking error 0.1. The factsheet and AMFI show 0.23% and 0.04.
  - It was formerly named "Motilal Oswal Nifty 500 Fund"; the rename date was not found.
- **Tracking error look-back:** AMFI's page doesn't state the look-back period, so the column compares like with like only across funds.

## Two candidates, with the trade-offs (your decision)

1. **Motilal Oswal Nifty 500 Index Fund.**
   - It is the only fund with a 3-year record.
   - It has the smallest tracking difference by AMFI's figures and our own (−0.09% over 1 year, −0.27%/yr over 3 years), and tracking error of 0.04.
   - It is the largest by far (₹3,126 cr).
   - **Trade-offs:** its TER (0.23%) is not the lowest, and its exit load is 1% within 15 days. The exit load doesn't matter for a long-held SIP, or for March tax harvesting, which redeems units older than 12 months.
2. **Axis Nifty 500 Index Fund.**
   - It has the lowest TER (0.17%) and the second-best tracking difference (−0.30% over 1 year, −0.26% since launch).
   - **Trade-offs:** its tracking error is higher (0.19), it is smaller (₹319 cr) and younger (2024), and it has no 3-year record.
   - **SBI** is a close third: tracking error 0.03 (best) and ₹740 cr AUM, but a higher TER of 0.34%, a 1-year tracking difference of −0.36%, and a ₹5,000 minimum lump sum.

**Not shortlisted:**
- ICICI: highest regular TER and the worst 1-year tracking difference.
- DSP, Kotak and UTI: under 1 year old, small, and with the TER flags above.
- The ETFs: a monthly SIP would mean a manual buy order each month (or a broker's ETF SIP) and paying the spread, which is unpublished. MONIFTY500's liquidity is adequate for ₹1 lakh orders. NIF500BETA is thin.

**Why tracking difference comes first:** it is the total cost you actually experienced (TER + trading costs + cash drag), so it matters more than TER alone. A 0.2-point difference is ₹2,000 a year for every ₹10 lakh invested, and it compounds.

## Where to buy direct plans (no commission); all sources accessed 2026-11-29

| Platform | Holding form | Charges (stated) | SIP mandate | Statements |
|---|---|---|---|---|
| **Zerodha Coin** | Demat (needs a Zerodha demat) | ₹0 commission and ₹0 DP charges for direct funds. Demat annual fee free for year 1, then ₹300/yr + GST (non-BSDA) | UPI Autopay (free, up to ₹1 lakh) or eNACH (bank may charge ₹50–₹201 + GST) | CDSL depository CAS / Console. **No CAMS/KFintech CAS for demat-only units** |
| **MF Central** (CAMS + KFintech) | Statement of account (SOA) folio | No fee found (not confirmed) | Net banking, UPI, one-time mandate (NACH/e-mandate); UPI Autopay not confirmed | CAS download |
| **AMC websites** (for example UTI, SBI) | SOA (not explicitly confirmed) | None stated | UPI Autopay (UTI, up to ₹1 lakh), one-time mandate | AMC statement; CAMS/KFintech CAS |
| **MF Utility** | SOA by default, demat optional | "Free for direct investors" seen only in a search snippet (not confirmed) | UPI Autopay, its own mandate, net banking | Per AMC; MFU's own CAS "coming shortly" |
| **Kuvera** | SOA | "Commission-free", no DP charges | NACH/eNACH, UPI Autopay | CAMS/KFintech CAS |
| **Groww** (also a registered distributor, ARN-111686) | Demat by default (opt-out possible) | ₹0 stated; the pricing page also lists "Redemption or restatement (SOA) ₹20 + GST" (unclear, conflicting) | e-mandate / NACH | Email statements |

**Not confirmed:**
- ET Money: the site blocked automated access.
- Paytm Money and INDmoney: holding form not confirmed.
- NSE MF Invest and BSE StAR MF are for brokers, distributors and RIAs, not investors directly.

**Charges on every platform:** 0.005% stamp duty on each purchase, 0.001% STT on redemption, and the scheme's exit load.

**Tracker note:** `python -m sipwatch import-csv` works for any platform. `import-cas` reads CAMS/KFintech statements (SOA folios). **It has not been built for the NSDL/CDSL depository CAS** that demat holdings (for example Coin) appear in. If you choose a demat platform, use the CSV or ask for a depository-CAS parser.
