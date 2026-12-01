"""Round 2, question 9: point-in-time fundamental buy filters on top of the best Q2 configuration.

Inputs (fundamentals.load_quarters): standalone quarterly filings as first filed (restatements ignored),
usable from the first decision whose 20:00 IST is at/after the filing time.
Per decision date and stock:
  TTM net profit  = sum of the latest 4 available quarters, which must be consecutive and the latest must
                    end within 270 days of the decision (else missing)
  equity          = latest filed total equity (half-yearly balance sheet, 2018 ->) or paid-up + reserves
                    (old format, reported with annual results), at most 15 months old
  debt            = latest filed borrowings (current + non-current; banks: Borrowings), at most 15 months old
  assets          = latest filed total assets (for financials' ROA)
  market cap      = adjusted close(t) x shares(filing) / M(filing), shares = paid-up capital / face value
  P/E             = market cap / TTM net profit (negative when TTM loss)
Financials = bank-format filer (NSE "bank" flag) or today's industry label "Financial Services".
Missing inputs never exclude a stock (filter applies only where the data exist); coverage per year is
reported and a period is run only if every year in it has >= 80% coverage for that filter.
"""

import numpy as np
import pandas as pd

from .fundamentals import load_quarters
from .round2 import PERIODS, RES, P3_, cfg_n, drawdown, stress, table, yearly

FIN_LABELS = {"Financial Services"}
FILTERS = {"a": "a profitability: TTM net profit >= 0",
           "b": "b quality: D/E <= 1.5 and ROE >= 10% (financials: ROA >= 1%)",
           "c": "c valuation: P/E > 0 and <= 3 x sector median",
           "d": "d = a + b"}


def build(st):
    """-> dict of (K x N) arrays on decision dates: np_ttm, equity, debt, assets, mcap, pe, fin, + quarters table."""
    ctx = st.ctx
    X = ctx.X
    dec, _ = ctx.S("monthly")
    tdec = ctx.cal[dec] + pd.Timedelta(hours=ctx.a["decision_hour"])
    syms = list(X["syms"])
    col = {s: k for k, s in enumerate(syms)}
    K, N = len(dec), len(syms)
    out = {k: np.full((K, N), np.nan) for k in ("np_ttm", "equity", "debt", "assets", "shares_over_m")}
    fin = np.zeros(N, bool)
    Q = load_quarters()
    Q = Q[Q.symbol.isin(col)]
    M = X["M"]
    cal = ctx.cal
    for s, g in Q.groupby("symbol"):
        j = col[s]
        g = g.sort_values("filed")
        if (g.bank == "B").any():
            fin[j] = True
        fl = g.filed.to_numpy()
        pe_ = g.period_end.to_numpy()
        npv, eq, de, asv = g.np.to_numpy(float), g.equity.to_numpy(float), g.debt.to_numpy(float), g.assets.to_numpy(float)
        pu, fv, rs = g.paidup.to_numpy(float), g.face.to_numpy(float), g.reserves.to_numpy(float)
        eq_old = np.where(np.isnan(eq) & ~np.isnan(rs) & ~np.isnan(pu), pu + rs, eq)
        ifl = np.minimum(cal.searchsorted(g.filed.dt.normalize().to_numpy()), len(cal) - 1)
        for k, t in enumerate(tdec):
            av = np.where(fl <= np.datetime64(t))[0]
            if len(av) == 0:
                continue
            # TTM: latest 4 quarters by period end among available filings
            o = av[np.argsort(pe_[av])]
            last4 = o[-4:]
            if len(last4) == 4:
                pe4 = pe_[last4].astype("datetime64[D]").astype(np.int64)
                gaps = np.diff(pe4)
                if (gaps >= 80).all() and (gaps <= 100).all() and (np.datetime64(t, "D") - pe_[last4[-1]].astype("datetime64[D]")).astype(int) <= 270 \
                        and not np.isnan(npv[last4]).any():
                    out["np_ttm"][k, j] = npv[last4].sum()
            lim = np.datetime64(t, "D") - np.timedelta64(456, "D")
            recent = o[pe_[o].astype("datetime64[D]") >= lim]
            for key, arr in (("equity", eq_old), ("debt", de), ("assets", asv)):
                v = recent[~np.isnan(arr[recent])]
                if len(v):
                    out[key][k, j] = arr[v[-1]]
            v = recent[~np.isnan(pu[recent]) & ~np.isnan(fv[recent]) & (fv[recent] > 0)]
            if len(v):
                q = v[-1]
                out["shares_over_m"][k, j] = (pu[q] / fv[q]) / M[ifl[q], j]
    sec = np.asarray(X["sector"], dtype=object)
    fin |= np.array([x in FIN_LABELS for x in sec])
    C = X["C"][dec]
    mcap = C * out["shares_over_m"]
    pe = mcap / out["np_ttm"]
    out.update({"mcap": mcap, "pe": pe, "fin": fin, "dec": dec, "Q": Q})
    return out


