"""Pre-registered tests (DECISIONS.md 0e): trial 41 residual momentum, trial 42 breadth gate, each vs `final`.

    python -m auditor resbreadth      -> AUDIT/resmom_breadth/

Rules and pass criteria are fixed in DECISIONS.md 0e; this module only applies them.
"""

import copy
import json
import time

import numpy as np
import pandas as pd

from . import ROOT
from . import engine, signals
from .edge import deflated_sr, excess_stats, month_end, posterior, spread_final, stationary_bootstrap_means, trials
from .invvol import NOISE
from .round2 import P3_, PERIODS, R2, cagr, random_runs, table
from .round3 import FINAL_OVER, MOM, R3

OUT = ROOT / "AUDIT" / "resmom_breadth"
BLOCK, N_BLOCKS, MIN_BLOCKS, SCORE_K = 21, 36, 12, range(1, 12)
B_MA, B_MIN, B_SMOOTH, B_OFF, B_ON = 50, 40, 5, 0.40, 0.50
N_RANDOM, SEED, N_TRIALS = 200, 4100, 42
FUND_CAGR_FULL = 0.165


# ---------------------------------------------------------------- trial 41: residual momentum

def residual_scores(Cc, Mk, dec_idx, block=BLOCK, n_blocks=N_BLOCKS, min_blocks=MIN_BLOCKS):
    """Cc: (T x N) adjusted closes (ffilled), Mk: (T,) Nifty 500 TRI. -> (len(dec_idx) x N) residual momentum score:
    mean(e_1..e_11) / std(e_1..e_11) of market-model residuals on 21-session blocks; NaN when not computable."""
    out = np.full((len(dec_idx), Cc.shape[1]), np.nan)
    for r, i in enumerate(dec_idx):
        idx = i - block * np.arange(n_blocks + 1)
        ok = idx >= 0
        idx = idx[ok]
        if len(idx) < min_blocks + 1:
            continue
        P, Q = Cc[idx], Mk[idx]
        R = P[:-1] / P[1:] - 1                     # k = 0 (latest block) first
        M = Q[:-1] / Q[1:] - 1
        R[~np.isfinite(R)] = np.nan
        valid = ~np.isnan(R) & np.isfinite(M)[:, None]
        n = valid.sum(axis=0)
        Mv = np.where(valid, M[:, None], 0.0)
        Rv = np.where(valid, R, 0.0)
        mx, my = Mv.sum(0) / np.maximum(n, 1), Rv.sum(0) / np.maximum(n, 1)
        sxx = (np.where(valid, (M[:, None] - mx) ** 2, 0.0)).sum(0)
        sxy = (np.where(valid, (M[:, None] - mx) * (R - my), 0.0)).sum(0)
        with np.errstate(invalid="ignore", divide="ignore"):
            beta = sxy / sxx
            alpha = my - beta * mx
            E = R - alpha - beta * M[:, None]
            ks = [k for k in SCORE_K if k < len(E)]
            Ek = E[ks]
            good = (n >= min_blocks) & (len(ks) == len(SCORE_K)) & ~np.isnan(Ek).any(axis=0) & (sxx > 0)
            sc = Ek.mean(axis=0) / Ek.std(axis=0, ddof=1)
        out[r] = np.where(good & np.isfinite(sc), sc, np.nan)
    return out


def residual_S(S, score):
    """Copy of the signal dict with the residual score as the momentum score and rank (eligibility kept)."""
    elig = S["elig"] & ~np.isnan(score)
    sc = np.where(elig, score, np.nan)
    rank = pd.DataFrame(sc).rank(axis=1, ascending=False, method="first").to_numpy()
    return {**S, "mom": sc, "elig": elig, "rank": rank}


# ---------------------------------------------------------------- trial 42: breadth gate

def breadth(C, U, ma=B_MA, min_obs=B_MIN):
    """Share of the day's universe with close > own 50-day average (stocks without a valid average left out)."""
    Cd = pd.DataFrame(C)
    sma = Cd.rolling(ma, min_periods=min_obs).mean().to_numpy()
    above = C > sma
    have = U & ~np.isnan(sma) & ~np.isnan(C)
    n = have.sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(n > 0, (above & have).sum(axis=1) / n, np.nan)


