"""Edge probability: how likely is the final configuration's true after-tax return above the Momentum 50 fund's?

    python -m trader audit r3 edge          -> AUDIT/edge_probability/

Inputs: month-end values of after-tax equity curves, each period a fresh ₹1 lakh start (as in the reports).
  strategy: the engine's after-tax curve (tax paid at each financial-year end); the tax still due on liquidation at
            the end is spread as a constant monthly drag, so the curve ends at the reported after-tax value.
  fund:     Momentum 50 TRI - 0.5%/yr; its tax at redemption (12.5% LTCG above ₹1.25 lakh) is spread the same way,
            as a constant monthly drag that ends at the reported after-tax value (= a yearly accrual).
Steps (pure functions below, tested in tests/test_edge.py):
  1 excess = monthly strategy return - fund return: mean x 12, tracking error = sd x sqrt(12), IR = ratio
  2 stationary block bootstrap (Politis-Romano, mean block 6 months, 10,000 resamples) of the annualised mean excess
  3 Deflated Sharpe Ratio (Bailey & Lopez de Prado 2014) on the monthly IR, N = configurations tried in rounds 1-3
  4 skeptical prior N(0, 2 points) on the true annual excess, normal update with the bootstrap standard error
  5 P(ahead after h years) = Phi(m h / sqrt(s^2 h^2 + TE^2 h)) with the step-4 posterior N(m, s^2)
  6 gate = min(step 3, step 4 P(excess > 0))
"""

import json

import numpy as np
import pandas as pd
from statistics import NormalDist

from .. import ROOT
from .round2 import PERIODS, cagr

OUT = ROOT / "AUDIT" / "edge_probability"
EULER = 0.5772156649
PRIOR_SD = 0.02
HORIZONS = (1, 3, 5, 10)


# ---------------------------------------------------------------- pure functions

_N = NormalDist()


class norm:  # the three calls used here, without adding scipy as a dependency
    cdf = staticmethod(lambda z: _N.cdf(float(z)))
    ppf = staticmethod(lambda p: _N.inv_cdf(float(p)))
    sf = staticmethod(lambda x, m=0.0, s=1.0: 1 - NormalDist(float(m), float(s)).cdf(float(x)))


def skew(x):
    x = np.asarray(x, float)
    d = x - x.mean()
    return float((d ** 3).mean() / (d ** 2).mean() ** 1.5)


def kurtosis(x, fisher=False):
    x = np.asarray(x, float)
    d = x - x.mean()
    k = float((d ** 4).mean() / (d ** 2).mean() ** 2)
    return k - 3 if fisher else k

def month_end(values, dates):
    s = pd.Series(np.asarray(values, float), index=pd.DatetimeIndex(dates))
    return s.groupby(s.index.to_period("M")).last()


def spread_final(m, final_value):
    """Month-end values m (first = start) -> same curve with a constant monthly drag ending at final_value."""
    n = len(m) - 1
    f = (final_value / m.iloc[-1]) ** (1 / n) if n > 0 else 1.0
    return m * f ** np.arange(len(m))


def excess_stats(x):
    x = np.asarray(x, float)
    mean, te = x.mean() * 12, x.std(ddof=1) * np.sqrt(12)
    return {"months": len(x), "mean_excess": mean, "tracking_error": te, "ir": mean / te if te > 0 else np.nan}


def stationary_bootstrap_means(x, mean_block=6, n=10000, seed=0):
    """Politis-Romano stationary bootstrap: blocks of geometric length (mean `mean_block`), wrapping around.
    -> n annualised means (x 12)."""
    x = np.asarray(x, float)
    T = len(x)
    rng = np.random.default_rng(seed)
    idx = np.empty((n, T), dtype=np.int64)
    idx[:, 0] = rng.integers(0, T, n)
    new = rng.random((n, T)) < 1.0 / mean_block
    jump = rng.integers(0, T, (n, T))
    for t in range(1, T):
        idx[:, t] = np.where(new[:, t], jump[:, t], (idx[:, t - 1] + 1) % T)
    return x[idx].mean(axis=1) * 12


def expected_max_sr(var_trials, n_trials):
    """SR0: expected maximum of n_trials SR estimates with variance var_trials under a true SR of 0."""
    if n_trials <= 1 or var_trials <= 0:
        return 0.0
    return np.sqrt(var_trials) * ((1 - EULER) * norm.ppf(1 - 1 / n_trials) + EULER * norm.ppf(1 - 1 / (n_trials * np.e)))


