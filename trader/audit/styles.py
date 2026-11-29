"""Audit round 3, Q15: two alternative styles (pre-registered by the owner).

    python -m trader audit r3 q15

Part A, "+X% before -Y%" (no portfolio): every stock in the momentum shortlist (rank <= 25; vetoes not removed - this
is a test of the stocks, not of the portfolio) on every monthly decision date. Entry = day-1 open (next session after
the decision; the forward-filled close if there is no open). Over the next 60 sessions (day 1 .. day 60), using
closes only: "hit" = the close reaches entry x (1 + target) before any close reaches entry x (1 - stop); "stopped"
= the reverse; "timeout" = neither (exit at the day-60 close).
  p (decision statistic) = hits / all trades (timeouts count as not hit). Also reported: hits / (hits + stops).
  return per trade = the actual close return on the exit day (the close that crossed the level, or day 60) - 0.5%.
  combos 5/5, 5/10, 10/10 (target/stop); groups top 5, top 10 by momentum score, whole shortlist;
  filters on the decision day (whole shortlist): stock close > its 20-day average; Nifty 500 > its 50-day average;
  20-day volatility below the shortlist's median that day.
  Decision (fixed): a +5%/-5% portfolio is built only if some rule (group x filter, 5/5) has p >= 75% in P1, P2, P3.
Part B, trailing stop instead of the rank exit: same buys as the final configuration (10 positions, monthly, switch
2%, vetoes), no rank exit; exit only when the close is 20% / 30% / 40% below the highest close since buying, or on a
veto. Freed slots are refilled at the next monthly rebalance.
  Decision (fixed): adopted only if it beats the final configuration after tax in P1, P2 and P3.
"""

import numpy as np
import pandas as pd

from .round2 import P3_, PERIODS, table

COMBOS = [(0.05, 0.05), (0.05, 0.10), (0.10, 0.10)]
HORIZON = 60
COST = 0.005


def period_of(d):
    out = []
    for per, (s, e) in PERIODS.items():
        if per != "full" and d >= pd.Timestamp(s) and (e is None or d <= pd.Timestamp(e)):
            out.append(per)
    return out[0] if out else None


def first_cross(path, up, dn):
    """path: closes / entry - 1 for days 1..H. -> (outcome, exit return) for the first crossing (pure; tested)."""
    hu = np.where(path >= up)[0]
    hd = np.where(path <= -dn)[0]
    a = hu[0] if len(hu) else 10 ** 9
    b = hd[0] if len(hd) else 10 ** 9
    if a == b == 10 ** 9:
        return "timeout", float(path[-1]) if len(path) else 0.0
    return ("hit", float(path[a])) if a < b else ("stop", float(path[b]))


def part_a(ctx):
    X = ctx.X
    dec, S = ctx.S("monthly")
    O, Cf = X["O"], ctx.base_D["C"]
    T = len(ctx.cal)
    Cc = X["Cdf"].ffill(limit=5)
    sma20 = (Cc > Cc.rolling(20, min_periods=15).mean()).to_numpy()
    vol20 = np.log(Cc / Cc.shift(1)).rolling(20, min_periods=15).std().to_numpy()
    n5 = X["n5"]
    n5_up = (n5 > n5.rolling(50, min_periods=40).mean()).to_numpy()
    rows = []
    for k, i in enumerate(dec):
        if i + HORIZON >= T:
            continue
        rk = S["rank"][k]
        short = np.where(rk <= 25)[0]
        if not len(short):
            continue
        per = period_of(ctx.cal[i])
        if per is None:
            continue
        vmed = np.nanmedian(vol20[i, short])
        for j in short:
            e = O[i + 1, j] if O[i + 1, j] == O[i + 1, j] else Cf[i + 1, j]
            path = Cf[i + 1:i + 1 + HORIZON, j] / e - 1
            r = {"date": ctx.cal[i], "period": per, "j": j, "rank": rk[j], "f_sma20": bool(sma20[i, j]),
                 "f_n5_50": bool(n5_up[i]), "f_lowvol": bool(vol20[i, j] < vmed)}
            for up, dn in COMBOS:
                o, ret = first_cross(path, up, dn)
                r[f"out_{int(up * 100)}_{int(dn * 100)}"] = o
                r[f"ret_{int(up * 100)}_{int(dn * 100)}"] = ret - COST
            rows.append(r)
    E = pd.DataFrame(rows)
    groups = {"top 5": E["rank"] <= 5, "top 10": E["rank"] <= 10, "shortlist 25": E["rank"] <= 25}
    filters = {"none": None, "close > 20-day avg": "f_sma20", "Nifty 500 > 50-day avg": "f_n5_50",
               "20-day vol < shortlist median": "f_lowvol"}
    out = []
    for up, dn in COMBOS:
        c = f"{int(up * 100)}_{int(dn * 100)}"
        for g, gm in groups.items():
            for f, fc in filters.items():
                m = gm & (E[fc] if fc else True)
                for per in ("P1", "P2", "P3", "full"):
                    sub = E[m & ((E.period == per) if per != "full" else True)]
                    if not len(sub):
                        continue
                    o = sub[f"out_{c}"]
                    hits, stops = (o == "hit").sum(), (o == "stop").sum()
                    out.append({"target_stop": c.replace("_", "/"), "group": g, "filter": f, "period": per, "trades": len(sub),
                                "p_hit_first": hits / len(sub), "p_hit_of_decided": hits / (hits + stops) if hits + stops else np.nan,
                                "share_timeout": float((o == "timeout").mean()),
                                "exp_return_after_costs": float(sub[f"ret_{c}"].mean())})
    return pd.DataFrame(out)


