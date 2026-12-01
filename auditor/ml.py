"""Audit round 3, Q10: can ML models order the momentum shortlist better than the momentum score?

Fixed before running (no tuning on test years):
  rows        every monthly decision date, every stock in the momentum shortlist (rank <= 25, vetoed included;
              the portfolio rules drop vetoed stocks later, exactly as for the final configuration)
  target      per-date percentile rank of the next-3-month return: entry at the next session's open,
              exit at the close 63 sessions later (Cf, forward-filled for suspended / delisted stocks)
  features    all known at the decision close (20:00 IST); each is turned into its per-date percentile within
              the shortlist (0..1, missing -> 0.5), for every model, so levels that drift over 20 years do not matter:
              momentum: s12 = 12-1m return / vol, s6 = 6-1m return / vol, mom_z, r12, r6, r1 (last month)
              volatility (252-day), distance to the 52-week high
              delivery % (20-day mean) and its ratio to the 120-day mean
              F&O: 20-day futures OI change and the long build-up flag (price up and OI up over 20 days)
              sector strength: NOT USED. Only today's industry labels exist, and in the development run the mere
                presence of a label had a rank IC of +0.11 (t 6.8) within the shortlist (labelled = still in today's
                Nifty 500/200 = survivor). Trees picked that up through the "missing" value, so the sector features
                leaked the future. That run is kept in results/invalid_dev_run_sector_leak/ and is not a result.
              Q9 fundamentals (point-in-time, from filings): earnings yield (TTM profit / market cap), ROE, D/E
  models      a RandomForestRegressor(300 trees, max_depth 4, min_samples_leaf 50, other sklearn defaults)
              b LGBMRegressor(200 trees, max_depth 3, learning_rate 0.05, other defaults)
              c Ridge(alpha 1.0)
              d per-date average of the ranks of a, b, c
              e "past-best": in year Y the model among a-c with the highest mean IC over the out-of-sample
                dates of the years before Y; 2012 has no earlier test year and uses c (the simplest model)
  walk-forward train on decisions of years < Y whose 3-month target ended by the first decision of Y
              (purged: no training label overlaps the test year), predict every decision of year Y,
              retrain yearly, Y = 2012 .. latest. P1 is covered only for 2012.
  shuffle     the same models trained with the target shuffled within each training date, 5 seeds.
              A model "found a usable pattern" only if its per-date IC beats the mean shuffled IC with
              t >= 2 over all test dates; otherwise it is reported as finding no usable pattern.
  portfolios  top 10 of the shortlist by each of a-e, everything else as the final configuration
              (rank > 40 exit on the momentum rank, no stop, vetoes, sector cap 2, switch 2%, same costs and tax)
"""

import time

import numpy as np
import pandas as pd

from . import signals
from .round2 import Study, cagr
from .run import drawdown, metrics

FEATURES = ["s12", "s6", "mom_z", "r12", "r6", "r1", "vol", "dist_high", "deliv20", "deliv_ratio", "oi_chg20",
            "fno_buildup", "earn_yield", "roe", "de"]
LEAKY = ["sector_ret63", "rel_sector63"]   # computed for the missingness diagnostic only (see above)
FUND_FEATURES = ["earn_yield", "roe", "de"]
MODELS = ["a", "b", "c"]
NAMES = {"a": "a random forest", "b": "b LightGBM", "c": "c ridge", "d": "d average of a-c", "e": "e past-best",
         "mom": "momentum score"}
FIRST_YEAR = 2012
N_SHUFFLE = 5
WINDOWS = {"P1 (2012 only)": ("2012-01-01", "2012-12-31"), "P2": ("2013-01-01", "2019-12-31"),
           "P3": ("2020-01-01", None), "full (2012 ->)": ("2012-01-01", None)}