def masks(st, F):
    """-> {filter: (buy_ok K x N, covered K x N)}."""
    X = st.ctx.X
    sec = np.asarray(X["sector"], dtype=object)
    fin = F["fin"][None, :]
    npt, eq, de, asv, pe = F["np_ttm"], F["equity"], F["debt"], F["assets"], F["pe"]
    with np.errstate(invalid="ignore", divide="ignore"):
        roe = np.where(eq > 0, npt / eq, np.nan)
        roa = np.where(asv > 0, npt / asv, np.nan)
        dte = np.where(eq > 0, de / eq, np.nan)
    a_cov = ~np.isnan(npt)
    a_bad = a_cov & (npt < 0)
    nonfin_cov = ~np.isnan(roe) & ~np.isnan(dte)
    fin_cov = ~np.isnan(roa)
    b_cov = np.where(fin, fin_cov, nonfin_cov)
    neg_eq = ~np.isnan(eq) & (eq <= 0) & ~fin  # negative equity: D/E and ROE meaningless -> fails quality
    b_bad = np.where(fin, fin_cov & (roa < 0.01), (nonfin_cov & ((dte > 1.5) | (roe < 0.10))) | neg_eq)
    # sector median of positive P/E among universe members with a label, per decision date
    uni = X["universe"].to_numpy()[F["dec"]]
    med = np.full(pe.shape, np.nan)
    for lab in sorted({s for s in sec if s}):
        cols = np.where(sec == lab)[0]
        sub = np.where(uni[:, cols] & (pe[:, cols] > 0), pe[:, cols], np.nan)
        with np.errstate(all="ignore"):
            m = np.nanmedian(np.where(np.isnan(sub).all(axis=1, keepdims=True), np.inf, sub), axis=1)
        m[np.isinf(m)] = np.nan
        med[:, cols] = m[:, None]
    c_cov = ~np.isnan(pe) & (~np.isnan(med) | (pe <= 0))
    c_bad = ~np.isnan(pe) & ((pe <= 0) | (~np.isnan(med) & (pe > 3 * med)))
    out = {"a": (~a_bad, a_cov), "b": (~b_bad, b_cov), "c": (~c_bad, c_cov)}
    out["d"] = (out["a"][0] & out["b"][0], a_cov & b_cov)
    return out


def coverage(st, F, MK):
    X = st.ctx.X
    dec = F["dec"]
    uni = X["universe"].to_numpy()[dec]
    yrs = st.ctx.cal[dec].year
    rows = []
    for y in sorted(set(yrs)):
        r = yrs == y
        u = uni[r]
        row = {"year": int(y), "universe_stock_months": int(u.sum())}
        for f, (_ok, cov) in MK.items():
            row[f"coverage_{f}"] = float(cov[r][u].mean()) if u.sum() else np.nan
        row["coverage_ttm_profit"] = row["coverage_a"]
        rows.append(row)
    return pd.DataFrame(rows)


def filter_mask(st, f):
    F = build(st)
    return masks(st, F)[f][0]


