"""SIP mix test: Nifty 500 vs Nifty500 Momentum 50 (requested 2026-11-29, after the trading project closed).

    python -m auditor sipmix          -> AUDIT/sip_mix/

Method (fixed before any result was seen):
  - ₹1 lakh on the first trading day of every month, from the window start to its end.
  - Fund NAV = TRI x (1 - annual cost)^(days / 365). Costs: Nifty 500 0.27%/yr (Motilal Oswal Nifty 500 Index Fund,
    AMFI 3-year tracking difference, Oct 2026); Momentum 50 0.50%/yr (the audit's assumption) until the sourced
    fund research replaces it (COSTS below).
  - Mixes 100/0, 70/30, 50/50, 0/100 (Nifty 500 / Momentum 50). The split is kept ONLY by directing each instalment to
    the holding(s) below target; nothing is ever sold before the end.
  - At the end everything is sold: FIFO lots; held > 365 days = long-term 12.5% above the ₹1.25 lakh exemption,
    otherwise short-term 20% (short-term losses net against long-term gains). One-off liquidation for every mix, no
    yearly harvesting (it would lower every mix's tax by a similar amount).
  - Per window: after-tax XIRR; worst fall of the mix (time-weighted); deepest loss vs money invested; share of days
    and longest stretch (years) the mix's value was below a 100% Nifty 500 SIP with the same instalments.
  - Windows: P1 2006-04 -> 2012, P2 2013 -> 2019, P3 2020 -> latest, full; plus every rolling 5- and 10-year SIP
    window starting at a month start (share of windows beating 100% Nifty 500 after tax, median, 10th pct, worst XIRR).
"""

import sqlite3

import numpy as np
import pandas as pd

from . import ROOT
from .index_compare import xirr
from .round2 import PERIODS

OUT = ROOT / "AUDIT" / "sip_mix"
DB = ROOT / "data" / "indices.db"
N500, MOM = "NIFTY 500", "NIFTY500 MOMENTUM 50"
COSTS = {N500: 0.0027, MOM: 0.0050}
MIXES = {"100% Nifty 500": (1.0, 0.0), "70/30": (0.7, 0.3), "50/50": (0.5, 0.5), "100% Momentum 50": (0.0, 1.0)}
TAX = {"ltcg": 0.125, "stcg": 0.20, "exempt": 125000.0}


def navs(costs=COSTS):
    con = sqlite3.connect(DB)
    df = pd.read_sql("SELECT name, date, value FROM tri WHERE name IN (?, ?)", con, params=(N500, MOM), parse_dates=["date"])
    T = df.pivot(index="date", columns="name", values="value").sort_index().dropna()
    days = (T.index - T.index[0]).days.to_numpy()
    return pd.DataFrame({k: T[k].to_numpy() * (1 - costs[k]) ** (days / 365.0) for k in (N500, MOM)}, index=T.index)


def allocate(values, weights, amount):
    """Instalment split that moves holdings toward target weights without selling."""
    values, weights = np.asarray(values, float), np.asarray(weights, float)
    total = values.sum() + amount
    need = np.maximum(0.0, weights * total - values)
    return amount * need / need.sum() if need.sum() > 0 else amount * weights


def after_tax_value(lots, nav_end, end, tax=TAX):
    """lots: list of (date, holding index, units, cost per unit). Sell all at nav_end -> value after tax."""
    lt = st = 0.0
    value = 0.0
    for d, h, u, c in lots:
        v = u * nav_end[h]
        value += v
        g = v - u * c
        if (end - d).days > 365:
            lt += g
        else:
            st += g
    if st < 0:
        lt, st = lt + st, 0.0
    t = tax["stcg"] * st + tax["ltcg"] * max(0.0, lt - tax["exempt"])
    return value - t


def simulate(N, weights, start, end, amount=100000.0):
    """N: daily fund NAVs (columns N500, MOM). -> dict with daily value, invested, twr index, after-tax XIRR, final."""
    N = N.loc[start:end]
    if len(N) < 30:
        return None
    firsts = N.groupby(N.index.to_period("M")).head(1).index
    units = np.zeros(2)
    lots, flows = [], []
    U = np.zeros((len(N), 2))
    inv = np.zeros(len(N))
    pos = {d: i for i, d in enumerate(N.index)}
    buy_at = {pos[d] for d in firsts}
    cum = 0.0
    nav = N.to_numpy()
    for i in range(len(N)):
        if i in buy_at:
            a = allocate(units * nav[i], weights, amount)
            for h in (0, 1):
                if a[h] > 0:
                    u = a[h] / nav[i, h]
                    units[h] += u
                    lots.append((N.index[i], h, u, nav[i, h]))
            cum += amount
            flows.append((N.index[i].date(), -amount))
        U[i] = units
        inv[i] = cum
    val = (U * nav).sum(axis=1)
    # time-weighted index: daily return of the holdings held at the previous close
    r = np.zeros(len(N))
    r[1:] = ((U[:-1] * nav[1:]).sum(axis=1) / np.maximum((U[:-1] * nav[:-1]).sum(axis=1), 1e-9)) - 1
    twr = np.cumprod(1 + r)
    final = after_tax_value(lots, nav[-1], N.index[-1])
    x = xirr(flows + [(N.index[-1].date(), final)])
    return {"dates": N.index, "value": val, "invested": inv, "twr": twr, "xirr": x, "final_after_tax": final}