def make_model(m, seed=0):
    if m == "a":
        from sklearn.ensemble import RandomForestRegressor
        return RandomForestRegressor(n_estimators=300, max_depth=4, min_samples_leaf=50, n_jobs=-1, random_state=seed)
    if m == "b":
        from lightgbm import LGBMRegressor
        return LGBMRegressor(n_estimators=200, max_depth=3, learning_rate=0.05, random_state=seed, verbose=-1, n_jobs=4)
    from sklearn.linear_model import Ridge
    return Ridge(alpha=1.0)


def importances(m, model):
    if m == "a":
        v = model.feature_importances_
    elif m == "b":
        v = model.booster_.feature_importance(importance_type="gain").astype(float)
    else:
        v = np.abs(model.coef_)
    return v / v.sum() if v.sum() > 0 else v


def panel(st, use_fund=True):
    """-> DataFrame, one row per (decision, shortlist stock): k, i, j, date, year, raw features, fwd3, target, X_* ranks."""
    ctx = st.ctx
    X, a = ctx.X, ctx.a
    dec, S = ctx.S("monthly")
    m, ev = a["momentum"], a["evidence"]
    C, cal, uni = X["Cdf"], X["cal"], X["universe"]
    Cc = C.ffill(limit=5)
    lr = np.log(Cc / Cc.shift(1))
    vol = lr.rolling(m["vol_window"], min_periods=int(m["vol_window"] * 0.8)).std() * np.sqrt(252)
    r12 = Cc.shift(m["skip"]) / Cc.shift(m["long"]) - 1
    r6 = Cc.shift(m["skip"]) / Cc.shift(m["mid"]) - 1
    r1 = Cc / Cc.shift(m["skip"]) - 1
    hi = Cc.rolling(m["high_window"], min_periods=int(m["high_window"] * 0.95)).max()
    D = X["DELIV"]
    d20 = D.rolling(20, min_periods=15).mean()
    d120 = D.rolling(120, min_periods=90).mean()
    FOI = X["FOI"]
    w = ev["oi_window"]
    oi = FOI / FOI.shift(w) - 1
    rows_ = cal[dec]
    sec = np.asarray(X["sector"], dtype=object)
    I = signals.industry_index(C, uni, sec)
    sret = np.full((len(dec), C.shape[1]), np.nan)
    for lab in I.columns:
        cols = np.where(sec == lab)[0]
        sret[:, cols] = (I[lab] / I[lab].shift(ev["sector_days"]) - 1).loc[rows_].to_numpy()[:, None]
    own63 = (Cc / Cc.shift(ev["sector_days"]) - 1).loc[rows_].to_numpy()
    arr = {"s12": (r12 / vol).loc[rows_].to_numpy(), "s6": (r6 / vol).loc[rows_].to_numpy(), "mom_z": S["mom"],
           "r12": r12.loc[rows_].to_numpy(), "r6": r6.loc[rows_].to_numpy(), "r1": r1.loc[rows_].to_numpy(),
           "vol": vol.loc[rows_].to_numpy(), "dist_high": (Cc / hi - 1).loc[rows_].to_numpy(),
           "deliv20": d20.loc[rows_].to_numpy(), "deliv_ratio": (d20 / d120).loc[rows_].to_numpy(),
           "oi_chg20": oi.loc[rows_].to_numpy(), "fno_buildup": S["pts"]["c"].astype(float),
           "sector_ret63": sret, "rel_sector63": own63 - sret}
    if use_fund:
        from .fundamentals_filters import build
        F = build(st)
        with np.errstate(invalid="ignore", divide="ignore"):
            arr["earn_yield"] = np.where(F["mcap"] > 0, F["np_ttm"] / F["mcap"], np.nan)
            arr["roe"] = np.where(F["equity"] > 0, F["np_ttm"] / F["equity"], np.nan)
            arr["de"] = np.where(F["equity"] > 0, F["debt"] / F["equity"], np.nan)
    else:
        for f in FUND_FEATURES:
            arr[f] = np.full((len(dec), C.shape[1]), np.nan)
    O, Cf = X["O"], ctx.base_D["C"]
    T = len(cal)
    out = []
    for k, i in enumerate(dec):
        short = np.where(S["rank"][k] <= a["shortlist"])[0]
        if len(short) == 0 or i + 1 >= T:
            continue
        ent = np.where(np.isnan(O[i + 1, short]), Cf[i + 1, short], O[i + 1, short])
        f3 = Cf[i + 64, short] / ent - 1 if i + 64 < T else np.full(len(short), np.nan)
        d = {"k": k, "i": i, "j": short, "date": cal[i], "fwd3": f3}
        for f in FEATURES + LEAKY:
            d[f] = arr[f][k, short]
        out.append(pd.DataFrame(d))
    P = pd.concat(out, ignore_index=True)
    P["year"] = P.date.dt.year
    P["target"] = P.groupby("date").fwd3.rank(pct=True)
    for f in FEATURES + LEAKY:
        P["X_" + f] = P.groupby("date")[f].rank(pct=True).fillna(0.5)
    return P, dec


