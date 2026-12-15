"""Trials 38-40 (DECISIONS 0d): jump signal and time exit, no look-ahead."""

import numpy as np

from auditor.jump import day_returns, make_plan


def test_day_returns_need_both_closes():
    C = np.array([[100.0, 10.0], [106.0, np.nan], [106.0, 11.0]])
    R = day_returns(C)
    assert np.isnan(R[0]).all()
    assert np.isclose(R[1, 0], 0.06) and np.isnan(R[1, 1]) and np.isnan(R[2, 1])


def test_plan_picks_jumps_in_universe_largest_first_and_sells_after_hold():
    R = np.array([[0.0, 0.0, 0.0, 0.0], [0.06, 0.12, 0.049, 0.20]])
    U = np.array([[True] * 4, [True, True, True, False]])        # stock 3 jumped but is outside the universe
    plan = make_plan(R, U, hold=20)
    sells, buys = plan(1, {})
    assert buys == [1, 0] and sells == set()                       # 4.9% is below the threshold
    R30, U30 = np.zeros((30, 4)), np.ones((30, 4), bool)
    pos = {0: {"bi": 10}, 1: {"bi": 20}}
    sells, _ = make_plan(R30, U30, hold=20)(29, pos)               # bought at the open of 10: held 20 closes by 29
    assert sells == {0}


def test_random_control_uses_whole_universe():
    R = np.zeros((2, 4))
    U = np.array([[True] * 4, [True, False, True, True]])
    _, buys = make_plan(R, U, 20, rng=np.random.default_rng(0))(1, {})
    assert sorted(buys) == [0, 2, 3]
