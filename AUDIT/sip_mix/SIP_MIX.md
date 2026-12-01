# SIP mix: Nifty 500 vs Nifty500 Momentum 50 (2026-11-29)

`python -m auditor sipmix` -> this folder. Code: `auditor/sip_mix.py` (tests: `tests/test_sip_mix.py`).
Requested after the trading project closed: should part of the monthly SIP go into a Momentum 50 index fund?

## Method (fixed before results were seen)

- ₹1 lakh on the first trading day of every month. Fund NAV = index TRI minus a yearly cost:
  Nifty 500 0.27% (sourced, FUND_SELECTION.md); Momentum 50 **assumed** 0.5%, stress-tested at 1.0% and 1.5%
  (no Momentum 50 fund has been sourced yet; its high turnover can make tracking cost higher than the expense ratio).
- Mixes 100/0, 70/30, 50/50, 0/100 (Nifty 500 / Momentum 50). The split is kept only by sending each instalment to
  whichever fund is under target. Nothing is sold before the end.
- At the end everything is sold and taxed (FIFO lots; long-term 12.5% above ₹1.25 lakh, short-term 20%). Results are
  after tax.
- Windows: P1 Apr 2006–2012, P2 2013–2019, P3 2020–Nov 2026, full period; plus every 5- and 10-year SIP starting at
  any month.

## Results (Momentum 50 cost 0.5%/yr)

After-tax SIP return (XIRR) per year:

| Mix | P1 2006-12 | P2 2013-19 | P3 2020-26 | Full 2006-26 |
|---|---|---|---|---|
| 100% Nifty 500 | 7.8% | 10.1% | 12.1% | 11.7% |
| 70/30 | 9.1% | 11.4% | 12.9% | 13.4% |
| 50/50 | 9.9% | 12.2% | 13.4% | 14.5% |
| 100% Momentum 50 | 11.8% | 14.4% | 14.6% | 17.1% |

In rupees, P3 (₹83 lakh invested): Nifty 500 ₹1.27 crore after tax, 70/30 ₹1.31 crore, 50/50 ₹1.33 crore,
Momentum 50 ₹1.38 crore.

The cost of the higher return:

| Mix | Worst fall | Worst loss vs money put in | Longest stretch behind a pure Nifty 500 SIP |
|---|---|---|---|
| 100% Nifty 500 | -64% (2008) | -41% | — |
| 70/30 | -66% | -39% | 1.4 years |
| 50/50 | -67% | -38% | 1.5 years |
| 100% Momentum 50 | -70% | -35% | 1.6 years |

Worst loss vs money put in, across every rolling 5-year SIP: Nifty 500 -50%, 70/30 -50%, 50/50 -51%, Momentum 50 -52%.

Rolling windows, share where the mix beat a pure Nifty 500 SIP after tax (median gap in brackets):

| Momentum 50 cost | Mix | 5-year SIPs (188) | 10-year SIPs (128) |
|---|---|---|---|
| 0.5% | 70/30 | 98% (+1.9 pts) | 100% (+2.2 pts) |
| 0.5% | 50/50 | 98% (+3.2 pts) | 100% (+3.6 pts) |
| 0.5% | 100% Mom 50 | 97% (+6.4 pts) | 100% (+7.0 pts) |
| 1.0% | 50/50 | 97% (+3.0 pts) | 100% (+3.3 pts) |
| 1.5% | 70/30 | 95% (+1.6 pts) | 100% (+1.9 pts) |
| 1.5% | 50/50 | 95% (+2.7 pts) | 100% (+3.0 pts) |
| 1.5% | 100% Mom 50 | 93% (+5.3 pts) | 100% (+5.9 pts) |

Worst 5-year window gap: -0.1 to -1.7 points a year. Worst 10-year gap: still positive (+0.8 to +3.5 points).

## Plain-language reading

On this history, adding Momentum 50 to the SIP raised the after-tax return in every period, and higher fund costs
up to 1.5% a year don't change that. Crashes were slightly deeper (-70% vs -64% in 2008), and a mix could trail a
plain Nifty 500 SIP for about 1.5 years at a time.

## Caveats (why this is weaker evidence than it looks)

1. **Most of the Momentum 50 history is a backtest.** The index was launched long after 2006. Its earlier values were
   back-calculated by NSE using rules chosen later (same caveat as AUDIT/index_comparison). The live, out-of-sample
   part is short.
2. **The rolling windows overlap.** 128 ten-year windows from 20 years of data amount to about two independent
   decades, so "100%" is not 128 separate wins.
3. **Momentum has crashed hard before** (2008 -70%; momentum funds also lag sharply when market leadership flips).
   The index_comparison study found Momentum 50 ran 11% a year away from Nifty 500 and reached 62% on the 80% gate
   (Nifty 500 vs other indices), which is below the bar used to close the trading project.
4. Fund cost is assumed until a real Momentum 50 index fund is sourced (expense ratio + tracking difference, direct plan).
5. Tax uses today's rules for the whole history; a single sale at the end, with no yearly ₹1.25 lakh harvesting
   (harvesting would lower every mix's tax by a similar amount).

**Not a recommendation.** The fund choice (FUND_SELECTION.md) and any split are the owner's decision. If a split is
considered, 70/30 is the smaller bet: about +2 points a year in the median window, with a similar crash depth.