def psr(sr, sr0, T, g3, g4):
    """Probabilistic Sharpe ratio P(true SR > sr0); sr per period (monthly), g4 = non-excess kurtosis."""
    den = np.sqrt(max(1e-12, 1 - g3 * sr + (g4 - 1) / 4 * sr ** 2))
    return float(norm.cdf((sr - sr0) * np.sqrt(T - 1) / den))


def deflated_sr(x, var_trials_monthly, n_trials):
    x = np.asarray(x, float)
    sr = x.mean() / x.std(ddof=1)
    sr0 = expected_max_sr(var_trials_monthly, n_trials)
    g3, g4 = float(skew(x)), float(kurtosis(x, fisher=False))
    return {"sr_monthly": sr, "sr0_monthly": sr0, "skew": g3, "kurtosis": g4,
            "dsr": psr(sr, sr0, len(x), g3, g4), "psr_vs_0": psr(sr, 0.0, len(x), g3, g4)}


def posterior(mean, se, prior_sd=PRIOR_SD):
    w = prior_sd ** 2 / (prior_sd ** 2 + se ** 2)
    m, s = w * mean, np.sqrt(prior_sd ** 2 * se ** 2 / (prior_sd ** 2 + se ** 2))
    return {"post_mean": m, "post_sd": s, "p_gt_0": float(norm.sf(0, m, s)), "p_gt_1pt": float(norm.sf(0.01, m, s))}


def p_ahead(m, s, te, h):
    return float(norm.cdf(m * h / np.sqrt(s ** 2 * h ** 2 + te ** 2 * h)))


# ---------------------------------------------------------------- trials (configurations tried, rounds 1-3)

def trials(final_excess):
    """-> list of (source, label, approx. full-period annual excess after tax vs the fund).
    Full-period after-tax CAGR minus the fund's 16.5%; Q10 portfolios (2012 ->) are shifted by the final's
    own 2012 -> vs full difference. Robustness frictions, start months, randoms and funds are not trials."""
    A = ROOT / "AUDIT"
    fund = 0.165
    out = []

    def add(src, f, labels, col="variant", per_col="period", per="full", shift=0.0):
        d = pd.read_csv(A / f)
        for lab in labels:
            v = d[(d[col] == lab) & (d[per_col] == per)].cagr_after_tax.iloc[0]
            out.append((src, lab, float(v) - fund + shift))

    add("R1", "results/metrics.csv", ["A", "B", "C"], col="portfolio")
    add("R2 Q2", "round2/results/q2_positions.csv", ["8 positions", "10 positions", "15 positions", "20 positions"])
    add("R2 Q3", "round2/results/q3_weight_cap.csv", ["5 positions, trim > 30%", "10 positions, trim > 30%"])
    add("R2 Q4", "round2/results/q4_universe.csv", ["top 300", "top 200"])
    add("R2 Q5", "round2/results/q5_exits.csv", ["ii rank exit only, no stop", "iii rank exit + 2.5 x ATR(20) stop",
                                                 "iv rank exit + weekly close < 100-day avg"])
    add("R2 Q6", "round2/results/q6_sector.csv", ["sector index > 50-day avg (today's labels)"])
    add("R2 Q7", "round2/results/q7_switch.csv", ["no switch", "switch on, buffer 0%", "switch on, buffer 4%"])
    add("R2 Q8", "round2/results/q8_hybrid.csv", ["c 50% Momentum 50 fund + 50% DIY", "d 75% Nifty 500 index fund + 25% DIY"])
    add("R3.1", "round3/results/r3_1_robustness.csv", ["positions 8", "positions 12", "hold rank 30", "hold rank 50"])
    add("R3.2", "round3/results/r3_2_safety_net.csv", ["rank exit + -30% catastrophic stop"])
    q10 = pd.read_csv(A / "round3/results/q10_portfolios.csv")
    base10 = q10[(q10.portfolio == "final configuration (momentum order)") & (q10.window == "full (2012 ->)")].cagr_after_tax.iloc[0]
    for lab in ["a random forest", "b LightGBM", "c ridge", "d average of a-c", "e past-best"]:
        v = q10[(q10.portfolio == lab) & (q10.window == "full (2012 ->)")].cagr_after_tax.iloc[0]
        out.append(("R3 Q10", lab, float(v - base10) + final_excess))
    add("R3 Q12", "round3/results/q12_entry.csv", ["b global dip (S&P -1% / Nifty 500 gap -0.5%)",
                                                   "c limit 1.5% below decision close", "d split: half a, half c"])
    add("R3 Q15B", "round3/results/q15b_trailing.csv", [f"trailing {t}% from highest close, no rank exit" for t in (20, 30, 40)])
    return out


