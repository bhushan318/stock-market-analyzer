# Product notes: could the strategy tester be sold? (internal, 2026-11-29; nothing customer-facing is built)

## What the engine can already audit (`auditor/`)

- **Strategies:** rule-based, long-only, delivery (no leverage) on NSE stocks.
  - Monthly or weekly rebalancing.
  - Ranking by momentum-style scores.
  - Entry and exit rules: rank exit, fixed, ATR and trailing stops, trims.
  - Market switch, event vetoes, sector caps, entry timing.
- **Realism:** point-in-time universe including delisted stocks, next-open fills, slippage, inferred circuits.
  - Zerodha-style charges.
  - Full Indian capital-gains tax by financial year, with set-off and carry-forward.
- **Verdicts:**
  - Three periods since 2006.
  - Robustness: costs, slippage, delay, start month, neighbour parameters.
  - Random-portfolio percentile; comparison with index funds after tax; selection-bias re-run.
  - An edge-probability gate: deflated Sharpe over every variant tried, plus a skeptical Bayesian update.
- **Proven on our own case:** it rejected a strategy that looked about 4 points a year better than a fund. The gate came out at 31%.

## Inputs a customer would need to give

1. **A rules description** in a fixed template: universe, ranking or signal, entry, exit, position count and sizing, rebalance day, any market filter.
   Rules outside the template need custom code.
2. **Or a trade list** (CSV: date, symbol, side, quantity, price) to audit as it stands.
   - Costs and tax recomputed.
   - Compared against random trades on the same dates.
   - Compared against funds and, if they give it, against the trials they ran.
3. **The honest trial count:** how many variants they tried. The edge gate depends on it.

## What would need building

- **Rule intake:** a validated rules template (YAML or form) mapped onto `signals.py` / `engine.py` options; reject anything unsupported.
- **Trade-list mode:** an importer, a benchmark and random-trade control for the given dates, and a per-trade cost and tax recalculation.
- **Engine scope:** per-job isolation and run limits. The full robustness set takes minutes to tens of minutes per strategy on a PC.
- **Report and quality:** a customer report template (2 pages plus an appendix), and regression tests against frozen reference results.
- **Data:** a properly licensed data feed (below). The current panel is built from public NSE files for personal use.
- **Infrastructure:** hosting, accounts, payments, support, retention and deletion of customer strategies. None of this exists.

## Risks: open questions for a compliance professional (no conclusion is drawn here)

1. **Data licensing.**
   - Our data comes from NSE archives and niftyindices.com, and Yahoo Finance in older studies, for personal research.
   - Is commercial use, redistribution, or showing derived results to paying customers permitted?
   - What licence does NSE (NSE Data & Analytics / NSE Indices) require for a commercial backtesting service, and at what cost?
   - The same question for index TRI data used as benchmarks.
2. **SEBI boundary.**
   - Is auditing a customer's own strategy (verdict: "no reliable edge", percentiles, edge probability) different from "research analyst" or "investment adviser" activity under the SEBI (RA) / (IA) Regulations?
   - Would statements such as "beats the fund with X% probability" count as investment advice or research?
   - Does auditing a strategy meant for algorithmic execution touch the retail-algo framework (registration of algos and their providers)?
3. **Liability:** disclaimers and liability if a customer trades on an audit result that later fails.
4. **Personal data:** customers' trade lists and broker statements are personal financial data, so data-protection obligations (DPDP Act 2023) apply.
5. **Tax claims:** the tax modelling is a simplification. Could presenting after-tax numbers be read as tax advice?
