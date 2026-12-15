"""Pre-registered comparison (DECISIONS.md 0j, trials 69-70): the NSE research's plain momentum spec vs `final`.

    python -m auditor researchmom      -> AUDIT/research_mom/
"""

import sqlite3

import numpy as np
import pandas as pd

from . import ROOT
from .invvol import NOISE
from .resmom_breadth import R2X
from .round2 import PERIODS, cagr, table
from .round3 import FINAL_OVER, R3

OUT = ROOT / "AUDIT" / "research_mom"
CAP, N = 1_000_000.0, 30
PLAIN = {"slots": N, "shortlist": N, "hold_rank": N, "stop_pct": None, "max_per_sector": 99, "capital": CAP}


def plain_S(S, X, dec, absolute=False):
    """Signal dict for the plain spec: 12-1 total return rank among the universe, no filters or vetoes."""
    Cc = X["Cdf"].ffill(limit=5)
    r12 = (Cc.shift(21) / Cc.shift(252) - 1).iloc[dec].to_numpy()
    base = X["universe"].iloc[dec].to_numpy(dtype=bool) & np.isfinite(r12)
    elig = base & (r12 > 0) if absolute else base
    sc = np.where(elig, r12, np.nan)
    rank = pd.DataFrame(sc).rank(axis=1, ascending=False, method="first").to_numpy()
    z = np.zeros(sc.shape, bool)
    return {**S, "mom": sc, "elig": elig, "rank": rank, "veto": z, "exit_veto": np.zeros(X["C"].shape, bool)}


def index_after_tax(name, cost, dates, cap=CAP, ltcg=0.125, exempt=125000.0):
    con = sqlite3.connect(ROOT / "data" / "indices.db")
    s = pd.read_sql("SELECT date, value FROM tri WHERE name = ?", con, params=(name,), parse_dates=["date"]).set_index("date").value
    s = s.reindex(dates).ffill().bfill()
    t = np.arange(len(s)) / 252
    v = cap * s.to_numpy() / s.iloc[0] * (1 - cost) ** t
    return cagr(v[-1] - ltcg * max(0.0, v[-1] - cap - exempt), cap, dates), float((v / np.maximum.accumulate(v) - 1).min())


def run(cfg):
    OUT.mkdir(parents=True, exist_ok=True)
    r3 = R3(cfg)
    ctx = r3.ctx
    dec, S = ctx.S("monthly")
    rows = []
    specs = [("final (₹10 lakh)", R2X(ctx), {**FINAL_OVER, "capital": CAP}, True),
             ("69 plain 12-1, top 30", R2X(ctx, S=plain_S(S, ctx.X, dec)), PLAIN, False),
             ("70 plain 12-1, top 30, positive only", R2X(ctx, S=plain_S(S, ctx.X, dec, absolute=True)), PLAIN, False)]
    for label, r2x, over, sw in specs:
        rws, _ = table(r2x, label, "0j", over=dict(over), switch=sw)
        rows += rws
    for per, (s, e) in PERIODS.items():
        i0, i1 = ctx.span(s, e)
        dates = ctx.cal[i0:i1]
        for name, cost in (("NIFTY200 MOMENTUM 30", 0.005), ("NIFTY500 MOMENTUM 50", 0.005), ("NIFTY 500", 0.002)):
            c, dd = index_after_tax(name, cost, dates)
            rows.append({"question": "0j", "variant": f"index: {name}", "period": per, "cagr_after_tax": c, "max_dd": dd})
    T = pd.DataFrame(rows)
    T.to_csv(OUT / "research_mom_results.csv", index=False)
    get = lambda v, p: float(T[(T.variant == v) & (T.period == p)].cagr_after_tax.iloc[0])
    for v in ("69 plain 12-1, top 30", "70 plain 12-1, top 30, positive only"):
        diff = {p: get(v, p) - get("final (₹10 lakh)", p) for p in ("P1", "P2", "P3")}
        beats = all(diff[p] > NOISE[p] for p in diff)
        print(f"  {v}: vs final {', '.join(f'{p} {d:+.1%}' for p, d in diff.items())} -> "
              f"{'beats final by the noise band in every period' if beats else 'does not beat final'}", flush=True)
    keep = [c for c in ("variant", "period", "cagr_after_tax", "max_dd", "worst_year", "trades", "charges_inr", "time_in_cash",
                        "cagr_wo_top5_after_tax") if c in T.columns]
    pd.set_option("display.width", 250)
    print(T[keep].round(4).to_string(index=False), flush=True)
    return T