def run_q15(r3):
    from .round3 import FINAL_OVER, RES, positions
    ctx = r3.ctx
    print("Q15 part A: +X% before -Y% ...", flush=True)
    A = part_a(ctx)
    A.to_csv(RES / "q15a_hit_rates.csv", index=False)
    five = A[(A.target_stop == "5/5") & A.period.isin(P3_)]
    best = five.groupby(["group", "filter"]).p_hit_first.min()
    build = bool((best >= 0.75).any())
    r3.save_choice("q15a", {"best_rule_5_5": " / ".join(best.idxmax()), "best_rule_min_p_P1P3": float(best.max()),
                            "build_portfolio": build})
    print(A[(A["filter"] == "none")].pivot_table(index=["target_stop", "group"], columns="period",
                                                 values=["p_hit_first", "exp_return_after_costs"]).round(3).to_string(), flush=True)
    print(f"  best 5/5 rule: {best.idxmax()} min p over P1-P3 {best.max():.1%} -> build portfolio: {build}", flush=True)
    print("Q15 part B: trailing stops ...", flush=True)
    rows, base = [], None
    specs = [("final: rank > 40 exit", dict(FINAL_OVER))] + \
            [(f"trailing {int(t * 100)}% from highest close, no rank exit", {**FINAL_OVER, "trail_pct": t, "no_rank_exit": True})
             for t in (0.20, 0.30, 0.40)]
    for lab, over in specs:
        rr, runs = table(r3.r2, lab, "Q15B", over=over)
        for r in rr:
            pre, post = runs[r["period"]]
            from .run import metrics
            m = metrics(pre, post, r3.cap)
            tr = [t for t in post["trades"] if t["reason"] != "tax"]
            gains = sum(t["pnl"] for t in tr if t["pnl"] > 0)
            P = positions(ctx, pre)
            pnl = np.sort([p["pnl"] for p in P])[::-1]
            r.update({"turnover_per_yr": m["turnover_per_yr"], "avg_hold_months": m["avg_hold_days"] / 30.44,
                      "share_realised_gains_long_term": sum(t["pnl"] for t in tr if t["pnl"] > 0 and t["term"] == "LT") / gains if gains else np.nan,
                      "top5pct_profit_share": float(pnl[:max(1, round(len(pnl) * 0.05))].sum() / pnl.sum()),
                      "positions": len(P), "open_at_end": len(pre["open"])})
        if base is None:
            base = rr
        else:
            b = {x["period"]: x["cagr_after_tax"] for x in base}
            ok = all(x["cagr_after_tax"] > b[x["period"]] for x in rr if x["period"] in P3_)
            r3.save_choice(f"q15b_adopt::{lab}", ok)
        rows += rr
    pd.DataFrame(r3.flag(rows)).to_csv(RES / "q15b_trailing.csv", index=False)
