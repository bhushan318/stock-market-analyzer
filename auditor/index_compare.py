"""Index comparison for the SIP decision: Nifty 500 vs size, factor and sector indices (requested 2026-11-29).

    python -m auditor indices         -> AUDIT/index_comparison/

Total-return indices from niftyindices.com (data/indices.db, separate from audit.db). Common window 2006-04 -> latest,
periods P1/P2/P3 as in the audit. Everything is GROSS of fund costs and tax (an index fund's TER, 0.05-1%/yr, and
LTCG come off every row; they are not modelled because no sourced TER exists for every index fund).
Per index: lump-sum CAGR, volatility, max drawdown, worst calendar year, ₹1 lakh/month SIP XIRR, rolling 5/10-year
CAGR (median, worst), share of rolling 5-year windows ahead of Nifty 500, correlation with Nifty 500, and the same
edge-probability gate as the trading audit (bootstrap, deflated Sharpe over all indices compared, skeptical prior).
Picking the index that did best in the past is itself a selection: the deflated number accounts for that.
"""

import json
import sqlite3
import time
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

from . import ROOT
from .edge import deflated_sr, excess_stats, posterior, stationary_bootstrap_means
from .round2 import PERIODS

OUT = ROOT / "AUDIT" / "index_comparison"
DB = ROOT / "data" / "indices.db"
BASE = "NIFTY 500"
GROUPS = {
    "size": ["NIFTY 50", "NIFTY NEXT 50", "NIFTY 100", "NIFTY MIDCAP 150", "NIFTY SMALLCAP 250"],
    "factor": ["NIFTY500 MOMENTUM 50", "NIFTY200 MOMENTUM 30", "NIFTY100 LOW VOLATILITY 30", "NIFTY200 QUALITY 30",
               "NIFTY500 VALUE 50", "NIFTY ALPHA 50", "NIFTY50 EQUAL WEIGHT"],
    "sector": ["NIFTY BANK", "NIFTY PRIVATE BANK", "NIFTY PSU BANK", "NIFTY FINANCIAL SERVICES", "NIFTY IT", "NIFTY FMCG",
               "NIFTY PHARMA", "NIFTY AUTO", "NIFTY METAL", "NIFTY ENERGY", "NIFTY OIL & GAS", "NIFTY INFRASTRUCTURE",
               "NIFTY CONSUMER DURABLES", "NIFTY COMMODITIES", "NIFTY MNC", "NIFTY PSE", "NIFTY SERVICES SECTOR"],
}
EXCLUDED = {"NIFTY REALTY": "no TRI before 2007", "NIFTY MEDIA": "no TRI before 2006", "NIFTY INDIA CONSUMPTION": "short history",
            "NIFTY CPSE": "short history", "NIFTY HEALTHCARE INDEX": "no TRI on niftyindices"}
START = "2006-04-01"


def tri_window(session, name, a, b, tries=3):
    from .fetch import NIFTY
    j = "{'name':'%s','startDate':'%s','endDate':'%s','indexName':'%s'}" % (name, a.strftime("%d-%b-%Y"), b.strftime("%d-%b-%Y"), name)
    for k in range(tries):
        try:
            r = session.post(f"{NIFTY}/BackPage/getTotalReturnIndexString", data=json.dumps({"cinfo": j}),
                             headers={"Content-Type": "application/json; charset=utf-8"}, timeout=40)
            out = []
            for x in json.loads(r.text):
                d = (x.get("Date") or x.get("HistoricalDate") or "").strip()
                out.append((name, datetime.strptime(d, "%d %b %Y").date().isoformat(), float(str(x["TotalReturnsIndex"]).replace(",", ""))))
            return out
        except Exception:  # noqa: BLE001
            time.sleep(3 * 2 ** k)
    raise RuntimeError(f"niftyindices TRI failed: {name} {a}..{b}")


def fetch(names, start=date(2005, 4, 1)):
    from .fetch import _nifty_session
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS tri (name TEXT, date TEXT, value REAL, PRIMARY KEY (name, date))")
    s = _nifty_session()
    for n in names:
        last = con.execute("SELECT MAX(date) FROM tri WHERE name=?", (n,)).fetchone()[0]
        a = date.fromisoformat(last) if last else start
        while a < date.today():
            b = min(date.today(), a + timedelta(days=360))
            con.executemany("INSERT OR REPLACE INTO tri VALUES (?,?,?)", tri_window(s, n, a, b))
            con.commit()
            a = b + timedelta(days=1)
            time.sleep(1.0)
        print(f"  {n}: to {con.execute('SELECT MAX(date) FROM tri WHERE name=?', (n,)).fetchone()[0]}", flush=True)
    return con


def load(con):
    df = pd.read_sql("SELECT name, date, value FROM tri", con, parse_dates=["date"])
    return df.pivot(index="date", columns="name", values="value").sort_index()


# ---------------------------------------------------------------- pure metrics

