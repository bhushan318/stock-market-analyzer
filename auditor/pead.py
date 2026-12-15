"""Pre-registered test (DECISIONS.md 0k, trials 71-73): post-results drift (PEAD), alone and combined with `final`.

    python -m auditor pead      -> AUDIT/pead/
"""

import json
from collections import deque

import numpy as np
import pandas as pd

from . import ROOT
from . import engine
from .edge import deflated_sr, excess_stats, month_end, posterior, spread_final, stationary_bootstrap_means, trials
from .fundamentals import load_quarters
from .invvol import NOISE
from .round2 import P3_, PERIODS, cagr, table
from .round3 import FINAL_OVER, MOM, R3

OUT = ROOT / "AUDIT" / "pead"
HOLD, SLOTS, TOP_Q, MIN_PRIOR, WINDOW_D = 63, 10, 0.90, 100, 365
N_RANDOM, SEED, N_TRIALS = 200, 4700, 73
FUND_CAGR_FULL = 0.165


# ---------------------------------------------------------------- events (pure-ish)

def build_events(Q, cal, syms, universe, craw):
    """Q: load_quarters() frame. -> DataFrame of eligible events with SUE, decision index i, entry index e, symbol col j."""
    Q = Q[Q.np.notna()].copy().sort_values(["symbol", "period_end"])
    sh = (Q.paidup / Q.face).where((Q.paidup > 0) & (Q.face > 0))
    Q["shares"] = sh.groupby(Q.symbol).ffill()
    Q["qk"] = Q.period_end.dt.to_period("Q")
    prev = Q[["symbol", "qk", "np", "period_end"]].rename(columns={"np": "np4", "period_end": "pe4"})
    prev["qk"] = prev["qk"] + 4
    E = Q.merge(prev, on=["symbol", "qk"], how="inner")
    E = E[(E.period_end - E.pe4).dt.days.between(360, 370) & E.shares.notna()]
    col = {s: k for k, s in enumerate(syms)}
    E = E[E.symbol.isin(col)].copy()
    E["j"] = E.symbol.map(col)
    fd = E.filed.dt.normalize().to_numpy()
    calv = cal.values
    E["i"] = np.searchsorted(calv, fd, side="right") - 1            # last session on or before the filing date
    E["ip"] = np.searchsorted(calv, fd, side="left") - 1            # last session BEFORE the filing date
    E = E[(E.ip >= 0) & (E.i + 1 < len(cal))]
    E["e"] = E.i + 1
    E["in_uni"] = universe[E.ip.to_numpy(), E.j.to_numpy()]
    E["mcap"] = E.shares.to_numpy() * craw[E.ip.to_numpy(), E.j.to_numpy()]
    E = E[E.in_uni & np.isfinite(E.mcap) & (E.mcap > 0)].copy()
    E["sue"] = (E.np - E.np4) / E.mcap
    return E.sort_values("filed").reset_index(drop=True)


def rolling_rank(filed, sue, window_days=WINDOW_D, min_prior=MIN_PRIOR):
    """For each event (sorted by filed): percentile of its SUE among events filed in the previous window (strictly
    earlier). -> (percentile array, number of prior events)."""
    pct, n_prior = np.full(len(sue), np.nan), np.zeros(len(sue), int)
    dq, vals = deque(), []
    import bisect
    for k, (f, s) in enumerate(zip(filed, sue)):
        while dq and (f - dq[0][0]).days > window_days:
            _, old = dq.popleft()
            vals.pop(bisect.bisect_left(vals, old))
        n_prior[k] = len(vals)
        if len(vals) >= min_prior:
            pct[k] = bisect.bisect_left(vals, s) / len(vals)
        dq.append((f, s))
        bisect.insort(vals, s)
    return pct, n_prior


# ---------------------------------------------------------------- PEAD book (trial 71)

def make_plan(buys_by_i, hold=HOLD, rng=None, uni=None):
    def plan(i, pos):
        sells = {j for j, p in pos.items() if i - p["bi"] + 1 >= hold}
        b = buys_by_i.get(i, [])
        if rng is None or not b:
            return sells, list(b)
        pool = np.flatnonzero(uni[i])
        pool = [j for j in rng.permutation(pool) if j not in pos][: len(b)]
        return sells, pool
    return plan


