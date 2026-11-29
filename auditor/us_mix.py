"""US slice in the monthly SIP (rules fixed in AUDIT/us_mix/PREREGISTRATION.md before the data was downloaded).

    python -m auditor usmix      -> AUDIT/us_mix/
"""

import sqlite3

import numpy as np
import pandas as pd

from . import ROOT
from .index_compare import xirr
from .round2 import PERIODS
from .sip_mix import allocate, longest_true
from .us_data import clean_fx, load

OUT = ROOT / "AUDIT" / "us_mix"
DB = ROOT / "data" / "indices.db"
FX_SPREAD = 0.005
SLAB = 0.30
# name: (group, annual cost incl. dividend-tax drag)
FUNDS = {"N500": ("in", 0.0027), "MOM50": ("in", 0.0050),
         "SP500": ("us", 0.0003 + SLAB * 0.017), "NDX100": ("us", 0.0020 + SLAB * 0.008),
         "MTUM": ("us", 0.0015 + SLAB * 0.012)}
MIXES = {"100% Nifty 500": {"N500": 1.0},
         "80/20 N500/S&P 500": {"N500": 0.8, "SP500": 0.2},
         "70/30 N500/S&P 500": {"N500": 0.7, "SP500": 0.3},
         "70/30 N500/Nasdaq 100": {"N500": 0.7, "NDX100": 0.3},
         "50/50 N500/Momentum 50": {"N500": 0.5, "MOM50": 0.5},
         "40/40/20 N500/Mom50/S&P": {"N500": 0.4, "MOM50": 0.4, "SP500": 0.2}}
MTUM_MIXES = {"100% Nifty 500": {"N500": 1.0}, "70/30 N500/S&P 500": {"N500": 0.7, "SP500": 0.3},
              "70/30 N500/MTUM": {"N500": 0.7, "MTUM": 0.3}}
PRIMARY = ["80/20 N500/S&P 500", "70/30 N500/S&P 500"]
TAX = {"in": {"lt_days": 365, "lt": 0.125, "st": 0.20, "exempt": 125000.0},
       "us": {"lt_days": 730, "lt": 0.125, "st": SLAB, "exempt": 0.0}}


def gross_inr():
    """Daily rupee gross series on Indian trading days: N500, MOM50 TRI; SP500, NDX100, MTUM in INR."""
    con = sqlite3.connect(DB)
    df = pd.read_sql("SELECT name, date, value FROM tri WHERE name IN ('NIFTY 500', 'NIFTY500 MOMENTUM 50')", con,
                     parse_dates=["date"])
    T = df.pivot(index="date", columns="name", values="value").sort_index().dropna()
    T = T.rename(columns={"NIFTY 500": "N500", "NIFTY500 MOMENTUM 50": "MOM50"})
    U = load()
    fx, _ = clean_fx(U["USDINR"])
    us = pd.DataFrame({"SP500": U["SP500TR"], "NDX100": U["QQQ"], "MTUM": U["MTUM"]})
    allx = T.index.union(us.index).union(fx.index)
    us = us.reindex(allx).ffill(limit=5).reindex(T.index)
    # Yahoo USD/INR has gaps (e.g. 2008-08-01 -> 08-25): straight-line in time across gaps up to 40 days
    f = fx.reindex(allx).interpolate(method="time", limit=40, limit_area="inside").ffill(limit=5).reindex(T.index)
    return pd.concat([T, us.mul(f, axis=0)], axis=1)


def navs(G, funds=FUNDS):
    days = (G.index - G.index[0]).days.to_numpy()
    return pd.DataFrame({k: G[k].to_numpy() * (1 - funds[k][1]) ** (days / 365.0) for k in G.columns if k in funds},
                        index=G.index)


def after_tax(lots, nav_end, end, groups, tax=TAX, fx=FX_SPREAD):
    """lots: (date, holding, units, cost per unit incl. spread). US holdings lose the spread again on the sale.
    Losses net within each group only."""
    gain = {g: {"lt": 0.0, "st": 0.0} for g in tax}
    value = 0.0
    for d, h, u, c in lots:
        g = groups[h]
        v = u * nav_end[h] * (1 - fx if g == "us" else 1.0)
        value += v
        gain[g]["lt" if (end - d).days > tax[g]["lt_days"] else "st"] += v - u * c
    t = 0.0
    for g, x in gain.items():
        st, lt = x["st"], x["lt"]
        if st < 0:
            lt, st = lt + st, 0.0
        t += max(st, 0) * tax[g]["st"] + max(lt - tax[g]["exempt"], 0) * tax[g]["lt"]
    return value - t