def cagr(s):
    s = s.dropna()
    yrs = (s.index[-1] - s.index[0]).days / 365.25
    return float((s.iloc[-1] / s.iloc[0]) ** (1 / yrs) - 1) if yrs > 0 else np.nan


def max_dd(s):
    s = s.dropna()
    return float((s / s.cummax() - 1).min())


def worst_year(s):
    y = s.dropna().groupby(s.dropna().index.year).last()
    r = y.pct_change().dropna()
    return (float(r.min()), int(r.idxmin())) if len(r) else (np.nan, None)


def xirr(flows):
    """[(date, amount)] -> annual rate by bisection (investments negative, final value positive)."""
    t0 = flows[0][0]
    ts = np.array([(d - t0).days / 365.0 for d, _ in flows])
    cs = np.array([a for _, a in flows])
    f = lambda r: float((cs / (1 + r) ** ts).sum())  # noqa: E731
    lo, hi = -0.99, 5.0
    if f(lo) * f(hi) > 0:
        return np.nan
    for _ in range(200):
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if f(lo) * f(mid) <= 0 else (mid, hi)
    return (lo + hi) / 2


def sip_xirr(s, amount=100000.0):
    """₹amount on the first trading day of each month; value at the last date. -> XIRR."""
    s = s.dropna()
    firsts = s.groupby(s.index.to_period("M")).head(1)
    units = (amount / firsts).sum()
    flows = [(d.date(), -amount) for d in firsts.index] + [(s.index[-1].date(), float(units * s.iloc[-1]))]
    return xirr(flows)


def rolling_cagr(m, years):
    """m: month-end values -> rolling `years` CAGR series."""
    k = 12 * years
    return (m / m.shift(k)) ** (1 / years) - 1


# ---------------------------------------------------------------- study

def run_indices(fetch_data=True):
    OUT.mkdir(parents=True, exist_ok=True)
    names = [BASE] + [n for g in GROUPS.values() for n in g]
    con = fetch(names) if fetch_data else sqlite3.connect(DB)
    T = load(con)
    T = T[T.index >= START]
    M = T.groupby(T.index.to_period("M")).last()
    M.index = M.index.to_timestamp("M")
    rets = M.pct_change().dropna(how="all")
    rows = []
    for grp, lst in [("baseline", [BASE])] + list(GROUPS.items()):
        for n in lst:
            if n not in T or T[n].dropna().index[0] > pd.Timestamp("2006-04-30"):
                continue
            r = {"group": grp, "index": n}
            for per, (s, e) in PERIODS.items():
                sub = T[n].loc[s:e] if e else T[n].loc[s:]
                r[f"cagr_{per}"] = cagr(sub)
                r[f"sip_xirr_{per}"] = sip_xirr(sub)
            full = T[n].dropna()
            r["vol"] = float(full.pct_change().std() * np.sqrt(250))
            r["max_dd"] = max_dd(full)
            r["worst_year"], r["worst_year_which"] = worst_year(full)
            for yrs in (5, 10):
                rc = rolling_cagr(M[n], yrs).dropna()
                r[f"roll{yrs}_median"], r[f"roll{yrs}_worst"] = float(rc.median()), float(rc.min())
            ex5 = (rolling_cagr(M[n], 5) - rolling_cagr(M[BASE], 5)).dropna()
            r["share_5y_windows_ahead"] = float((ex5 > 0).mean()) if n != BASE else np.nan
            r["corr_monthly"] = float(rets[n].corr(rets[BASE]))
            rows.append(r)
    R = pd.DataFrame(rows)
    # edge vs Nifty 500 (gross), deflated over every index compared
    comp = [n for n in R["index"] if n != BASE]
    X = {n: (rets[n] - rets[BASE]).dropna().to_numpy() for n in comp}
    irs = np.array([excess_stats(x)["ir"] for x in X.values()])
    var_m = float(np.var(irs, ddof=1)) / 12
    ed = []
    for n, x in X.items():
        st = excess_stats(x)
        b = stationary_bootstrap_means(x, 6, 10000, seed=11)
        d = deflated_sr(x, var_m, len(X))
        p = posterior(st["mean_excess"], float(b.std(ddof=1)))
        ed.append({"index": n, "excess_vs_n500": st["mean_excess"], "tracking_error": st["tracking_error"], "ir": st["ir"],
                   "boot_p_gt_0": float((b > 0).mean()), "dsr": d["dsr"], "bayes_p_gt_0": p["p_gt_0"],
                   "gate": min(d["dsr"], p["p_gt_0"])})
    E = pd.DataFrame(ed)
    R = R.merge(E, on="index", how="left")
    R.to_csv(OUT / "index_comparison.csv", index=False)
    print(R[["group", "index", "cagr_full", "sip_xirr_full", "max_dd", "roll5_worst", "share_5y_windows_ahead", "gate"]]
          .round(3).to_string(), flush=True)
    return R, len(X), (M.index[0], M.index[-1])