def ic_by_date(P, col):
    g = P.dropna(subset=["fwd3"])
    out = {}
    for d, x in g.groupby("date"):
        if len(x) >= 5 and x[col].nunique() > 1:
            out[d] = x[col].rank().corr(x.fwd3.rank())
    return pd.Series(out, dtype=float)


def walk_forward(P, feats, shuffle_seed=None):
    """-> predictions DataFrame (index of P rows, columns a, b, c) for years >= FIRST_YEAR, + importances."""
    Xcols = ["X_" + f for f in feats]
    pred = pd.DataFrame(index=P.index, columns=MODELS, dtype=float)
    imp = []
    years = sorted(y for y in P.year.unique() if y >= FIRST_YEAR)
    for Y in years:
        test = P.year == Y
        i_first = P.loc[test, "i"].min()
        tr = P[(P.year < Y) & (P.i + 64 <= i_first) & P.target.notna()]
        y = tr.target.to_numpy()
        if shuffle_seed is not None:
            rng = np.random.default_rng(shuffle_seed * 1000 + Y)
            y = tr.groupby("date").target.transform(lambda s: rng.permutation(s.to_numpy())).to_numpy()
        for m in MODELS:
            mod = make_model(m)
            mod.fit(tr[Xcols].to_numpy(), y)
            pred.loc[test, m] = mod.predict(P.loc[test, Xcols].to_numpy())
            if shuffle_seed is None:
                for f, v in zip(feats, importances(m, mod)):
                    imp.append({"year": Y, "model": m, "feature": f, "importance": float(v)})
    return pred, pd.DataFrame(imp)


def combine(P, pred):
    """Adds d (average per-date rank of a-c) and e (past-best) to a copy of the predictions."""
    Q = P[["date", "year", "fwd3"]].join(pred)
    for m in MODELS:
        Q["r_" + m] = Q.groupby("date")[m].rank(pct=True)
    Q["d"] = Q[["r_a", "r_b", "r_c"]].mean(axis=1)
    ics = {m: ic_by_date(Q.dropna(subset=[m]), m) for m in MODELS}
    pick = {}
    for Y in sorted(Q.year[Q.a.notna()].unique()):
        past = {m: ics[m][ics[m].index.year < Y].mean() for m in MODELS}
        pick[Y] = "c" if Y == FIRST_YEAR or any(np.isnan(v) for v in past.values()) else max(past, key=past.get)
    Q["e"] = np.nan
    for Y, m in pick.items():
        sel = Q.year == Y
        Q.loc[sel, "e"] = Q.loc[sel, "r_" + m]
    return Q, pick