def longest_true(mask, dates):
    best = cur = 0
    start = None
    best_span = 0.0
    for i, m in enumerate(mask):
        if m:
            if cur == 0:
                start = i
            cur += 1
            span = (dates[i] - dates[start]).days / 365.25
            best_span = max(best_span, span)
        else:
            cur = 0
    return best_span


def window_stats(res, base):
    v, inv = res["value"], res["invested"]
    ok = inv > 0
    behind = (v < base["value"] - 1e-6) & ok
    return {"xirr_after_tax": res["xirr"], "final_after_tax": res["final_after_tax"], "invested": float(inv[-1]),
            "worst_fall": float((res["twr"] / np.maximum.accumulate(res["twr"]) - 1).min()),
            "worst_loss_vs_invested": float((v[ok] / inv[ok] - 1).min()),
            "share_days_behind_n500": float(behind[ok].mean()), "longest_behind_years": longest_true(behind, res["dates"])}


def run_sipmix(costs=COSTS):
    OUT.mkdir(parents=True, exist_ok=True)
    N = navs(costs)
    N = N[N.index >= "2006-04-01"]
    rows = []
    for per, (s, e) in PERIODS.items():
        base = simulate(N, MIXES["100% Nifty 500"], s, e)
        for name, w in MIXES.items():
            res = simulate(N, w, s, e)
            rows.append({"window": per, "mix": name, **window_stats(res, base)})
    P = pd.DataFrame(rows)
    P.to_csv(OUT / "sip_mix_periods.csv", index=False)
    roll = []
    starts = N.groupby(N.index.to_period("M")).head(1).index
    for yrs in (5, 10):
        for s in starts:
            e = s + pd.DateOffset(years=yrs) - pd.Timedelta(days=1)
            if e > N.index[-1]:
                break
            base = simulate(N, MIXES["100% Nifty 500"], s, e)
            for name, w in MIXES.items():
                res = base if name == "100% Nifty 500" else simulate(N, w, s, e)
                roll.append({"years": yrs, "start": s.date(), "mix": name, "xirr": res["xirr"], "base_xirr": base["xirr"],
                             "worst_loss_vs_invested": float((res["value"][res["invested"] > 0] / res["invested"][res["invested"] > 0] - 1).min())})
    Rl = pd.DataFrame(roll)
    Rl.to_csv(OUT / "sip_mix_rolling.csv", index=False)
    S = Rl.groupby(["years", "mix"]).agg(windows=("xirr", "size"), median=("xirr", "median"),
                                         p10=("xirr", lambda x: x.quantile(0.10)), worst=("xirr", "min"),
                                         share_beating_n500=("xirr", lambda x: float((x > Rl.loc[x.index, "base_xirr"] + 1e-9).mean())),
                                         worst_loss_vs_invested=("worst_loss_vs_invested", "min")).reset_index()
    S.to_csv(OUT / "sip_mix_rolling_summary.csv", index=False)
    pd.set_option("display.width", 250)
    print(P.round(3).to_string(), flush=True)
    print(S.round(3).to_string(), flush=True)
    return P, S


def run_cost_sensitivity(mom_costs=(0.005, 0.010, 0.015)):
    """Same test with a higher Momentum 50 fund cost (tracking difference unknown until a fund is sourced)."""
    rows, roll = [], []
    for c in mom_costs:
        N = navs({N500: COSTS[N500], MOM: c})
        N = N[N.index >= "2006-04-01"]
        for per, (s, e) in PERIODS.items():
            base = simulate(N, MIXES["100% Nifty 500"], s, e)
            for name, w in MIXES.items():
                rows.append({"mom_cost": c, "window": per, "mix": name, "xirr_after_tax": simulate(N, w, s, e)["xirr"],
                             "n500_xirr_after_tax": base["xirr"]})
        starts = N.groupby(N.index.to_period("M")).head(1).index
        for yrs in (5, 10):
            for s in starts:
                e = s + pd.DateOffset(years=yrs) - pd.Timedelta(days=1)
                if e > N.index[-1]:
                    break
                base = simulate(N, MIXES["100% Nifty 500"], s, e)["xirr"]
                for name, w in MIXES.items():
                    if name != "100% Nifty 500":
                        x = simulate(N, w, s, e)["xirr"]
                        roll.append({"mom_cost": c, "years": yrs, "mix": name, "xirr": x, "gap": x - base})
    P = pd.DataFrame(rows)
    S = pd.DataFrame(roll).groupby(["mom_cost", "years", "mix"]).agg(
        median_gap=("gap", "median"), p10_gap=("gap", lambda g: g.quantile(0.10)), worst_gap=("gap", "min"),
        share_beating_n500=("gap", lambda g: float((g > 1e-9).mean()))).reset_index()
    OUT.mkdir(parents=True, exist_ok=True)
    P.to_csv(OUT / "sip_mix_cost_periods.csv", index=False)
    S.to_csv(OUT / "sip_mix_cost_rolling.csv", index=False)
    print(P.pivot_table(index=["mom_cost", "mix"], columns="window", values="xirr_after_tax").round(4).to_string())
    print(S.round(4).to_string(), flush=True)
    return P, S
