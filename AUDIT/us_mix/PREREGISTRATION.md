# US slice in the monthly SIP: pre-registration (2026-11-30, written before any data was downloaded)

Question: does adding US stocks (bought directly in rupees via an LRS app such as INDmoney) to the monthly SIP give an
after-tax advantage over 100% Nifty 500? Same method as AUDIT/sip_mix (₹1 lakh on the first Indian trading day of each
month, split kept only through new money, everything sold at the end and taxed).

## Data (Yahoo Finance)
- S&P 500 total return index `^SP500TR` (dividends reinvested gross); USD/INR `INR=X`; Nasdaq 100 via QQQ adjusted close;
  US momentum via MTUM adjusted close (iShares MSCI USA Momentum Factor, live from 2013).
- Rupee value = USD value × USD/INR. US values on Indian trading days use the latest US close (forward-filled).
- Window 2006-04 -> latest (MTUM mixes: from MTUM's first full month).

## Costs and tax (assumptions, fixed now)
- Indian side as AUDIT/sip_mix: Nifty 500 TRI − 0.27%/yr, Momentum 50 TRI − 0.50%/yr; growth funds, so no dividend tax.
- US side, held directly: fund cost S&P 500 0.03%/yr (VOO-like), QQQ 0.20%, MTUM 0.15%.
  Currency spread 0.5% on every rupee -> dollar purchase and 0.5% on the final dollar -> rupee sale.
  Dividend tax drag = 30% × dividend yield (25% US withholding, credited in India, topped up to a 30% slab):
  yields assumed S&P 500 1.7%, QQQ 0.8%, MTUM 1.2% -> 0.51 / 0.24 / 0.36%/yr.
- At the end: Indian equity as before (12 months, 20% / 12.5% above ₹1.25 lakh). US holdings: long-term after
  24 months at 12.5% with **no** exemption, otherwise 30% slab. Losses are netted within each group only (simplification).
- TCS (20% above ₹10 lakh/yr) is refundable against tax: ignored (cash-flow timing only). US estate-tax risk: not modelled.

## Mixes
Primary (the decision rests on these): **80/20 and 70/30 Nifty 500 / S&P 500.**
Descriptive only: 70/30 Nifty 500 / Nasdaq 100; 50/50 Nifty 500 / Momentum 50 (reference); 40/40/20 Nifty 500 /
Momentum 50 / S&P 500; 70/30 Nifty 500 / MTUM (from 2013).

## Pass rule (for a primary mix)
A US slice "earns a place" if either:
- **Return:** it beats 100% Nifty 500 after tax in at least 80% of rolling 10-year SIP windows; or
- **Risk:** its median 10-year after-tax gap vs 100% Nifty 500 is no worse than −0.5 points a year, AND its worst fall
  over the full window is at least 5 points smaller.
Otherwise the plan stays 100% Nifty 500 (or the 50/50 Indian mix). The descriptive mixes cannot pass on their own.