def breadth_switch(B, smooth=B_SMOOTH, off=B_OFF, on=B_ON):
    S = pd.Series(B).rolling(smooth, min_periods=smooth).mean().to_numpy()
    state, out = True, []
    for s in S:
        if not np.isnan(s):
            if state and s < off:
                state = False
            elif not state and s > on:
                state = True
        out.append(state)
    return np.array(out)


# ---------------------------------------------------------------- runner

class R2X(R2):
    """R2 with a replaced signal dict (trial 41) or market switch array (trial 42)."""

    def __init__(self, ctx, S=None, sw=None):
        super().__init__(ctx)
        self.S_over, self.sw_over = S, sw

    def run(self, start, end, over=None, mode="A", tax_on=True, rng=None, buy_ok=None, D_extra=None,
            switch=True, log=True, score=None, track=False):
        ctx = self.ctx
        a = copy.deepcopy(ctx.a)
        for k, v in (over or {}).items():
            a[k] = v
        dec, S = ctx.S("monthly")
        if self.S_over is not None:
            S = self.S_over
        i0, i1 = ctx.span(start, end)
        days = [d for d in dec if i0 <= d < i1 - 1]
        sw = self.sw_over if self.sw_over is not None else (ctx.switch(a["switch"]["buffer"]) if switch else None)
        plan = signals.make_plan(S, a, dec, ctx.sector, mode, None, sw, rng, buy_ok, score)
        D = dict(ctx.base_D, EXIT_VETO=S["exit_veto"])
        r = engine.run(D, i0, i1, plan, days, a, tax_on=tax_on, stop_pct=a.get("stop_pct"), log_trades=log, track=track)
        r["i0"], r["i1"], r["dates"], r["cap"] = i0, i1, ctx.cal[i0:i1], a["capital"]
        return r


def gate(r3, r2x, extra_trials):
    s, e = PERIODS["full"]
    post = r2x.run(s, e, over=dict(FINAL_OVER))
    ms = spread_final(month_end(post["equity"], post["dates"]), post["liq_after_tax"])
    i0, i1 = r3.ctx.span(s, e)
    dates = r3.ctx.cal[i0:i1]
    v, aft = r3.st.fund(MOM, s, e, r3.cap, r3.ctx.a["momentum_fund_expense"], dates, r3.ctx.a["tax"]["ltcg_exempt"])
    mf = spread_final(month_end(v, dates), aft)
    m = pd.concat([ms.rename("s"), mf.rename("f")], axis=1).dropna()
    x = (m.s.pct_change() - m.f.pct_change()).dropna()
    st = excess_stats(x)
    b = stationary_bootstrap_means(x.to_numpy(), 6, 10000, seed=7)
    summ = json.load(open(ROOT / "AUDIT" / "edge_probability" / "edge_summary.json"))
    T_ = [t[2] for t in trials(summ["full"]["mean_excess"])]
    inv = pd.read_csv(ROOT / "AUDIT" / "invvol" / "invvol_results.csv")
    if len(T_) < 37:
        T_.append(float(inv[(inv.variant == "inverse-vol sizing") & (inv.period == "full")].cagr_after_tax.iloc[0]) - FUND_CAGR_FULL)
    J = pd.read_csv(ROOT / "AUDIT" / "jump" / "jump_results.csv")
    T_ += [float(J[(J.hold == h) & (J.period == "full")].cagr_after_tax.iloc[0]) - FUND_CAGR_FULL for h in (20, 5, 60)]
    T_ += extra_trials
    var_m = float(np.var(np.array(T_) / summ["full"]["tracking_error"], ddof=1)) / 12
    dsr = deflated_sr(x.to_numpy(), var_m, N_TRIALS)
    pst = posterior(st["mean_excess"], float(b.std(ddof=1)))
    return {"n_trials": N_TRIALS, "trials_listed": len(T_), **st, "dsr": dsr["dsr"], "posterior_p_gt_0": pst["p_gt_0"],
            "gate": min(dsr["dsr"], pst["p_gt_0"])}