class Book:
    def __init__(self, r3, buys_by_i):
        self.ctx, self.buys = r3.ctx, buys_by_i
        self.U = r3.ctx.X["universe"].to_numpy(dtype=bool)
        self.D = dict(r3.ctx.base_D, EXIT_VETO=np.zeros(self.U.shape, bool))

    def run(self, start, end, capital, tax_on=True, rng=None):
        i0, i1 = self.ctx.span(start, end)
        a = dict(self.ctx.a, slots=SLOTS, stop_pct=None, capital=capital)
        r = engine.run(self.D, i0, i1, make_plan(self.buys, rng=rng, uni=self.U), list(range(i0, i1 - 1)), a,
                       tax_on=tax_on, stop_pct=None, log_trades=rng is None)
        r["i0"], r["i1"], r["dates"], r["cap"] = i0, i1, self.ctx.cal[i0:i1], capital
        return r


def gate_from(r3, equity, dates, liq_after, cap, extra):
    s, e = PERIODS["full"]
    ms = spread_final(month_end(equity, dates), liq_after)
    v, aft = r3.st.fund(MOM, s, e, cap, r3.ctx.a["momentum_fund_expense"], dates, r3.ctx.a["tax"]["ltcg_exempt"])
    mf = spread_final(month_end(v, dates), aft)
    m = pd.concat([ms.rename("s"), mf.rename("f")], axis=1).dropna()
    x = (m.s.pct_change() - m.f.pct_change()).dropna()
    st = excess_stats(x)
    b = stationary_bootstrap_means(x.to_numpy(), 6, 10000, seed=7)
    summ = json.load(open(ROOT / "AUDIT" / "edge_probability" / "edge_summary.json"))
    te = summ["full"]["tracking_error"]
    base = [t[2] for t in trials(summ["full"]["mean_excess"])]
    inv = pd.read_csv(ROOT / "AUDIT" / "invvol" / "invvol_results.csv")
    base.append(float(inv[(inv.variant == "inverse-vol sizing") & (inv.period == "full")].cagr_after_tax.iloc[0]) - FUND_CAGR_FULL)
    rb = pd.read_csv(ROOT / "AUDIT" / "resmom_breadth" / "resbreadth_results.csv")
    base += [float(rb[(rb.variant == v) & (rb.period == "full")].cagr_after_tax.iloc[0]) - FUND_CAGR_FULL
             for v in ("41 residual momentum", "42 breadth gate")]
    J = pd.read_csv(ROOT / "AUDIT" / "jump" / "jump_results.csv")
    jump = [float(J[(J.hold == h) & (J.period == "full")].cagr_after_tax.iloc[0]) - FUND_CAGR_FULL for h in (20, 5, 60)]
    pst = posterior(st["mean_excess"], float(b.std(ddof=1)))
    out = {}
    for lab, L in (("all daily-strategy trials", base + jump + extra), ("without jump trials 38-40", base + extra)):
        var_m = float(np.var(np.array(L) / te, ddof=1)) / 12
        out[lab] = deflated_sr(x.to_numpy(), var_m, N_TRIALS)["dsr"]
    dsr = out["all daily-strategy trials"]
    return {**st, "dsr": dsr, "dsr_without_jump": out["without jump trials 38-40"], "posterior_p_gt_0": pst["p_gt_0"],
            "gate": min(dsr, pst["p_gt_0"]), "gate_without_jump": min(out["without jump trials 38-40"], pst["p_gt_0"])}


# ---------------------------------------------------------------- run

