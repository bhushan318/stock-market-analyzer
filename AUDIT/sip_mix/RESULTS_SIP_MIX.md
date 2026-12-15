# SIP mix test: Nifty 500 vs Nifty500 Momentum 50, and the Momentum 50 funds

Run 2026-11-30. Method fixed before running (`auditor/sip_mix.py`, `python -m auditor sipmix`):
- **Instalments:** ₹1 lakh on the first trading day of every month.
- **Keeping the split:** new money goes to whichever holding is under target; nothing is ever sold.
- **Costs:** fund = TRI minus cost. Nifty 500: 0.27%/yr (Motilal Oswal index fund, AMFI 3-year tracking difference). Momentum 50: 0.50%/yr (Nippon India and Axis since-launch tracking difference: −0.38 / −0.52).
- **Tax:** everything sold at the end, oldest units first (FIFO); 12.5% long-term above ₹1.25 lakh, 20% short-term.
- Results are **after tax**. This is a comparison, not advice.

## ⚠ Read this first

**The Nifty500 Momentum 50 index was launched on 4 June 2024** (niftyindices.com). Everything before that, about 18 of the 20 years below, is **back-calculated** by NSE with rules designed in hindsight. The funds have existed since September 2024.

## 1. Fresh SIP in each period: after-tax XIRR (deepest loss vs money invested)

| Mix (Nifty 500 / Momentum 50) | P1 2006-04→2012 | P2 2013→2019 | P3 2020→2026-11 | Full 2006→2026 |
|---|---|---|---|---|
| 100% Nifty 500 | 7.8% (−42%) | 10.1% (−12%) | 12.1% (−35%) | 11.7% |
| 70 / 30 | 9.1% (−39%) | 11.4% (−10%) | 12.9% (−34%) | 13.4% |
| 50 / 50 | 9.9% (−38%) | 12.2% (−9%) | 13.4% (−34%) | 14.5% |
| 100% Momentum 50 | 11.8% (−35%) | 14.4% (−6%) | 14.6% (−32%) | 17.1% |
| *Same, Momentum 50 cost 0.9%* | *11.4%* | *13.9%* | *14.1%* | *16.6%* |

**Over 20 years, on ₹2.48 crore paid in:** about ₹9.7 crore after tax for 100% Nifty 500, ₹12.0 crore for 70/30, ₹13.7 crore for 50/50 and ₹19.1 crore for 100% Momentum 50.

**Worst fall from a peak:** −64% / −66% / −67% / −70% (all in 2008).

## 2. Every rolling SIP window (188 five-year, 128 ten-year)

| Mix | 5-year XIRR: median / 10th pct / worst | 5-year windows ahead of 100% Nifty 500 | 10-year XIRR: median / worst | 10-year windows ahead |
|---|---|---|---|---|
| 100% Nifty 500 | 12.1 / 5.6 / −4.8% | — | 12.3 / 3.8% | — |
| 70 / 30 | 14.2 / 6.4 / −3.5% | 98% | 14.4 / 6.0% | 100% |
| 50 / 50 | 15.4 / 6.7 / −2.7% | 98% | 15.7 / 7.4% | 100% |
| 100% Momentum 50 | 18.3 / 7.5 / −0.7% | 97% | 18.5 / 11.1% | 100% |

## 3. The recent, real-money years (all after the index launch, or close to it)

| SIP over the last… | 100% Nifty 500 | 70 / 30 | 50 / 50 | 100% Momentum 50 |
|---|---|---|---|---|
| 1 year | 7.3% | 6.8% | 6.5% | 5.6% |
| 2 years | 6.0% | 5.3% | 4.8% | **3.6%** (behind on 78% of days) |
| 3 years | 5.7% | 4.7% | 4.0% | **2.2%** (behind on 63% of days) |

- Since 2024, Momentum 50 has fallen 32% at worst, against 19% for Nifty 500.
- Today it is 15% below its peak; Nifty 500 is at its high.

## Plain reading

- **In the back-calculated history, more momentum meant more money in almost every 5- and 10-year window, with slightly deeper crashes.** That's a strong pattern, but most of it comes from a period before the index existed.
- **In the only years with real funds, momentum has trailed.** That's normal for momentum (it also trailed in 2008–2014), but it is exactly the experience you would live through.
- **Higher fund costs (0.9%) shave 0.1–0.5 points a year** off the mixes and don't change their order.
- **A mix limits regret either way.** 70/30 gave about +1.7 points a year in the long history and about −1 point a year in the last 3 years; 100% momentum swings much more both ways.

## 4. Nifty500 Momentum 50 funds (direct plans; sources and dates in `AUDIT/fund_research/momentum/funds.csv`)

| Scheme (AMFI code) | Total TER (AMFI, Nov 2026) | Tracking difference 1y / since launch (AMFI, Oct 2026) | Tracking error | AUM, ₹ cr (Oct 2026) | Launched | Exit load |
|---|---|---|---|---|---|---|
| **Nippon India** (152881) | 0.55% | **−0.07 / −0.38** | 0.35 | **1,254** | 2024-09-30 | Nil |
| **Axis** (153244) | 0.53% | −0.51 / −0.52 | 0.33 | 172 | 2025-02-13 | 0.25% within 15 days |
| Motilal Oswal (152875) | 0.74% | −0.97 / −0.67 | 0.44 | 772 | 2024-09-24 | 1% within 15 days |
| Bandhan (153003) | 0.77% | −0.89 / −0.84 | 0.30 | missing (Jul–Sep average 37) | 2024-10-30 | 0.25% within 15 days |
| Kotak (154032) | 0.62% | missing (< 1 y) / −0.72 | 0.27 | about 27 (SECONDARY) | 2025-12-11 (SECONDARY) | Nil |
| Groww ETF FoF (153453) | 0.16% + the ETF's 0.76% | missing | missing | 11 | 2025-04-24 | 1% within 30 days |
| *ETF* Motilal Oswal (MOMENTUM50) | 0.82% | −0.90 / −0.87 | 0.43 | 393 | 2024-09-24 | Nil |
| *ETF* Groww (GROWWMOM50) | 0.76% | −0.76 / −0.87 | 0.27 | 29 | 2025-04-22 | Nil |

**Notes on these numbers:**
- **TER jump from July 2026.** AMFI's "statutory levies" lifted every one of these TERs by 0.6–0.8 points in July 2026, and they have fallen back each month since. That's why tracking difference is the better guide to actual cost.
- **Nippon's factsheet TER** says 0.25%; AMFI says 0.55% (shown above).
- **ETF liquidity:** MOMENTUM50 trades about ₹3.5 cr a day; GROWWMOM50 about ₹0.2 cr. Bid-ask spreads aren't published.

**Two candidates, from these numbers (your choice):**
- **Nippon India Nifty 500 Momentum 50 Index Fund:** the largest, with the smallest tracking difference.
- **Axis Nifty500 Momentum 50 Index Fund:** the lowest TER, but small and newer.
