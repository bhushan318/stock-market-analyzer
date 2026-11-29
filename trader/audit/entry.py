"""Audit round 3, Q12: can global cues or dips improve entry prices? (buys of the final configuration only)

    python -m trader audit r3 q12

Fixed before running (owner's brief). The stock bought at a monthly rebalance is unchanged; only the buy's timing and
price change, inside a window of 5 sessions starting the day after the decision; waiting cash earns the liquid rate
(engine). Exits unchanged.
  a base      buy at the day-1 open (current rule)
  b dip       buy at the open of the first window day on which the previous S&P 500 session fell > 1% or the
              Nifty 500 opens > 0.5% below its previous close; otherwise at the day-5 open
  c limit     limit 1.5% below the decision-day close, valid 5 days; filled when the day's low reaches it, at the lower
              of open and limit (no slippage); otherwise bought at the day-5 close (with slippage)
  d split     half as a, half as c
Information timing (assumptions):
  - "previous S&P 500 session" for Indian session d = the last S&P 500 session with a US date before d (it closes
    ~01:30-02:30 IST, before the Indian open)
  - the Nifty 500 open is treated as known when the at-the-open order is placed (the pre-open auction sets it at
    ~09:08 IST); this is slightly optimistic for b
  - the Nikkei morning move was fetched but no pre-registered variant uses it
Decision rule (fixed in the brief): a variant is adopted only if it beats a after tax in P1, P2 and P3.
"""

import numpy as np
import pandas as pd

from .fetch import connect
from .round2 import P3_, PERIODS, table


def dip_days(ctx):
    cal = ctx.cal
    con = connect()
    sp = pd.read_sql("SELECT date, close FROM global_hist WHERE ticker='^GSPC' ORDER BY date", con, parse_dates=["date"])
    sp["ret"] = sp.close / sp.close.shift(1) - 1
    # for Indian session d: last S&P session strictly before d's date
    k = np.searchsorted(sp.date.values, cal.values, side="left") - 1
    sp_drop = np.where(k >= 1, sp.ret.to_numpy()[np.clip(k, 0, None)] < -0.01, False)
    nx = pd.read_sql("SELECT date, open, close FROM index_ohlc WHERE name='NIFTY 500' ORDER BY date", con,
                     parse_dates=["date"]).set_index("date").reindex(cal)
    gap = (nx.open / nx.close.shift(1) - 1).to_numpy()
    n5_gap = np.nan_to_num(gap, nan=0.0) < -0.005
    return sp_drop | n5_gap, sp_drop, n5_gap


def run_q12(r3):
    from .round3 import FINAL_OVER, RES
    ctx = r3.ctx
    X = ctx.X
    dip, sp_drop, n5_gap = dip_days(ctx)
    D_extra = {"DIP": dip, "L": X["L"]}
    O, C = X["O"], ctx.base_D["C"]
    slip = ctx.a["slippage"]
    labels = {"open": "a base: day-1 open", "dip": "b global dip (S&P -1% / Nifty 500 gap -0.5%)",
              "limit": "c limit 1.5% below decision close", "split": "d split: half a, half c"}
    rows, base = [], None
    for kind, lab in labels.items():
        rr, runs = table(r3.r2, lab, "Q12", over={**FINAL_OVER, "entry": kind}, D_extra=D_extra)
        for r in rr:
            post = runs[r["period"]][1]
            F = pd.DataFrame(post["fills"], columns=["dec", "j", "fi", "px", "frac", "kind", "fallback"])
            T = len(ctx.cal)
            F = F[F.dec + 5 < T]
            ref = O[F.dec + 1, F.j] * (1 + slip)
            F["rel"] = F.px.to_numpy() / ref - 1
            g = F.groupby(["dec", "j"])
            buys = g.apply(lambda x: pd.Series({"rel": (x.rel * x.frac).sum() / x.frac.sum(),
                                                 "fallback_share": (x.frac * x.fallback).sum() / x.frac.sum()}))
            keys = np.array(list(buys.index))
            ran = C[keys[:, 0] + 5, keys[:, 1]] / O[keys[:, 0] + 1, keys[:, 1]] - 1 > 0.03 if len(keys) else np.array([])
            r.update({"buys": len(buys), "avg_entry_vs_day1_open": float(buys.rel.mean()) if len(buys) else np.nan,
                      "median_entry_vs_day1_open": float(buys.rel.median()) if len(buys) else np.nan,
                      "share_filled_early": float(1 - buys.fallback_share.mean()) if kind != "open" else np.nan,
                      "share_at_day5": float(buys.fallback_share.mean()) if kind != "open" else np.nan,
                      "share_ran_away_gt3pct": float(np.mean(ran)) if len(ran) else np.nan})
        if base is None:
            base = rr
        else:
            b = {x["period"]: x["cagr_after_tax"] for x in base}
            ok = all(x["cagr_after_tax"] > b[x["period"]] for x in rr if x["period"] in P3_)
            for x in rr:
                x["beats_base_P1_P2_P3"] = ok
            r3.save_choice(f"q12_adopt::{kind}", ok)
        rows += rr
    i0 = ctx.span(*PERIODS["full"])[0]
    pd.DataFrame(rows).to_csv(RES / "q12_entry.csv", index=False)
    pd.DataFrame([{"dip_day_share": float(dip[i0:].mean()), "sp500_drop_gt1pct_share": float(sp_drop[i0:].mean()),
                   "nifty500_gap_lt_minus05pct_share": float(n5_gap[i0:].mean())}]).to_csv(RES / "q12_dip_days.csv", index=False)
    print("  " + "; ".join(f"{k}={v}" for k, v in r3.choices.items() if k.startswith("q12")), flush=True)
