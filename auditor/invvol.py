"""Pre-registered test (DECISIONS.md 0c, trial 37): inverse-volatility sizing vs the final configuration.

    python -m auditor invvol      -> AUDIT/invvol/

Rule and pass criteria are fixed in DECISIONS.md 0c; this module only applies them.
"""

import numpy as np
import pandas as pd

from . import ROOT
from .round2 import PERIODS, table
from .round3 import FINAL_OVER, R3

OUT = ROOT / "AUDIT" / "invvol"
NOISE = {"P1": 0.0049, "P2": 0.0090, "P3": 0.0107}   # round 3: max of costs x2, slippage x2, +1 day changes
DD_GAIN = 0.04


def daily_vol(X, window=252):
    """Annualised daily volatility, same construction as signals.compute (value at the decision close)."""
    C = X["Cdf"].ffill(limit=5)
    lr = np.log(C / C.shift(1))
    return (lr.rolling(window, min_periods=int(window * 0.8)).std() * np.sqrt(252)).to_numpy()


def verdict(base, test, noise=NOISE, dd_gain=DD_GAIN):
    """base/test: {period: (cagr_after_tax, max_dd)} for P1-P3 -> (pass_a, pass_b)."""
    pers = [p for p in noise]
    a = all(test[p][0] > base[p][0] + noise[p] for p in pers)
    b = all(test[p][0] >= base[p][0] - noise[p] for p in pers) and all(test[p][1] >= base[p][1] + dd_gain for p in pers)
    return a, b


def run_invvol(cfg):
    OUT.mkdir(parents=True, exist_ok=True)
    r3 = R3(cfg)
    vol = daily_vol(r3.ctx.X)
    rows_b, _ = table(r3.r2, "final (equal weight)", "0c", over=dict(FINAL_OVER))
    rows_t, _ = table(r3.r2, "inverse-vol sizing", "0c", over={**FINAL_OVER, "sizing": "invvol", "invvol_cap": 2.0},
                      D_extra={"VOL": vol})
    T = pd.DataFrame(rows_b + rows_t)
    T.to_csv(OUT / "invvol_results.csv", index=False)
    get = lambda rows: {r["period"]: (r["cagr_after_tax"], r["max_dd"]) for r in rows}
    a, b = verdict(get(rows_b), get(rows_t))
    keep = [c for c in ("variant", "period", "cagr_after_tax", "max_dd", "worst_year", "top10_profit_share",
                        "cagr_wo_top5_after_tax", "trades", "charges_inr") if c in T.columns]
    print(T[keep].round(4).to_string(), flush=True)
    print(f"PASS (A) return: {a}   PASS (B) risk: {b}   -> {'PASS' if (a or b) else 'FAIL'}", flush=True)
    return T, a, b
