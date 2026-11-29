# auditor: strategy tester for Indian equities (NSE)

Separated from the trading bot on 2026-11-29, when the trading project closed. This package never imports the bot (`trader/`); the bot imports from here.
The old names `trader.audit.X`, `trader.costs`, `trader.pit` and `trader.nse` are aliases of the same modules.

```
python -m auditor fetch <source>   # historical inputs -> data/audit.db (polite: about 1 request/second)
python -m auditor run              # round-1 backtests, robustness, outputs -> AUDIT/
python -m auditor r2 <jobs>        # variant studies (q1..q9, final)              -> AUDIT/round2/
python -m auditor r3 <jobs>        # robustness, no-stop risk, selection bias, ML, entry, styles, edge -> AUDIT/round3/, AUDIT/edge_probability/
```

## Inputs

| Input | Source | Module |
|---|---|---|
| Daily OHLC, volume, delivery %, 2006 onwards, every EQ/BE stock incl. delisted | NSE bhavcopy archives → `data/market.db` (Pi collector), plus a 2006–2019 history DB | `pit.py`, `data.py` |
| Symbol changes, splits, bonuses, dividends | NSE corporate-action files | `pit.py`, `fetch.py` |
| Point-in-time universe | Top N by 6-month median traded value, ≥ ₹5 cr/day, price ≥ ₹50; ASM/GSM and 5% band excluded when known | `pit.py`, `data.py` |
| Index TRIs (Nifty 500, Momentum 50, …) | niftyindices.com | `fetch.py` |
| Announcements, F&O ban lists, bulk/block deals, quarterly filings (XBRL) | NSE archives / APIs | `fetch.py`, `fundamentals.py` |
| Strategy rules | `config.yaml → audit:` plus per-test overrides | `signals.py` |

**Not supported yet:** a customer's rules in a written format, or a customer's trade list (see `AUDIT/PRODUCT_NOTES.md`).

## Engine assumptions (`engine.py`; every option is documented at the top of the file)

- **Fills and positions:** decisions at 20:00 IST on the decision day; fills at the next session's open; whole shares at the raw price.
- **Slippage:** 0.15% per side.
- **Circuits:** a stock that hits a circuit can't be traded that day, so it is retried. A circuit is inferred when high = low and the move is ≥ 1.9%.
- **Charges** (`costs.py`): Zerodha delivery schedule — STT, stamp duty, exchange and SEBI fees + GST, and the ₹15.93 DP charge per sell day.
- **Tax by financial year:**
  - Short-term 20%; long-term 12.5% above ₹1.25 lakh; set-off and 8-year carry-forward under Indian rules.
  - STT is not deductible.
  - Tax is paid at the first session of the next financial year, selling positions if cash is short.
- **Idle cash** earns 6.5% (a liquid fund).
- **Dividends** are credited on the ex-date and taxed at 30%.

## Tests and controls

- **Robustness:** costs ×2, slippage ×2, 1-day delay, 12 start months, neighbour parameters, slippage ×3 on illiquid stocks.
- **Random portfolios:** 1,000 per period with the same exit rules, reported as a percentile.
- **Benchmarks:** Nifty 500 TRI, Momentum 50 TRI − 0.5%, after tax.
- **Periods:** P1 2006-04→2012, P2 2013→2019, P3 2020→latest, each a fresh start. "Better" means better in all three.
- **Selection bias:** re-select on early periods, then test on the later one.
- **ML walk-forward:** purge gap, shuffled-target control, past-only model choice, and a leak check on every feature's missingness.
- **Edge probability** (`edge.py`):
  - Excess vs the benchmark, stationary block bootstrap, deflated Sharpe ratio over all trials, and a skeptical Bayesian update.
  - Gate = the lower of the deflated and Bayesian probabilities.

## Outputs

Per study: a CSV in `results/`, a `choices.json` of pre-registered decisions, charts, logs, and a results markdown capped at 2 pages.

## Known limits

- **Survivorship and labels:** sector labels are today's. Point-in-time labels are not freely available.
- **Fundamentals:** too sparse before 2022 (AUDIT/round2, Q9).
- **Yahoo data:** has bad prints; `data.clean_bad_ticks` repairs them. If a result looks too good, suspect the data first.
- **Data licensing:** NSE/niftyindices data is used here for personal research only. Commercial use is an open question (PRODUCT_NOTES.md).
