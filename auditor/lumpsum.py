"""Spare lump sum: invest now vs stagger over 3 months vs wait for a 10% fall (DECISIONS 0n, trials 76-77).

    python -m auditor lumpsum         -> AUDIT/lumpsum/

Rules fixed in DECISIONS 0n before any result was seen:
  - ₹1 lakh at each month's first trading day from 2006-04, into a 50/50 Nifty 500 fund / Momentum 50 fund
    (same NAVs as sip_mix: TRI less 0.27% / 0.50% a year), split 50/50 at each purchase, never rebalanced.
  - Money waiting to be invested earns 6.0% in a liquid fund, taxed at a 30% slab -> 4.2% a year after tax.
  - A: all at the start. B: 3 equal parts on the first trading day of months 1, 2, 3. C: after each close, if the
    50/50 daily-rebalanced index is >= 10% below its highest close of the last 252 trading days, buy everything at the
    next trading day's NAV; if that never happens within 12 months, buy everything at the 12-month date.
  - Value at the same end date (5 or 10 years), all sold: FIFO, >365 days 12.5% above ₹1.25 lakh, else 20%.
"""

import json

import numpy as np
import pandas as pd

from . import ROOT
from .sip_mix import MOM, N500, after_tax_value, navs

OUT = ROOT / "AUDIT" / "lumpsum"
AMOUNT = 100000.0
CASH_AFTER_TAX = 0.06 * (1 - 0.30)
FALL = 0.10
LOOKBACK = 252
DEADLINE_MONTHS = 12
STARTS_FROM = "2006-04-01"


def mix_fall(N):
    """Drop of the 50/50 daily-rebalanced fund index below its highest close of the last 252 trading days."""
    r = N.pct_change().fillna(0.0).mean(axis=1)
    idx = (1 + r).cumprod()
    return (idx / idx.rolling(LOOKBACK, min_periods=LOOKBACK).max() - 1).to_numpy()


def first_on_or_after(D, when):
    i = int(D.searchsorted(when))
    return i if i < len(D) else None


def plan(strategy, D, s, fall):
    """-> list of (day index, share of the money) for one start index s."""
    if strategy == "A":
        return [(s, 1.0)]
    if strategy == "B":
        out = [(s, 1 / 3)]
        for m in (1, 2):
            i = first_on_or_after(D, (D[s].to_period("M") + m).to_timestamp())
            out.append((i, 1 / 3))
        return out
    deadline = first_on_or_after(D, D[s] + pd.DateOffset(months=DEADLINE_MONTHS))
    for i in range(s, deadline):
        if fall[i] <= -FALL + 1e-12:
            return [(i + 1, 1.0)]
    return [(deadline, 1.0)]


def value_after_tax(buys, D, nav, s, e):
    lots = []
    for i, share in buys:
        amt = AMOUNT * share * (1 + CASH_AFTER_TAX) ** ((D[i] - D[s]).days / 365.0)
        for h in (0, 1):
            lots.append((D[i], h, amt * 0.5 / nav[i, h], nav[i, h]))
    return after_tax_value(lots, nav[e], D[e])


def period_of(d):
    return "P1" if d < pd.Timestamp("2013-01-01") else ("P2" if d < pd.Timestamp("2020-01-01") else "P3")


def run_lumpsum():
    OUT.mkdir(parents=True, exist_ok=True)
    N = navs()[[N500, MOM]]
    D, nav, fall = N.index, N.to_numpy(), mix_fall(N)
    starts = [D.get_loc(d) for d in N[N.index >= STARTS_FROM].groupby(N[N.index >= STARTS_FROM].index.to_period("M")).head(1).index]
    rows = []
    for yrs in (5, 10):
        for s in starts:
            e = int(D.searchsorted(D[s] + pd.DateOffset(years=yrs), side="right")) - 1
            if D[s] + pd.DateOffset(years=yrs) > D[-1]:
                break
            row = {"years": yrs, "start": D[s].date(), "period": period_of(D[s]), "fall_at_start": fall[s]}
            for k in "ABC":
                buys = plan(k, D, s, fall)
                row[k] = value_after_tax(buys, D, nav, s, e)
                if k == "C":
                    row["C_wait_days"] = (D[buys[0][0]] - D[s]).days
                    row["C_deadline"] = buys[0][0] == first_on_or_after(D, D[s] + pd.DateOffset(months=DEADLINE_MONTHS))
            rows.append(row)
    R = pd.DataFrame(rows)
    for k in "BC":
        R[f"{k}_minus_A"] = R[k] - R["A"]
    R.to_csv(OUT / "lumpsum_starts.csv", index=False)

    summ = []
    for yrs in (5, 10):
        for grp, G in [("all", R[R.years == yrs])] + [(p, g) for p, g in R[R.years == yrs].groupby("period")] + \
                [("start 5-15% below 1y high", R[(R.years == yrs) & (R.fall_at_start <= -0.05) & (R.fall_at_start >= -0.15)])]:
            if len(G) == 0:
                continue
            for k in "BC":
                d = G[f"{k}_minus_A"]
                summ.append({"years": yrs, "group": grp, "strategy": k, "starts": len(G), "median_A": G["A"].median(),
                             "share_beating_A": float((d > 0).mean()), "median_diff": d.median(), "worst_diff": d.min(),
                             "best_diff": d.max()})
    S = pd.DataFrame(summ)
    S.to_csv(OUT / "lumpsum_summary.csv", index=False)

    def med(yrs, per, k):
        g = R[(R.years == yrs) & (R.period == per)][f"{k}_minus_A"]
        return float(g.median()) if len(g) else None

    verdict = {}
    for k in "BC":
        r10 = R[R.years == 10]
        share = float((r10[f"{k}_minus_A"] > 0).mean())
        meds = {"P1": med(10, "P1", k), "P2": med(10, "P2", k), "P3": med(5, "P3", k)}
        ok = share >= 0.60 and all(v is not None and v > 0 for v in meds.values())
        verdict[k] = {"share_beating_A_10y": share, "median_diff_by_period": meds, "pass": ok}
    C10 = R[R.years == 10]
    verdict["C_wait"] = {"median_days": float(R.C_wait_days.median()), "share_deadline": float(R.C_deadline.mean()),
                         "share_immediate_10y": float((C10.C_wait_days <= 5).mean())}
    verdict["fall_now"] = {"date": str(D[-1].date()), "mix_below_1y_high": float(fall[-1])}
    (OUT / "verdict.json").write_text(json.dumps(verdict, indent=2))
    pd.set_option("display.width", 250)
    print(S.round(3).to_string(), flush=True)
    print(json.dumps(verdict, indent=2))
    return R, S, verdict