# ---------------------------------------------------------------- run

def run_edge(r3):
    from .round3 import FINAL_OVER, MOM
    OUT.mkdir(parents=True, exist_ok=True)
    ctx, st = r3.ctx, r3.st
    rows, series = [], {}
    for per, (s, e) in PERIODS.items():
        post = r3.r2.run(s, e, tax_on=True, over=dict(FINAL_OVER))
        ms = spread_final(month_end(post["equity"], post["dates"]), post["liq_after_tax"])
        i0, i1 = ctx.span(s, e)
        dates = ctx.cal[i0:i1]
        v, aft = st.fund(MOM, s, e, r3.cap, ctx.a["momentum_fund_expense"], dates, ctx.a["tax"]["ltcg_exempt"])
        mf = spread_final(month_end(v, dates), aft)
        m = pd.concat([ms.rename("strategy"), mf.rename("fund")], axis=1).dropna()
        x = (m.strategy.pct_change() - m.fund.pct_change()).dropna()
        series[per] = x
        b = stationary_bootstrap_means(x.to_numpy(), 6, 10000, seed=7)
        rows.append({"period": per, **excess_stats(x),
                     "cagr_strategy": cagr(post["liq_after_tax"], r3.cap, post["dates"]), "cagr_fund": cagr(aft, r3.cap, dates),
                     "boot_p_gt_0": float((b > 0).mean()), "boot_p5": float(np.percentile(b, 5)),
                     "boot_p50": float(np.percentile(b, 50)), "boot_p95": float(np.percentile(b, 95)), "boot_se": float(b.std(ddof=1))})
        print(f"  {per}: excess {rows[-1]['mean_excess']:+.2%}/yr, TE {rows[-1]['tracking_error']:.1%}, IR {rows[-1]['ir']:.2f}, "
              f"P(boot > 0) {rows[-1]['boot_p_gt_0']:.1%}", flush=True)
    R = pd.DataFrame(rows)
    R.to_csv(OUT / "edge_steps_1_2.csv", index=False)
    pd.DataFrame(series["full"].rename("excess")).to_csv(OUT / "excess_monthly_full.csv")
    full = R[R.period == "full"].iloc[0]
    x = series["full"].to_numpy()

    T_ = trials(full.mean_excess)
    Tdf = pd.DataFrame(T_, columns=["source", "configuration", "approx_full_excess"])
    Tdf["approx_ir_annual"] = Tdf.approx_full_excess / full.tracking_error
    Tdf.to_csv(OUT / "trials.csv", index=False)
    n = len(Tdf)
    var_m = float(Tdf.approx_ir_annual.var(ddof=1)) / 12
    dsr = deflated_sr(x, var_m, n)
    sens = {k: deflated_sr(x, var_m, k)["dsr"] for k in (n, 2 * n, 4 * n)}
    post = posterior(full.mean_excess, full.boot_se)
    hor = {h: p_ahead(post["post_mean"], post["post_sd"], full.tracking_error, h) for h in HORIZONS}
    gate = min(dsr["dsr"], post["p_gt_0"])
    out = {"gate": gate, "n_trials": n, "var_trials_ir_monthly": var_m, "dsr": dsr, "dsr_sensitivity_n": sens,
           "posterior": post, "horizons": hor, "full": full.to_dict()}
    json.dump(out, open(OUT / "edge_summary.json", "w"), indent=1, default=float)
    print(f"  trials {n}, DSR {dsr['dsr']:.1%} (PSR vs 0 {dsr['psr_vs_0']:.1%}); posterior P>0 {post['p_gt_0']:.1%}, "
          f"P>1pt {post['p_gt_1pt']:.1%}; horizons {', '.join(f'{h}y {p:.0%}' for h, p in hor.items())}; GATE {gate:.1%}", flush=True)
    return out
