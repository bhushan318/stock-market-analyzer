"""Trials 41-42 (DECISIONS 0e): residual momentum score and breadth gate, no look-ahead."""

import numpy as np

from auditor.resmom_breadth import breadth, breadth_switch, residual_scores


def _paths(T=21 * 40, seed=0):
    rng = np.random.default_rng(seed)
    m = rng.normal(0, 0.01, T)
    Mk = 100 * np.cumprod(1 + m)
    pure_beta = 100 * np.cumprod(1 + 2 * m)                       # beta 2, no own return
    drift = np.where(np.arange(T) >= T - 21 * 12, 0.002, 0.0)      # own outperformance only in the last 12 months
    own = 100 * np.cumprod(1 + m + drift)
    return np.column_stack([pure_beta, own]), Mk


def test_residual_score_rewards_recent_own_return_not_beta():
    # alpha over the 36 months absorbs a stock's usual drift, so the score measures RECENT own outperformance
    C, Mk = _paths()
    sc = residual_scores(C, Mk, [len(Mk) - 1])[0]
    assert abs(sc[0]) < 1.0 < sc[1]


def test_residual_ignores_the_future_and_needs_history():
    C, Mk = _paths()
    i = 21 * 30
    a = residual_scores(C, Mk, [i])[0]
    C2 = C.copy()
    C2[i + 1:] *= 3.0                                              # change everything after the decision
    assert np.allclose(a, residual_scores(C2, Mk, [i])[0])
    assert np.isnan(residual_scores(C, Mk, [21 * 10])).all()        # fewer than 12 blocks


def test_breadth_and_hysteresis():
    T = 60
    C = np.column_stack([np.linspace(1, 2, T), np.linspace(2, 1, T)])
    U = np.ones((T, 2), bool)
    B = breadth(C, U)
    assert np.isnan(B[:39]).all() and np.isclose(B[-1], 0.5)
    sw = breadth_switch(np.array([0.6] * 5 + [0.3] * 5 + [0.45] * 5 + [0.6] * 5))
    assert sw[:5].all() and not sw[9] and not sw[14] and sw[-1]      # off < 40%, stays off at 45%, on > 50%