def run_resbreadth(cfg):
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    r3 = R3(cfg)
    ctx = r3.ctx
    X = ctx.X
    dec, S = ctx.S("monthly")
    Cc = X["Cdf"].ffill(limit=5).to_numpy(dtype=float)
    Mk = X["tri"]["Nifty 500 TRI"].reindex(ctx.cal).ffill().to_numpy(dtype=float)
    S41 = residual_S(S, residual_scores(Cc, Mk, dec))
    B = breadth(X["Cdf"].to_numpy(dtype=float), X["universe"].to_numpy(dtype=bool))
    sw42 = breadth_switch(B)
    sw_base = ctx.switch(ctx.a["switch"]["buffer"])
    pd.DataFrame({"date": ctx.cal, "breadth": B, "breadth_gate_on": sw42, "ma200_switch_on": sw_base}).to_csv(
        OUT / "breadth_daily.csv", index=False)
    print(f"  signals ready ({time.time() - t0:.0f}s)", flush=True)

    variants = {"final": R2X(ctx), "41 residual momentum": R2X(ctx, S=S41), "42 breadth gate": R2X(ctx, sw=sw42)}
    rows, posts = [], {}
    for name, r2x in variants.items():
        rws, runs = table(r2x, name, "0e", over=dict(FINAL_OVER))
        rows += rws
        posts[name] = runs
    T = pd.DataFrame(rows)
    get = lambda v, p: float(T[(T.variant == v) & (T.period == p)].cagr_after_tax.iloc[0])
    extra = [get(v, "full") - FUND_CAGR_FULL for v in ("41 residual momentum", "42 breadth gate")]

    verdicts = {}
    for k, name in enumerate(("41 residual momentum", "42 breadth gate")):
        r2x = variants[name]
        rnd = {}
        for per in P3_:
            R = random_runs(r2x, per, N_RANDOM, SEED + 10 * k + P3_.index(per), over=dict(FINAL_OVER))
            rnd[per] = {"median": float(R.cagr_after_tax.median()),
                        "percentile": float((R.cagr_after_tax < get(name, per)).mean())}
            print(f"  {name} random {per}: median {rnd[per]['median']:+.1%} ({time.time() - t0:.0f}s)", flush=True)
        a = {p: get(name, p) > get("final", p) + NOISE[p] for p in P3_}
        g = gate(r3, r2x, extra)
        verdicts[name] = {"A_beats_final_by_noise": a, "diff_vs_final": {p: get(name, p) - get("final", p) for p in P3_},
                          "gate": g, "B_gate_ge_80": g["gate"] >= 0.80, "random": rnd,
                          "PASS": all(a.values()) and g["gate"] >= 0.80}
        print(f"  {name}: diff {verdicts[name]['diff_vs_final']}, gate {g['gate']:.1%} -> "
              f"{'PASS' if verdicts[name]['PASS'] else 'FAIL'}", flush=True)

    # descriptive: time the gate is off; holdings overlap of trial 41 with final
    for per, (s, e) in PERIODS.items():
        i0, i1 = ctx.span(s, e)
        T.loc[(T.variant == "42 breadth gate") & (T.period == per), "gate_off_share"] = float(1 - sw42[i0:i1].mean())
        T.loc[(T.variant == "final") & (T.period == per), "gate_off_share"] = float(1 - sw_base[i0:i1].mean())
        bf = {t["j"] for t in posts["final"][per][1]["trades"]} | set(posts["final"][per][1]["open"])
        br = {t["j"] for t in posts["41 residual momentum"][per][1]["trades"]} | set(posts["41 residual momentum"][per][1]["open"])
        T.loc[(T.variant == "41 residual momentum") & (T.period == per), "stocks_overlap_with_final"] = len(bf & br) / max(len(br), 1)
    T.to_csv(OUT / "resbreadth_results.csv", index=False)
    json.dump(verdicts, open(OUT / "resbreadth_verdict.json", "w"), indent=1, default=float)
    pd.set_option("display.width", 250)
    keep = [c for c in ("variant", "period", "cagr_after_tax", "max_dd", "worst_year", "trades", "time_in_cash",
                        "gate_off_share", "stocks_overlap_with_final", "top10_profit_share") if c in T.columns]
    print(T[keep].round(4).to_string(), flush=True)
    print(json.dumps(verdicts, indent=1, default=float), flush=True)
    return T, verdicts
