"""Pre-registered test (DECISIONS.md 0d, trials 38-40): buy liquid stocks after a one-day jump of 5%+, hold H sessions.

    python -m auditor jump        -> AUDIT/jump/

Rule, controls and pass criteria are fixed in DECISIONS.md 0d; this module only applies them.
H = 20 is the primary rule (trial 38, the only one judged); H = 5 and H = 60 (trials 39, 40) are information.
"""

import json
import time

import numpy as np
import pandas as pd

from . import ROOT
from . import engine
from .edge import (deflated_sr, excess_stats, month_end, posterior, spread_final, stationary_bootstrap_means, trials)
from .round2 import P3_, PERIODS, cagr, conc
from .round3 import MOM, R3
from .run import metrics, yearly

OUT = ROOT / "AUDIT" / "jump"
THRESH = 0.05
HOLDS = {20: 38, 5: 39, 60: 40}          # H -> trial number
PRIMARY = 20
N_RANDOM, SEED = 200, 3800
N_TRIALS = 40
N500_EXPENSE = 0.002                    # Nifty 500 index fund assumption used by round 2
FUND_CAGR_FULL = 0.165                  # trials(): full-period after-tax CAGR of the Momentum 50 fund


def day_returns(C):
    """Adjusted close-to-close return; NaN unless both closes exist."""
    R = np.full(C.shape, np.nan)
    R[1:] = C[1:] / C[:-1] - 1
    return R


def make_plan(R, U, hold, thresh=THRESH, rng=None):
    """plan(i, pos): sell positions held `hold` sessions; buy candidates = day-i jumps >= thresh in the universe,
    largest first (or, with rng, the whole day's universe in random order: the random control)."""
    def plan(i, pos):
        sells = {j for j, p in pos.items() if i - p["bi"] + 1 >= hold}
        if rng is not None:
            return sells, list(rng.permutation(np.flatnonzero(U[i])))
        r = R[i]
        idx = np.flatnonzero(U[i] & (np.nan_to_num(r, nan=-1.0) >= thresh))
        return sells, list(idx[np.argsort(-r[idx], kind="stable")])
    return plan


class Jump:
    def __init__(self, cfg):
        self.r3 = R3(cfg)
        self.ctx, self.cap = self.r3.ctx, self.r3.cap
        X = self.ctx.X
        self.R = day_returns(X["Cdf"].to_numpy(dtype=float))
        self.U = X["universe"].to_numpy(dtype=bool)
        self.a = dict(self.ctx.a, slots=5, stop_pct=None)
        self.D = dict(self.ctx.base_D, EXIT_VETO=np.zeros(self.U.shape, bool))

    def run(self, start, end, hold, tax_on=True, rng=None):
        i0, i1 = self.ctx.span(start, end)
        days = list(range(i0, i1 - 1))
        r = engine.run(self.D, i0, i1, make_plan(self.R, self.U, hold, rng=rng), days, self.a, tax_on=tax_on,
                       stop_pct=None, log_trades=rng is None)
        r["i0"], r["i1"], r["dates"], r["cap"] = i0, i1, self.ctx.cal[i0:i1], self.cap
        return r

    def bench(self, name, expense, start, end):
        i0, i1 = self.ctx.span(start, end)
        dates = self.ctx.cal[i0:i1]
        v, aft = self.r3.st.fund(name, start, end, self.cap, expense, dates, self.ctx.a["tax"]["ltcg_exempt"])
        return v, aft, dates


def describe(r, M):
    """Per closed trade: price move (split/bonus adjusted, after slippage, before charges), net return, charges share."""
    tr = r["trades"]
    if not tr:
        return {}
    gross = np.array([(t["exit_px_raw"] * M[t["exit_i"], t["j"]]) / (t["entry_px_raw"] * M[t["entry_i"], t["j"]]) - 1
                      for t in tr])
    net = np.array([t["ret"] for t in tr])
    return {"avg_trade_gross": float(gross.mean()), "avg_trade_net": float(net.mean()),
            "median_trade_net": float(np.median(net)),
            "charges_pct_per_trade": float(np.mean([t["charges"] / t["cost"] for t in tr])), "charges_inr": r["charges"]}


def signal_counts(J, start, end):
    i0, i1 = J.ctx.span(start, end)
    n = (J.U[i0:i1] & (np.nan_to_num(J.R[i0:i1], nan=-1.0) >= THRESH)).sum(axis=1)
    return {"signals_per_day_median": float(np.median(n)), "share_days_no_signal": float((n == 0).mean()),
            "share_days_gt5_signals": float((n > 5).mean())}