def simulate(N, mix, start, end, amount=100000.0, funds=FUNDS, fx=FX_SPREAD):
    N = N.loc[start:end, list(mix)].dropna()
    if len(N) < 30:
        return None
    names = list(mix)
    w = np.array([mix[k] for k in names])
    groups = [funds[k][0] for k in names]
    nav = N.to_numpy()
    firsts = set(N.groupby(N.index.to_period("M")).head(1).index)
    units = np.zeros(len(names))
    lots, flows = [], []
    U = np.zeros((len(N), len(names)))
    inv = np.zeros(len(N))
    cum = 0.0
    for i, d in enumerate(N.index):
        if d in firsts:
            a = allocate(units * nav[i], w, amount)
            for h in range(len(names)):
                if a[h] > 0:
                    eff = a[h] * (1 - fx if groups[h] == "us" else 1.0)
                    u = eff / nav[i, h]
                    units[h] += u
                    lots.append((d, h, u, a[h] / u))
            cum += amount
            flows.append((d.date(), -amount))
        U[i] = units
        inv[i] = cum
    val = (U * nav).sum(axis=1)
    r = np.zeros(len(N))
    r[1:] = (U[:-1] * nav[1:]).sum(axis=1) / np.maximum((U[:-1] * nav[:-1]).sum(axis=1), 1e-9) - 1
    twr = np.cumprod(1 + r)
    final = after_tax(lots, nav[-1], N.index[-1], groups)
    return {"dates": N.index, "value": val, "invested": inv, "twr": twr, "final": final,
            "xirr": xirr(flows + [(N.index[-1].date(), final)])}


def worst_fall(res):
    return float((res["twr"] / np.maximum.accumulate(res["twr"]) - 1).min())


def stats(res, base):
    v, inv = res["value"], res["invested"]
    ok = inv > 0
    behind = (v < base["value"] - 1e-6) & ok
    return {"xirr_after_tax": res["xirr"], "final_after_tax": res["final"], "invested": float(inv[-1]),
            "worst_fall": worst_fall(res), "worst_loss_vs_invested": float((v[ok] / inv[ok] - 1).min()),
            "share_days_behind_n500": float(behind[ok].mean()), "longest_behind_years": longest_true(behind, res["dates"])}


def rolling(N, mixes, years, start):
    sub = N.loc[start:]
    starts = sub.groupby(sub.index.to_period("M")).head(1).index
    rows = []
    for s in starts:
        e = s + pd.DateOffset(years=years) - pd.Timedelta(days=1)
        if e > N.index[-1]:
            break
        base = simulate(N, mixes["100% Nifty 500"], s, e)
        for name, m in mixes.items():
            if name == "100% Nifty 500":
                continue
            x = simulate(N, m, s, e)
            rows.append({"years": years, "start": s.date(), "mix": name, "xirr": x["xirr"], "gap": x["xirr"] - base["xirr"],
                         "worst_fall": worst_fall(x), "base_worst_fall": worst_fall(base)})
    return rows


def summarise(R):
    return R.groupby(["years", "mix"]).agg(
        windows=("gap", "size"), median_xirr=("xirr", "median"), median_gap=("gap", "median"),
        p10_gap=("gap", lambda g: g.quantile(0.1)), worst_gap=("gap", "min"),
        share_beating_n500=("gap", lambda g: float((g > 1e-9).mean()))).reset_index()


def verdict(full_rows, S10):
    out = {}
    base_fall = full_rows["100% Nifty 500"]["worst_fall"]
    for m in PRIMARY:
        s = S10[S10.mix == m].iloc[0]
        ret = s.share_beating_n500 >= 0.80
        risk = s.median_gap >= -0.005 and full_rows[m]["worst_fall"] >= base_fall + 0.05
        out[m] = {"return_pass": bool(ret), "risk_pass": bool(risk), "pass": bool(ret or risk)}
    return out


def run_usmix():
    OUT.mkdir(parents=True, exist_ok=True)
    N = navs(gross_inr())
    N = N[N.index >= "2006-04-01"]
    main = N.drop(columns=["MTUM"])
    rows, full = [], {}
    for per, (s, e) in PERIODS.items():
        base = simulate(main, MIXES["100% Nifty 500"], s, e)
        for name, m in MIXES.items():
            st = stats(simulate(main, m, s, e), base)
            rows.append({"window": per, "mix": name, **st})
            if per == "full":
                full[name] = st
    P = pd.DataFrame(rows)
    P.to_csv(OUT / "us_mix_periods.csv", index=False)
    R = pd.DataFrame(rolling(main, MIXES, 5, "2006-04-01") + rolling(main, MIXES, 10, "2006-04-01"))
    R.to_csv(OUT / "us_mix_rolling.csv", index=False)
    S = summarise(R)
    S.to_csv(OUT / "us_mix_rolling_summary.csv", index=False)
    # MTUM: from its first full month (descriptive only)
    m0 = N["MTUM"].dropna().index[0] + pd.offsets.MonthBegin(1)
    Nm = N.loc[m0:]
    base = simulate(Nm, MTUM_MIXES["100% Nifty 500"], m0, Nm.index[-1])
    Pm = pd.DataFrame([{"window": f"{m0.date()} ->", "mix": k, **stats(simulate(Nm, v, m0, Nm.index[-1]), base)}
                       for k, v in MTUM_MIXES.items()])
    Sm = summarise(pd.DataFrame(rolling(Nm, MTUM_MIXES, 5, m0)))
    Pm.to_csv(OUT / "us_mix_mtum_periods.csv", index=False)
    Sm.to_csv(OUT / "us_mix_mtum_rolling.csv", index=False)
    V = verdict(full, S[S.years == 10])
    pd.set_option("display.width", 250)
    for df in (P, S, Pm, Sm):
        print(df.round(4).to_string(), flush=True)
    print("VERDICT:", V, flush=True)
    return P, S, V
