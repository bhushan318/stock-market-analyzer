"""Trials 71-73 (DECISIONS 0k): event timing, SUE and the rolling percentile use no future information."""

import numpy as np
import pandas as pd

from auditor.pead import build_events, make_plan, rolling_rank


def test_event_timing_and_sue():
    cal = pd.DatetimeIndex(pd.bdate_range("2020-01-01", "2021-03-31"))
    syms = ["A"]
    uni = np.ones((len(cal), 1), bool)
    craw = np.full((len(cal), 1), 100.0)
    Q = pd.DataFrame({"symbol": ["A", "A"], "period_end": pd.to_datetime(["2020-03-31", "2021-03-31"]) - pd.DateOffset(years=1) + pd.DateOffset(years=1),
                      "filed": pd.to_datetime(["2020-05-10 18:00", "2021-01-15 10:00"]), "np": [1e6, 3e6],
                      "paidup": [1e6, 1e6], "face": [10.0, 10.0]})
    Q.loc[0, "period_end"] = pd.Timestamp("2019-12-31"); Q.loc[1, "period_end"] = pd.Timestamp("2020-12-31")
    E = build_events(Q, cal, syms, uni, craw)
    assert len(E) == 1
    r = E.iloc[0]
    assert cal[r.i] == pd.Timestamp("2021-01-15") and cal[r.ip] == pd.Timestamp("2021-01-14") and cal[r.e] == pd.Timestamp("2021-01-18")
    assert np.isclose(r.sue, (3e6 - 1e6) / (1e5 * 100.0))


def test_rolling_rank_uses_only_earlier_events():
    f = list(pd.date_range("2020-01-01", periods=5, freq="D"))
    pct, n = rolling_rank(f, np.array([1.0, 2.0, 3.0, 0.5, 10.0]), min_prior=2)
    assert np.isnan(pct[0]) and np.isnan(pct[1]) and np.isclose(pct[2], 1.0) and np.isclose(pct[3], 0.0) and pct[4] == 1.0
    assert list(n) == [0, 1, 2, 3, 4]


def test_plan_time_exit_and_random_count():
    plan = make_plan({5: [3, 1]})
    sells, buys = plan(5, {7: {"bi": 1}})
    assert buys == [3, 1] and sells == set()
    assert make_plan({}, hold=63)(63, {7: {"bi": 1}})[0] == {7}
    uni = np.ones((10, 6), bool)
    _, rb = make_plan({5: [3, 1]}, rng=np.random.default_rng(0), uni=uni)(5, {})
    assert len(rb) == 2