def run_q9(st):
    print("Q9 fundamentals ...", flush=True)
    F = build(st)
    MK = masks(st, F)
    COV = coverage(st, F, MK)
    COV.to_csv(RES / "q9_coverage.csv", index=False)
    n = st.best_n()
    spec0 = {"over": cfg_n(n)}
    ok_years = {f: set(COV.year[COV[f"coverage_{f}"] >= 0.80]) for f in MK}
    rows, base_rows = [], {}
    base, bruns = table(st.r2, f"baseline: {n} positions", "Q9", **spec0)
    for r in base:
        base_rows[r["period"]] = r
    stress_rows = []

    def add_stress(label, runs):
        for per, (pre, _post) in runs.items():
            for w, (ret, dd) in stress(pre["equity"], pre["dates"]).items():
                if ret == ret:
                    stress_rows.append({"variant": label, "period": per, "window": w, "return": ret, "max_dd": dd})
    add_stress("baseline", bruns)
    dec = F["dec"]
    for f, lab in FILTERS.items():
        avail = []
        for per, (s, e) in PERIODS.items():
            y0 = pd.Timestamp(s).year
            y1 = pd.Timestamp(e).year if e else int(st.ctx.cal[-1].year)
            if all(y in ok_years[f] for y in range(y0, y1 + 1)):
                avail.append(per)
        if not avail:
            rows.append({"question": "Q9", "variant": lab, "period": "-",
                         "note": "not run: no period with >= 80% coverage in every year"})
            print(f"  {lab}: no period with enough coverage", flush=True)
            continue
        per_dict = {p: PERIODS[p] for p in avail}
        rr, runs = table(st.r2, lab, "Q9", periods=per_dict, **spec0, buy_ok=MK[f][0])
        for r in rr:
            r["baseline_cagr_after_tax"] = base_rows[r["period"]]["cagr_after_tax"]
            r["baseline_max_dd"] = base_rows[r["period"]]["max_dd"]
        rows += rr
        add_stress(lab, runs)
        better = all(p in avail for p in P3_) and all(
            next(x for x in rr if x["period"] == p)["cagr_after_tax"] > base_rows[p]["cagr_after_tax"] for p in P3_)
        st.save_choice(f"q9_better::{f}", better)
        excluded = sorted(set(PERIODS) - set(avail))
        rows.append({"question": "Q9", "variant": lab, "period": "excluded", "note": ",".join(excluded) or "none"})
    # how many of the top-10 contributing positions each filter would have blocked at their buy decision
    tops = []
    for nm, spec in ((f"baseline {n} positions", spec0), ("base A 5 positions", {"over": cfg_n(5)})):
        post = st.r2.run(*PERIODS["full"], tax_on=True, **spec)
        items = [(t["pnl"], t["entry_i"], t["j"]) for t in post["trades"]] + \
                [(p, post["open"][j]["bi"], j) for j, p in post["open_pnl"]]
        items.sort(reverse=True)
        for pnl, ei, j in items[:10]:
            k = int(np.searchsorted(dec, ei - 1, side="right") - 1)
            row = {"portfolio": nm, "symbol": st.ctx.X["syms"][j], "entry": st.ctx.cal[ei].date(), "pnl_inr": round(pnl)}
            for f in MK:
                row[f"blocked_by_{f}"] = bool(not MK[f][0][k, j])
                row[f"data_{f}"] = bool(MK[f][1][k, j])
            row["ttm_np_cr"] = F["np_ttm"][k, j] / 1e7 if F["np_ttm"][k, j] == F["np_ttm"][k, j] else None
            row["pe"] = F["pe"][k, j]
            tops.append(row)
    pd.DataFrame(tops).to_csv(RES / "q9_top10_blocked.csv", index=False)
    pd.DataFrame(base + rows).to_csv(RES / "q9_fundamentals.csv", index=False)
    pd.DataFrame(stress_rows).to_csv(RES / "q9_stress.csv", index=False)
    good = [f for f in MK if st.choices.get(f"q9_better::{f}")]
    T = pd.DataFrame(rows)
    score = {f: T[(T.variant == FILTERS[f]) & T.period.isin(P3_)].cagr_after_tax.min() for f in good}
    st.save_choice("q9_better_filter", max(score, key=score.get) if score else None)