def run_q10(r3, use_fund=None):
    from .fundamentals import FIN_DB
    from .round3 import FINAL, RES
    st = r3.st
    if use_fund is None:
        use_fund = FIN_DB.exists()
    print(f"Q10 ML ranking (fundamental features: {use_fund}) ...", flush=True)
    t0 = time.time()
    P, dec = panel(st, use_fund)
    feats = FEATURES if use_fund else [f for f in FEATURES if f not in FUND_FEATURES]
    print(f"  panel: {len(P)} rows, {P.date.nunique()} dates ({time.time() - t0:.0f}s)", flush=True)
    cov = P[P.year >= FIRST_YEAR].groupby("year")[feats].apply(lambda g: g.notna().mean())
    cov.to_csv(RES / "q10_feature_coverage.csv")
    # leak diagnostic: does a feature's MISSINGNESS predict the 3-month return within the shortlist?
    miss = []
    Pt = P[P.year >= FIRST_YEAR]
    for f in feats + LEAKY:
        x = Pt.assign(m=Pt[f].notna().astype(float))
        s_ = ic_by_date(x, "m")
        miss.append({"feature": f, "share_present": float(x.m.mean()), "ic_of_present_flag": s_.mean(),
                     "t": s_.mean() / s_.std(ddof=1) * np.sqrt(len(s_)) if len(s_) > 2 else np.nan,
                     "used": f in feats})
    pd.DataFrame(miss).to_csv(RES / "q10_missingness_leak_check.csv", index=False)
    pred, imp = walk_forward(P, feats)
    Q, pick = combine(P, pred)
    Q["mom"] = P["mom_z"]
    imp.to_csv(RES / "q10_importance.csv", index=False)
    print(f"  real models done ({time.time() - t0:.0f}s); past-best picks: {pick}", flush=True)
    # shuffled-target versions
    shuf_ic = {m: [] for m in MODELS + ["d"]}
    for s in range(N_SHUFFLE):
        ps, _ = walk_forward(P, feats, shuffle_seed=s + 1)
        Qs, _ = combine(P, ps)
        for m in MODELS + ["d"]:
            shuf_ic[m].append(ic_by_date(Qs.dropna(subset=[m]), m))
        print(f"  shuffle {s + 1}/{N_SHUFFLE} ({time.time() - t0:.0f}s)", flush=True)
    test = Q[Q.year >= FIRST_YEAR]
    IC = {m: ic_by_date(test.dropna(subset=[m]), m) for m in ["mom"] + MODELS + ["d", "e"]}
    SH = {m: pd.concat(v, axis=1).mean(axis=1) for m, v in shuf_ic.items()}
    # per year and per window
    rows = []
    for Y in sorted(test.year.unique()):
        r = {"year": int(Y), "past_best_pick": pick.get(Y)}
        for m, s in IC.items():
            r[f"ic_{m}"] = s[s.index.year == Y].mean()
        for m, s in SH.items():
            r[f"ic_{m}_shuffled"] = s[s.index.year == Y].mean()
        rows.append(r)
    for w, (s, e) in WINDOWS.items():
        sel = lambda x: x[(x.index >= pd.Timestamp(s)) & ((x.index <= pd.Timestamp(e)) if e else True)]  # noqa: E731
        r = {"year": w}
        for m, x in IC.items():
            r[f"ic_{m}"] = sel(x).mean()
        for m, x in SH.items():
            r[f"ic_{m}_shuffled"] = sel(x).mean()
        rows.append(r)
    pd.DataFrame(rows).to_csv(RES / "q10_ic.csv", index=False)
    verdict = []
    for m in MODELS + ["d"]:
        d = (IC[m] - SH[m]).dropna()
        dm = (IC[m] - IC["mom"]).dropna()
        t = d.mean() / d.std(ddof=1) * np.sqrt(len(d))
        tm = dm.mean() / dm.std(ddof=1) * np.sqrt(len(dm))
        verdict.append({"model": NAMES[m], "mean_ic": IC[m].mean(), "mean_ic_shuffled": SH[m].mean(), "t_vs_shuffled": t,
                        "pattern": "usable pattern" if t >= 2 else "no usable pattern found",
                        "mean_ic_momentum": IC["mom"].mean(), "t_vs_momentum": tm, "n_dates": len(d)})
    dm = (IC["e"] - IC["mom"]).dropna()
    verdict.append({"model": NAMES["e"], "mean_ic": IC["e"].mean(), "mean_ic_momentum": IC["mom"].mean(),
                    "t_vs_momentum": dm.mean() / dm.std(ddof=1) * np.sqrt(len(dm)), "n_dates": len(dm)})
    pd.DataFrame(verdict).to_csv(RES / "q10_verdict.csv", index=False)
    for v in verdict:
        print(f"  {v['model']}: IC {v['mean_ic']:+.3f} (shuffled {v.get('mean_ic_shuffled', np.nan):+.3f}, "
              f"t {v.get('t_vs_shuffled', np.nan):.1f}; momentum {v['mean_ic_momentum']:+.3f}, t vs mom {v['t_vs_momentum']:.1f})", flush=True)
    # stability of feature importance across years
    st_rows = []
    for m in MODELS:
        piv = imp[imp.model == m].pivot(index="year", columns="feature", values="importance")[feats]
        corr = [piv.iloc[k].rank().corr(piv.iloc[k + 1].rank()) for k in range(len(piv) - 1)]
        top = piv.idxmax(axis=1)
        st_rows.append({"model": NAMES[m], "mean_rank_corr_consecutive_years": float(np.nanmean(corr)),
                        "min_rank_corr": float(np.nanmin(corr)), "most_common_top_feature": top.mode().iloc[0],
                        "years_with_that_top": int((top == top.mode().iloc[0]).sum()), "years": len(top),
                        "top3_by_year": "; ".join(f"{y}:{','.join(piv.loc[y].nlargest(3).index)}" for y in piv.index)})
    pd.DataFrame(st_rows).to_csv(RES / "q10_importance_stability.csv", index=False)
    # portfolios
    K, N = len(dec), len(st.ctx.X["syms"])
    scores = {}
    for m in MODELS + ["d", "e"]:
        sc = np.full((K, N), np.nan)
        col = Q[m] if m in ("d", "e") else Q["r_" + m]
        ok = col.notna()
        sc[P.k[ok].to_numpy(), P.j[ok].to_numpy()] = col[ok].to_numpy()
        scores[m] = sc
    prow = []
    res = {}
    for lab, sc in [("final configuration (momentum order)", None)] + [(NAMES[m], scores[m]) for m in MODELS + ["d", "e"]]:
        for w, (s, e) in WINDOWS.items():
            pre = st.r2.run(s, e, tax_on=False, score=sc, **FINAL)
            post = st.r2.run(s, e, tax_on=True, score=sc, **FINAL)
            mt = metrics(pre, post, st.cap)
            prow.append({"portfolio": lab, "window": w, "cagr_after_tax": mt["cagr_after_tax"], "max_dd": mt["max_dd"],
                         "cagr_pre_tax": mt["cagr_pre_tax"], "trades": mt["trades"], "charges_inr": mt["charges_inr"]})
            res[(lab, w)] = mt["cagr_after_tax"]
        print("  " + lab + ": " + ", ".join(f"{w.split()[0]} {res[(lab, w)]:+.1%}" for w in WINDOWS), flush=True)
    full = "full (2012 ->)"
    best = max(MODELS, key=lambda m: res[(NAMES[m], full)])
    prow.append({"portfolio": f"NOT A VALID RESULT: chosen with hindsight = {NAMES[best]}", "window": full,
                 "cagr_after_tax": res[(NAMES[best], full)],
                 "note": f"looks {res[(NAMES[best], full)] - res[(NAMES['e'], full)]:+.1%}/yr better than e past-best"})
    pd.DataFrame(prow).to_csv(RES / "q10_portfolios.csv", index=False)
    r3.save_choice("q10_use_fund_features", bool(use_fund))
    r3.save_choice("q10_hindsight_best", NAMES[best])
    print(f"  [Q10 {time.time() - t0:.0f}s]", flush=True)