def run(cfg):
    OUT.mkdir(parents=True, exist_ok=True)
    r3 = R3(cfg)
    ctx, X = r3.ctx, r3.ctx.X
    cal = ctx.cal
    E = build_events(load_quarters(), cal, list(X["syms"]), X["universe"].to_numpy(dtype=bool), X["Craw"])
    E["pct"], E["n_prior"] = rolling_rank(list(E.filed), E.sue.to_numpy())
    E = E[E.pct.notna()].copy()
    E["decile"] = np.minimum((E.pct * 10).astype(int) + 1, 10)
    E["qual"] = E.pct >= TOP_Q
    print(f"  events {len(E)} ({E.filed.min().date()} -> {E.filed.max().date()}), qualifying {int(E.qual.sum())}", flush=True)

    # ---- event study (information)
    O, C = X["O"], ctx.base_D["C"]
    tri = X["tri"]["Nifty 500 TRI"].reindex(cal).ffill().to_numpy()
    ev = []
    for r in E.itertuples(index=False):
        for h in (21, 63):
            k = r.e + h - 1
            if k < len(cal) and np.isfinite(O[r.e, r.j]) and O[r.e, r.j] > 0 and np.isfinite(C[k, r.j]):
                ev.append({"filed": r.filed, "decile": r.decile, "h": h,
                           "adj": C[k, r.j] / O[r.e, r.j] - tri[k] / tri[r.e - 1]})
    EV = pd.DataFrame(ev)
    EV["half"] = np.where(EV.filed < "2017-01-01", "2008-2016", "2017-2026")
    EV["q"] = EV.filed.dt.to_period("Q")

    def clus(x):
        g = x.groupby("q").adj.mean()
        return pd.Series({"events": len(x), "mean": x.adj.mean(), "t_by_quarter": g.mean() / g.std(ddof=1) * np.sqrt(len(g))})
    es = EV.groupby(["h", "decile"]).apply(clus).reset_index()
    es_half = EV[EV.decile.isin([1, 10])].groupby(["h", "half", "decile"]).apply(clus).reset_index()
    es_all = EV.groupby("h").adj.mean()
    es.to_csv(OUT / "event_study_deciles.csv", index=False)
    es_half.to_csv(OUT / "event_study_halves.csv", index=False)
    print(es.round(4).to_string(index=False), flush=True)
    print(es_half.round(4).to_string(index=False), flush=True)
    print("  all events mean adj:", es_all.round(4).to_dict(), flush=True)

    # ---- trial 71: PEAD book alone
    Qe = E[E.qual].sort_values(["i", "sue"], ascending=[True, False])
    buys = {i: list(g.j) for i, g in Qe.groupby("i")}
    book = Book(r3, buys)
    rows, posts = [], {}
    for per, (s, e) in PERIODS.items():
        pre, post = book.run(s, e, 1e5, tax_on=False), book.run(s, e, 1e5)
        tr = pd.DataFrame(post["trades"])
        rows.append({"variant": "71 PEAD book alone", "period": per, "cagr_after_tax": cagr(post["liq_after_tax"], 1e5, post["dates"]),
                     "cagr_pre_tax": cagr(pre["liq_before_tax"], 1e5, pre["dates"]),
                     "max_dd": float((post["equity"] / np.maximum.accumulate(post["equity"]) - 1).min()),
                     "trades": len(tr), "win_rate": float((tr.ret > 0).mean()) if len(tr) else np.nan,
                     "time_in_cash": float(np.mean(post["cash_share"]))})
        posts[per] = post
    rnd = {}
    rng = np.random.default_rng(SEED)
    for per in P3_:
        s, e = PERIODS[per]
        v = [cagr((rr := book.run(s, e, 1e5, rng=np.random.default_rng(rng.integers(1 << 62))))["liq_after_tax"], 1e5, rr["dates"])
             for _ in range(N_RANDOM)]
        rnd[per] = {"median": float(np.median(v)), "pct_beaten": float(np.mean(np.array(v) < [r for r in rows if r["period"] == per][0]["cagr_after_tax"]))}
        print(f"  71 random {per}: median {rnd[per]['median']:+.1%}", flush=True)

    # ---- trial 72: final + PEAD priority (₹1 lakh)
    dec, S = ctx.S("monthly")
    flag = np.zeros(S["mom"].shape, bool)
    ent = Qe[["e", "j"]].to_numpy()
    for k, d in enumerate(dec):
        m = (ent[:, 0] > d - HOLD) & (ent[:, 0] <= d)
        flag[k, ent[m, 1]] = True
    score = np.where(flag, 100.0, 0.0) + np.nan_to_num(S["mom"], nan=-50.0)
    score = np.where(np.isnan(S["mom"]), np.nan, score)
    rf, _ = table(r3.r2, "final (₹1 lakh)", "0k", over=dict(FINAL_OVER))
    r72, runs72 = table(r3.r2, "72 final + PEAD priority", "0k", over=dict(FINAL_OVER), score=score)
    rows += [dict(r) for r in rf] + [dict(r) for r in r72]

    # ---- trial 73: blend ₹5 lakh final + ₹5 lakh PEAD vs final ₹10 lakh
    r10, runs10 = table(r3.r2, "final (₹10 lakh)", "0k", over={**FINAL_OVER, "capital": 1e6})
    rows += [dict(r) for r in r10]
    blend_eq = {}
    for per, (s, e) in PERIODS.items():
        f5 = r3.r2.run(s, e, over={**FINAL_OVER, "capital": 5e5})
        p5 = book.run(s, e, 5e5)
        eq = f5["equity"] + p5["equity"]
        fin = f5["liq_after_tax"] + p5["liq_after_tax"]
        blend_eq[per] = (eq, f5["dates"], fin)
        rows.append({"variant": "73 blend ₹5L final + ₹5L PEAD", "period": per, "cagr_after_tax": cagr(fin, 1e6, f5["dates"]),
                     "max_dd": float((eq / np.maximum.accumulate(eq) - 1).min())})
    T = pd.DataFrame(rows)
    T.to_csv(OUT / "pead_results.csv", index=False)
    get = lambda v, p: float(T[(T.variant == v) & (T.period == p)].cagr_after_tax.iloc[0])

    # gates (N = 73)
    s, e = PERIODS["full"]
    extra = [get(v, "full") - FUND_CAGR_FULL for v in ("71 PEAD book alone", "72 final + PEAD priority")] + \
            [get("73 blend ₹5L final + ₹5L PEAD", "full") - get("final (₹10 lakh)", "full") + get("final (₹1 lakh)", "full") - FUND_CAGR_FULL]
    g71 = gate_from(r3, posts["full"]["equity"], posts["full"]["dates"], posts["full"]["liq_after_tax"], 1e5, extra)
    p72 = runs72["full"][1]
    g72 = gate_from(r3, p72["equity"], p72["dates"], p72["liq_after_tax"], 1e5, extra)
    eqb, db, finb = blend_eq["full"]
    g73 = gate_from(r3, eqb, db, finb, 1e6, extra)
    n5 = {per: None for per in P3_}
    for per in P3_:
        i0, i1 = ctx.span(*PERIODS[per])
        dates = cal[i0:i1]
        _, aft = r3.st.fund("Nifty 500 TRI", *PERIODS[per], 1e5, 0.002, dates, ctx.a["tax"]["ltcg_exempt"])
        n5[per] = cagr(aft, 1e5, dates)
    v71 = {"beats_nifty500": {p: get("71 PEAD book alone", p) > n5[p] for p in P3_},
           "beats_random_median": {p: get("71 PEAD book alone", p) > rnd[p]["median"] for p in P3_},
           "nifty500": n5, "random": rnd, "gate": g71}
    v71["PASS"] = all(v71["beats_nifty500"].values()) and all(v71["beats_random_median"].values()) and g71["gate"] >= 0.80
    v72 = {"diff_vs_final": {p: get("72 final + PEAD priority", p) - get("final (₹1 lakh)", p) for p in P3_}, "gate": g72}
    v72["PASS"] = all(v72["diff_vs_final"][p] > NOISE[p] for p in P3_) and g72["gate"] >= 0.80
    v73 = {"diff_vs_final": {p: get("73 blend ₹5L final + ₹5L PEAD", p) - get("final (₹10 lakh)", p) for p in P3_}, "gate": g73}
    v73["PASS"] = all(v73["diff_vs_final"][p] > NOISE[p] for p in P3_) and g73["gate"] >= 0.80
    V = {"71": v71, "72": v72, "73": v73, "events": int(len(E)), "qualifying": int(E.qual.sum())}
    json.dump(V, open(OUT / "pead_verdict.json", "w"), indent=1, default=float)
    pd.set_option("display.width", 250)
    keep = [c for c in ("variant", "period", "cagr_after_tax", "cagr_pre_tax", "max_dd", "worst_year", "trades", "win_rate", "time_in_cash")
            if c in T.columns]
    print(T[keep].round(4).to_string(index=False), flush=True)
    print(json.dumps(V, indent=1, default=float), flush=True)
    return T, V
