"""Edge-probability statistics (trader/audit/edge.py)."""

import numpy as np
import pandas as pd

from trader.audit import edge as E


def test_spread_final_ends_at_final_value_with_constant_drag():
    m = pd.Series([100.0, 110.0, 121.0])
    out = E.spread_final(m, 100.0)
    assert np.isclose(out.iloc[-1], 100.0) and np.isclose(out.iloc[0], 100.0)
    r = out.pct_change().dropna().to_numpy() + 1
    raw = m.pct_change().dropna().to_numpy() + 1
    assert np.allclose(r / raw, r[0] / raw[0])          # same factor every month


def test_excess_stats_and_bootstrap_centre():
    rng = np.random.default_rng(1)
    x = rng.normal(0.003, 0.03, 240)
    s = E.excess_stats(x)
    assert np.isclose(s["mean_excess"], x.mean() * 12) and np.isclose(s["tracking_error"], x.std(ddof=1) * np.sqrt(12))
    b = E.stationary_bootstrap_means(x, 6, 4000, seed=3)
    assert abs(np.median(b) - x.mean() * 12) < 0.01
    se_iid = x.std(ddof=1) * 12 / np.sqrt(len(x))
    assert 0.6 * se_iid < b.std() < 1.6 * se_iid


def test_bootstrap_keeps_blocks():
    x = np.arange(100.0)
    rng = np.random.default_rng(0)
    b = E.stationary_bootstrap_means(x, mean_block=1e9, n=50, seed=0)   # never jumps: one wrapped block -> mean of all
    assert np.allclose(b, x.mean() * 12)


def test_dsr_falls_with_more_trials_and_psr_bounds():
    rng = np.random.default_rng(2)
    x = rng.normal(0.004, 0.03, 240)
    one = E.deflated_sr(x, 0.01, 1)
    many = E.deflated_sr(x, 0.01, 100)
    assert np.isclose(one["dsr"], one["psr_vs_0"]) and many["dsr"] < one["dsr"]
    assert 0 <= many["dsr"] <= 1
    # Bailey & Lopez de Prado example scale: SR0 grows with N
    assert E.expected_max_sr(0.01, 10) < E.expected_max_sr(0.01, 1000)


def test_posterior_shrinks_to_prior_and_horizon_monotone():
    p = E.posterior(0.04, 0.02, prior_sd=0.02)
    assert np.isclose(p["post_mean"], 0.02) and np.isclose(p["post_sd"], 0.02 / np.sqrt(2))
    assert p["p_gt_0"] > p["p_gt_1pt"]
    ps = [E.p_ahead(0.01, 0.01, 0.10, h) for h in (1, 3, 5, 10)]
    assert all(a < b for a, b in zip(ps, ps[1:])) and ps[0] > 0.5