def edge_gate(J, full_excess_by_hold):
    """Section-0 gate for the primary rule: deflated Sharpe over all 40 trials + skeptical Bayesian P(excess > 0)."""
    s, e = PERIODS["full"]
    post = J.run(s, e, PRIMARY)
    ms = spread_final(month_end(post["equity"], post["dates"]), post["liq_after_tax"])
    v, aft, dates = J.bench(MOM, J.ctx.a["momentum_fund_expense"], s, e)
    mf = spread_final(month_end(v, dates), aft)
    m = pd.concat([ms.rename("strategy"), mf.rename("fund")], axis=1).dropna()
    x = (m.strategy.pct_change() - m.fund.pct_change()).dropna()
    st = excess_stats(x)
    b = stationary_bootstrap_means(x.to_numpy(), 6, 10000, seed=7)
    summ = json.load(open(ROOT / "AUDIT" / "edge_probability" / "edge_summary.json"))
    te_final = summ["full"]["tracking_error"]
    T_ = [t[2] for t in trials(summ["full"]["mean_excess"])]
    inv = ROOT / "AUDIT" / "invvol" / "invvol_results.csv"
    if inv.exists() and len(T_) < 37:     # trial 37 (inverse-vol sizing), not in trials()
        d = pd.read_csv(inv)
        T_.append(float(d[(d.variant == "inverse-vol sizing") & (d.period == "full")].cagr_after_tax.iloc[0]) - FUND_CAGR_FULL)
    T_ += [full_excess_by_hold[h] for h in HOLDS]
    var_m = float(np.var(np.array(T_) / te_final, ddof=1)) / 12
    dsr = deflated_sr(x.to_numpy(), var_m, N_TRIALS)
    pst = posterior(st["mean_excess"], float(b.std(ddof=1)))
    return {"n_trials": N_TRIALS, "trials_listed": len(T_), **st, "boot_p_gt_0": float((b > 0).mean()),
            "dsr": dsr["dsr"], "posterior_p_gt_0": pst["p_gt_0"], "gate": min(dsr["dsr"], pst["p_gt_0"])}


def run_jump(cfg):
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    J = Jump(cfg)
    print(f"  loaded ({time.time() - t0:.0f}s)", flush=True)
    rows = []
    for h in HOLDS:
        for per, (s, e) in PERIODS.items():
            pre, post = J.run(s, e, h, tax_on=False), J.run(s, e, h)
            m = metrics(pre, post, J.cap)
            yr, _ = yearly(pre["equity"], pre["dates"])
            rows.append({"hold": h, "trial": HOLDS[h], "period": per, **{k: m[k] for k in (
                "cagr_pre_tax", "cagr_after_tax", "max_dd", "trades", "trades_per_yr", "win_rate", "avg_win", "avg_loss",
                "avg_hold_days", "time_in_cash", "taxes_inr", "suspect_days_gt20pct")}, "worst_year": float(yr.min()),
                **describe(pre, J.ctx.X["M"]), **conc(post), **signal_counts(J, s, e)})
            print(f"  H={h} {per}: {rows[-1]['cagr_after_tax']:+.1%} after tax, DD {rows[-1]['max_dd']:.0%}, "
                  f"{rows[-1]['trades_per_yr']:.0f} trades/yr ({time.time() - t0:.0f}s)", flush=True)
    for per, (s, e) in PERIODS.items():
        for name, exp in (("Nifty 500 TRI", N500_EXPENSE), (MOM, J.ctx.a["momentum_fund_expense"])):
            v, aft, dates = J.bench(name, exp, s, e)
            rows.append({"hold": None, "trial": None, "period": per, "benchmark": name, "cagr_after_tax": cagr(aft, J.cap, dates),
                         "max_dd": float((v / np.maximum.accumulate(v) - 1).min())})
    T = pd.DataFrame(rows)
    T.to_csv(OUT / "jump_results.csv", index=False)

    rnd = []
    rng = np.random.default_rng(SEED)
    for per in P3_:
        s, e = PERIODS[per]
        for k in range(N_RANDOM):
            r = J.run(s, e, PRIMARY, rng=np.random.default_rng(rng.integers(1 << 62)))
            rnd.append({"period": per, "run": k, "cagr_after_tax": cagr(r["liq_after_tax"], J.cap, r["dates"])})
        print(f"  random {per}: median {pd.DataFrame(rnd).query('period == @per').cagr_after_tax.median():+.1%} "
              f"({time.time() - t0:.0f}s)", flush=True)
    Rn = pd.DataFrame(rnd)
    Rn.to_csv(OUT / "jump_random.csv", index=False)

    full_ex = {h: float(T[(T.hold == h) & (T.period == "full")].cagr_after_tax.iloc[0]) - FUND_CAGR_FULL for h in HOLDS}
    gate = edge_gate(J, full_ex)
    get = lambda h, p: float(T[(T.hold == h) & (T.period == p)].cagr_after_tax.iloc[0])
    bm = lambda n, p: float(T[(T.benchmark == n) & (T.period == p)].cagr_after_tax.iloc[0])
    pa = {p: get(PRIMARY, p) > Rn[Rn.period == p].cagr_after_tax.median() for p in P3_}
    pb = {p: get(PRIMARY, p) > bm("Nifty 500 TRI", p) for p in P3_}
    pc = gate["gate"] >= 0.80
    verdict = {"A_beats_random_median": pa, "B_beats_nifty500": pb, "C_gate_ge_80": pc, "gate": gate,
               "random_median": {p: float(Rn[Rn.period == p].cagr_after_tax.median()) for p in P3_},
               "random_p90": {p: float(Rn[Rn.period == p].cagr_after_tax.quantile(0.9)) for p in P3_},
               "random_percentile": {p: float((Rn[Rn.period == p].cagr_after_tax < get(PRIMARY, p)).mean()) for p in P3_},
               "PASS": all(pa.values()) and all(pb.values()) and pc}
    json.dump(verdict, open(OUT / "jump_verdict.json", "w"), indent=1, default=float)
    pd.set_option("display.width", 250)
    print(T.round(4).to_string(), flush=True)
    print(json.dumps(verdict, indent=1, default=float), flush=True)
    return T, Rn, verdict
