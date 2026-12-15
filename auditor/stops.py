"""Pre-registered test (DECISIONS.md 0m): tighter fixed stop-loss on `final`, trials 74 (−7.5%) and 75 (−10%).

    python -m auditor stops      -> AUDIT/stops/

Pass rule (fixed before any returns): a stop variant replaces the rank-only exit only if its after-tax CAGR beats
`final` in each of P1, P2, P3. Everything else in the output is information.
"""

import json

import pandas as pd

from . import ROOT
from .round2 import P3_, table
from .round3 import FINAL_OVER, R3

OUT = ROOT / "AUDIT" / "stops"
VARIANTS = {"final: rank exit only (no stop)": None, "trial 74: final + -7.5% stop": 0.075,
            "trial 75: final + -10% stop": 0.10}


def trade_stats(post):
    """Closed trades of one after-tax run -> stop exits, win rate, average win / loss."""
    t = [x for x in post["trades"] if x["reason"] != "trim"]
    if not t:
        return {}
    wins = [x["ret"] for x in t if x["ret"] > 0]
    loss = [x["ret"] for x in t if x["ret"] <= 0]
    return {"closed_trades": len(t), "stop_exits": sum(1 for x in t if x["reason"] == "stop"),
            "win_rate": len(wins) / len(t), "avg_win": sum(wins) / len(wins) if wins else 0.0,
            "avg_loss": sum(loss) / len(loss) if loss else 0.0}


def run_stops(cfg):
    OUT.mkdir(parents=True, exist_ok=True)
    r3 = R3(cfg)
    rows = []
    for label, stop in VARIANTS.items():
        rr, runs = table(r3.r2, label, "0m", over={**FINAL_OVER, "stop_pct": stop})
        for r in rr:
            r.update(trade_stats(runs[r["period"]][1]))
            r["fund_momentum50_after_tax"] = r3.fund[r["period"]]["cagr_after_tax"]
            rows.append(r)
    R = pd.DataFrame(rows)
    cols = ["variant", "period", "cagr_after_tax", "cagr_pre_tax", "max_dd", "worst_year", "trades", "closed_trades",
            "stop_exits", "win_rate", "avg_win", "avg_loss", "fund_momentum50_after_tax"]
    R[[c for c in cols if c in R]].to_csv(OUT / "stops_summary.csv", index=False)
    base = R[R.variant == list(VARIANTS)[0]].set_index("period").cagr_after_tax
    verdict = {}
    for label in list(VARIANTS)[1:]:
        v = R[R.variant == label].set_index("period").cagr_after_tax
        verdict[label] = {"beats_final_in": [p for p in P3_ if v[p] > base[p]],
                          "pass": all(v[p] > base[p] for p in P3_)}
    json.dump(verdict, open(OUT / "verdict.json", "w"), indent=1)
    pd.set_option("display.width", 200)
    print(R[[c for c in cols if c in R]].to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    for k, v in verdict.items():
        print(f"  {k}: beats final in {v['beats_final_in'] or 'none'} -> {'PASS' if v['pass'] else 'FAIL'}")
    return R, verdict
